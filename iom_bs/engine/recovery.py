# -*- coding: utf-8 -*-
"""引擎自愈：截屏失败阶梯、掉线/进程退出、画面冻结与现场采样、空档巡检。

设备原语在 device.py；本模块只做「发现异常 → 恢复 → 本轮作废重来」的编排。
"""

from __future__ import annotations

import os
import time

import cv2

from ..config import FREEZE_DUMP_DIR
from ..contracts import DeviceIO, ViewportPort
from ..device import (
    FREEZE_HITS, GAME_PACKAGE, Device,
)

# 掉线满这么久，重开游戏才会结算离线收益；没满就重开会白丢这段时间的产出
OFFLINE_SETTLE_SECS = 180
# 卡死现场快照保留天数
FREEZE_DUMP_KEEP_DAYS = 7
# 误触内购/广告会被拉起的外部页面，检测到先按返回退出
STORE_PACKAGES = ("com.android.vending", "com.android.chrome",
                  "com.google.android.gms", "com.android.browser")


class Recovery:
    """自愈协调器：宿主能力经 contracts.DeviceIO 调用，设备原语走 Device。"""

    def __init__(self, device: Device, io: DeviceIO, viewport: ViewportPort):
        self._device = device
        self._io = io
        self._viewport = viewport
        self._shot_fail = 0
        self._in_recover = False
        self._freeze_hits = 0

    def reset_freeze(self):
        self._freeze_hits = 0

    # ---------- 截屏失败阶梯 ----------
    def grab_checked(self, retry_wait=0.0):
        """所有截图都走这里：失败计数 → 重连 → 连续 25 次报错停止。

        主循环、活动脚本、找模板、面板检测共用同一套，避免某处静默失败。
        """
        device = self._device
        frame = device.grab()
        if frame is not None:
            if self._shot_fail:
                self._io.log("截屏已恢复")
            self._shot_fail = 0
            return frame

        self._shot_fail += 1
        n = self._shot_fail
        if n in (3, 8, 15, 20):
            # adb server 可能被重启过，重连一次试试
            self._io.log("截屏失败 %d 次，重新连接 ADB（%s）" % (n, device.serial))
            device.connect_adb()
            if n >= 8 and not self._in_recover:
                # 先看模拟器整个进程还在不在
                if not device.emulator_running():
                    if self.recover_emulator():
                        self._io.log("模拟器已恢复，接着跑")
                        return None
                # 连到模拟器了但截不到画面：多半是游戏崩了或模拟器刚重启，把游戏拉起来
                elif device.game_foreground():
                    self._io.log("游戏还挂着但截不到画面，强制重启游戏")
                    device.start_game(force=True)
                    deadline = time.monotonic() + 90
                    while time.monotonic() < deadline and not self._io.is_stopped():
                        if not self._io.sleep(4.0):
                            break
                        if device.game_foreground():
                            self._io.sleep(8.0)
                            if device.frame_alive(device.raw_screenshot()):
                                self._io.log("游戏已重启，继续跑")
                                self._shot_fail = 0
                                break
                else:
                    self.ensure_game(wait=90, force_if_stuck=True)
        elif n >= 25:
            # 停下之前最后再试一次：模拟器进程可能已经退出
            if not self._in_recover and not device.emulator_running():
                if self.recover_emulator():
                    self._io.log("模拟器已恢复，接着跑")
                    return None
            self._io.log("截屏连续失败 %d 次，ADB 已断开（模拟器没在运行、"
                         "端口不是 %s），先停下" % (n, device.serial))
            self._io.on_fatal()
            return None
        elif n <= 2:
            self._io.log("截屏失败，稍后重试（第 %d 次）" % n)

        if retry_wait > 0:
            self._io.sleep(retry_wait)
        return None

    # ---------- 离线收益等待 / 强杀重开 ----------
    def _wait_offline_gap(self, need, check_game=True):
        """等到掉线满 3 分钟再重开游戏，让离线收益能结算。

        check_game=True 时等待期间用户自己把游戏打开了就提前结束，不拦着。
        """
        start = time.monotonic()
        total = max(0.0, float(need))
        while True:
            if self._io.is_stopped():
                return False
            if check_game and self._device.game_foreground():
                self._io.log("游戏已经被打开，不用再等离线结算")
                return True
            elapsed = time.monotonic() - start
            if elapsed >= total:
                return True
            if not self._io.sleep(min(5.0, max(0.05, total - elapsed))):
                return False

    def _kill_and_wait_reopen(self, where=""):
        """强杀游戏进程，等满 3 分钟再重开，让离线收益能结算。

        游戏规则：退出不满 3 分钟就重开，不结算离线收益，这段产出白丢。
        所以强杀后不能马上拉起，必须等够 OFFLINE_SETTLE_SECS。
        """
        device = self._device
        self._io.request_restart_round()
        stopped = device._input.shell(["shell", "am", "force-stop", GAME_PACKAGE],
                                      timeout=15)
        if not stopped.ok:
            detail = stopped.error or stopped.stderr or ("退出码 %s" % stopped.returncode)
            self._io.log("强杀游戏进程失败：%s" % detail)
            return False
        device.game_dead_at = time.monotonic()
        self._io.log("已强杀游戏进程%s，等 %d 秒再重开"
                     "（掉线满 3 分钟才结算离线收益）"
                     % ("（%s）" % where if where else "", OFFLINE_SETTLE_SECS))
        if not self._wait_offline_gap(OFFLINE_SETTLE_SECS):
            return False
        self._io.log("等待结束，重新打开游戏")
        return device.start_game(force=False)

    # ---------- 画面冻结检测与恢复 ----------
    def note_frozen(self, before, after, where=""):
        """一次「点了该变却没变」。连续累计到 FREEZE_HITS 就判定卡死并恢复。

        before/after 传指纹（Device.fingerprint 的返回值）。任意一次看到变化就清零。
        """
        if self._io.is_stopped() or self._io.paused:
            return
        if before is None or after is None:
            return
        if Device.frames_differ(before, after):
            self._freeze_hits = 0
            return
        self._freeze_hits += 1
        if where:
            self._io.log("画面在「%s」后没有变化（%d/%d）"
                         % (where, self._freeze_hits, FREEZE_HITS))
        if self._freeze_hits >= FREEZE_HITS:
            self.recover_frozen()

    def note_freeze_signal(self):
        """验证性动作失败（该弹出的面板没弹、该出现的模板没出现）也算一次冻结信号。"""
        if self._io.is_stopped() or self._io.paused:
            return
        self._freeze_hits += 1
        if self._freeze_hits >= FREEZE_HITS:
            self.recover_frozen()

    def _save_freeze_diag(self):
        """卡死强杀前把现场落盘：整屏截图 + dumpsys meminfo + logcat 尾部。

        只在判定卡死时调用；任何一步失败只记日志，不能拦住后面的强杀重开。
        文件写在 logs/freeze-dump/<时间戳>.jpg 和 <时间戳>.txt，保留 7 天。
        """
        try:
            dump_dir = FREEZE_DUMP_DIR
            os.makedirs(dump_dir, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            cutoff = time.time() - FREEZE_DUMP_KEEP_DAYS * 86400
            for fn in os.listdir(dump_dir):
                p = os.path.join(dump_dir, fn)
                try:
                    if os.path.isfile(p) and os.path.getmtime(p) < cutoff:
                        os.remove(p)
                except OSError:
                    pass
            saved = []
            frame = self._device.raw_screenshot()
            if frame is not None and frame.size:
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                if ok:
                    with open(os.path.join(dump_dir, stamp + ".jpg"), "wb") as f:
                        f.write(buf.tobytes())
                    saved.append(stamp + ".jpg")
            parts = ["采集时间: %s" % time.strftime("%Y-%m-%d %H:%M:%S")]
            for title, args in (
                    ("dumpsys meminfo " + GAME_PACKAGE,
                     ["shell", "dumpsys", "meminfo", GAME_PACKAGE]),
                    ("logcat -d -t 300", ["logcat", "-d", "-t", "300"])):
                r = self._device._input.shell(args, timeout=15)
                body = r.stdout if r.ok else "（采集失败：%s）" % (
                    r.error or r.stderr or "退出码 %s" % r.returncode)
                parts.append("\n===== %s =====\n%s" % (title, body))
            with open(os.path.join(dump_dir, stamp + ".txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(parts))
            saved.append(stamp + ".txt")
            self._io.log("卡死现场已保存：%s" % "、".join(saved))
        except Exception as exc:
            self._io.log("卡死现场保存失败：%s" % exc)

    def recover_frozen(self):
        """画面冻结恢复：直接强杀重开。

        只处理「进程活着、窗口在、画面一帧不动」这种 Unity 挂起；
        进程真退出的情况交给 ensure_game。恢复后本轮作废重来。
        切后台 / 锁屏这类温和手段实测不管用（让游戏重新读条才有效），不做。
        """
        self._freeze_hits = 0
        self._io.request_restart_round()
        self._io.log("画面连续 %d 次该变没变，判定游戏卡死，强杀重开" % FREEZE_HITS)
        self._save_freeze_diag()

        # 强杀后等满 3 分钟再拉起（_kill_and_wait_reopen 内部处理）：
        # 退出不满 3 分钟重开，游戏不结算离线收益，这段产出白丢。
        # force_kill=True 是必须的：冻结帧方差正常，frame_alive 会误认为画面活着。
        if not self.ensure_game(wait=90, force_if_stuck=True,
                                wait_offline=True, force_kill=True):
            self._io.log("强杀重开失败，先停下")
            return False
        self._io.log("强杀重开完成，本轮重新开始")
        return True

    # ---------- 模拟器恢复 ----------
    def recover_emulator(self):
        """模拟器整体退出时拉起来，并接着把游戏开到主界面。"""
        if self._in_recover:
            return False
        if self._device.emulator_running():
            return False
        self._in_recover = True
        self._io.request_restart_round()      # 模拟器整个没了，本轮肯定得从头来
        try:
            if not self._device.start_emulator():
                return False
            if not self._device.wait_emulator():
                return False
            self._shot_fail = 0
            self._in_recover = False        # 交给 ensure_game 去拉游戏
            return self.ensure_game(wait=60, force_if_stuck=True)
        finally:
            self._in_recover = False

    # ---------- 前台护栏 / 空档巡检 ----------
    def guard_foreground(self, tag=""):
        """点击前的护栏：不在游戏就把游戏拉回来，避免在别的 App 里继续乱点。

        返回 True 只代表"本来就在游戏里、当前页面没被动过"；只要这里动过手
        （切回游戏 / 重连 ADB / 拉起模拟器），页面已经回到主界面，返回 False，
        调用方要按"页面已经变了、需要重新进"处理。
        """
        device = self._device
        state, pkg, act = device.focus_state()
        if state == "game":
            return True
        # 走到这里就是要动手了（重连 ADB / 拉起游戏 / 重启模拟器），
        # 页面进度已经不可信：标记本轮作废，当前项也会被立刻中断
        self._io.request_restart_round()
        if state == "unknown":
            # 多半是 ADB 断了：先重连再查一次
            if device.connect_adb():
                state, pkg, act = device.focus_state()
            if state == "unknown":
                # 模拟器整个退出了就自己拉起来，否则交给截图的失败计数
                if not self._in_recover and not device.emulator_running():
                    self.recover_emulator()
                return False
        self.ensure_game(wait=90, force_if_stuck=True)
        return False

    def watch_game_alive(self):
        """空档长等待期间的巡检：游戏掉出去了就拉回来，画面冻住了就强杀重开。

        没勾活动脚本时空档是纯睡觉，原来整个间隔一次都不看前台，
        游戏闪退了要白等整轮间隔。这里先复用点击前的护栏逻辑，再补一次
        「画面在不在动」的帧比对——空档没人点游戏，卡死只能靠这个发现。
        返回 True 表示可以接着等，False 表示拉不回来、这一轮该停了。
        """
        device = self._device
        state, _, _ = device.focus_state()
        if state != "game":
            self._io.log("空档巡检：游戏不在前台，先拉回游戏")
            if self.guard_foreground("空档巡检"):
                return True
            if device.game_foreground():
                self._io.log("空档巡检：游戏已拉回前台，接着等间隔")
                return True
            self._io.log("空档巡检：游戏没拉回来，本轮先停下")
            return False
        # 前台是游戏：再验画面在不在动。最小化后可能不渲染，静止是正常的，跳过
        if device.emulator_minimized():
            return True
        fp1 = device.fingerprint(self.grab_checked(0.2))
        if fp1 is None:
            return True
        if not self._io.sleep(2.0):
            return False
        fp2 = device.fingerprint(self.grab_checked(0.2))
        if fp2 is None:
            return True
        if Device.frames_differ(fp1, fp2):
            self._freeze_hits = 0
            return True
        self._freeze_hits += 1
        self._io.log("空档巡检：画面 2 秒没有变化（%d/%d）"
                     % (self._freeze_hits, FREEZE_HITS))
        if self._freeze_hits == FREEZE_HITS - 1:
            self._io.log("空档巡检：连续 %d 次无变化，先尝试退回主界面"
                         % self._freeze_hits)
            self._io.recover_to_main(quiet=True, note_frozen=False)
            if self._io.is_stopped():
                return False
            if self._io.round_invalid():
                return True
            after_fp = device.fingerprint(self.grab_checked(0.2))
            recovered = (self._freeze_hits == 0 or
                         (after_fp is not None
                          and Device.frames_differ(fp2, after_fp)))
            if recovered:
                self._freeze_hits = 0
                self._io.log("空档巡检：退回主界面后画面已恢复，冻结计数清零")
            else:
                self._io.log("空档巡检：退回主界面后画面仍无变化（%d/%d）"
                             % (self._freeze_hits, FREEZE_HITS))
            return True
        if self._freeze_hits >= FREEZE_HITS:
            self.recover_frozen()
        return True

    # ---------- 确保游戏在前台且画面活着 ----------
    def _recover_unknown_focus(self, state, pkg, act):
        """ADB 前台状态未知时重连复查，并返回是否可继续判断游戏。"""
        if state != "unknown":
            return state, pkg, act, True
        # ADB 断了，先重连；刚连上时 dumpsys 可能还没就绪，稍等一下再查
        self._device.connect_adb()
        self._io.request_restart_round()
        state, pkg, act = self._device.focus_state()
        if state == "unknown" and self._io.sleep(2.5):
            state, pkg, act = self._device.focus_state()
        if state == "unknown":
            self._io.log("前台信息取不到（ADB 可能断了），这次不做游戏拉起")
            return state, pkg, act, False
        return state, pkg, act, True

    def _ensure_focused_game(self, state, pkg, act, force_if_stuck,
                             wait_offline, force_kill):
        """处理当前前台状态；None 表示继续等待就绪，布尔值表示提前返回。"""
        device = self._device
        if state == "game":
            if force_kill:
                if not self._kill_and_wait_reopen():
                    return False
            else:
                frame = device.raw_screenshot()
                if device.frame_alive(frame):
                    # 可能正停在重启后那两屏离线收益弹窗上
                    device.dismiss_offline_popup()
                    return True
                if not force_if_stuck:
                    return True      # 前台是游戏，交给后面的截图重试处理
                self._io.log("游戏画面卡住了（黑屏/白屏），强制重启游戏")
                self._io.request_restart_round()
                device.start_game(force=True)
        else:
            where = pkg or "未知界面"
            if pkg and pkg.startswith("com.uncube.launcher"):
                where = "模拟器桌面"
            elif pkg in STORE_PACKAGES:
                # 误触内购/广告跳到了商店或浏览器：按两次返回撤出去（商店常有二级页）
                self._io.log("误跳到 %s，先按两次返回退出" % (act or pkg))
                for _ in range(2):
                    device._input.shell(["shell", "input", "keyevent", "4"])
                    self._io.sleep(0.9)
            if force_kill:
                # 判定卡死但前台已经不是游戏：同样强杀，等满 3 分钟再拉起
                if not self._kill_and_wait_reopen(where):
                    return False
            else:
                # 进程还活着（只是被切到后台）直接切回来就行，产出一直在算；
                # 进程没了才是真掉线，直接重开会撞上"不满 3 分钟不结算离线收益"
                if wait_offline and not device.game_process_alive():
                    if not device.game_dead_at:
                        device.game_dead_at = time.monotonic()
                    left = OFFLINE_SETTLE_SECS - (time.monotonic() - device.game_dead_at)
                    if left > 0:
                        self._io.log("游戏进程已退出，等 %d 秒再重开"
                                     "（掉线满 3 分钟才结算离线收益）" % int(left))
                        if not self._wait_offline_gap(left):
                            return False
                self._io.log("游戏不在前台（当前 %s），重新打开游戏" % where)
                self._io.request_restart_round()
                device.start_game(force=False)
        return None

    def _wait_game_ready(self, wait):
        """等待游戏窗口出现并确认活帧；调用方已完成必要的拉起动作。"""
        device = self._device
        deadline = time.monotonic() + max(20, int(wait))
        last_note = 0.0
        last_start = time.monotonic()
        while time.monotonic() < deadline:
            if self._io.is_stopped():
                return False
            if not self._io.sleep(3.0):
                return False
            if not device.game_foreground():
                # 刚重启模拟器时系统服务还没就绪，第一发 am start 容易落空，
                # 等待期间每 10 秒补发一次，已经在跑的话只是再回到前台
                if time.monotonic() - last_start >= 10:
                    last_start = time.monotonic()
                    device.start_game(force=False)
                if time.monotonic() - last_note > 20:
                    last_note = time.monotonic()
                    self._io.log("游戏窗口还没出现，继续等（最多 %d 秒）" % wait)
                continue
            # 窗口出来了，Unity 还要读条，多等几秒再验画面
            if not self._io.sleep(8.0):
                return False
            frame = device.raw_screenshot()
            if device.frame_alive(frame):
                self._io.log("游戏已重新打开，画面正常")
                device.dismiss_offline_popup()
                self._io.log("已回到游戏主界面")
                return True
            if time.monotonic() - last_note > 15:
                last_note = time.monotonic()
                self._io.log("游戏窗口在，但画面还没出来，继续等")

        self._io.log("等了 %d 秒游戏还是没起来，先停下" % wait)
        return False

    def ensure_game(self, wait=90, force_if_stuck=False, wait_offline=True,
                    force_kill=False):
        """确保游戏在前台且画面是活的，必要时重新打开。

        wait_offline=True 时，若发现游戏进程已经退出，会先等满 3 分钟再重开：
        掉线不满 3 分钟游戏不结算离线收益，这段产出就白丢了。

        force_kill=True 用于画面冻结恢复：冻结帧的灰度方差正常，frame_alive
        判不出来，所以不看它，前台是游戏就直接强杀重开。

        返回 True 表示可以继续；False 表示等不到（调用方决定是否停下）。
        """
        if self._in_recover:
            return True
        self._in_recover = True
        try:
            state, pkg, act = self._device.focus_state()
            state, pkg, act, can_continue = self._recover_unknown_focus(state, pkg, act)
            if not can_continue:
                return True

            early_result = self._ensure_focused_game(
                state, pkg, act, force_if_stuck, wait_offline, force_kill)
            if early_result is not None:
                return early_result
            return self._wait_game_ready(wait)
        finally:
            self._in_recover = False