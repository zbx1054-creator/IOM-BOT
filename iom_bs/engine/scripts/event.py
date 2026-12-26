# -*- coding: utf-8 -*-
"""Event 脚本流程：进活动战斗页点 Fight、扫描资源点拾取；空档持续填充与 gift 沉寂。"""
from __future__ import annotations

from enum import StrEnum
import math
import os
import time

from ...config import EVENT_ITEM, LOGS_DIR
from ...vision import EVENT_ENTRY_POS, find_event_points, load_event_templates, prepare_templates


# Event 运行模式：resource_gift 与原来一致；gift_only 只捡 gift；
# snowflake_resource_gift 先占位，等雪花模板补上后再开放
EVENT_MODES = ("snowflake_resource_gift", "resource_gift", "gift_only")
EVENT_MODE_LABELS = {
    "snowflake_resource_gift": "雪花 + 资源 + gift",
    "resource_gift": "资源 + gift",
    "gift_only": "gift",
}
# gift 模式未拾取到 gift 时在同一执行间隔内的复查间隔
EVENT_GIFT_CHECK_INTERVAL = 300.0
# gift 模式拾取成功后沉寂时长默认值（分钟）；Event 设置里可改 items.Event.gift_rest_minutes
GIFT_REST_DEFAULT_MINUTES = 90
GIFT_REST_MAX_MINUTES = 1440
# 启动时反向扫描日志尾部找最近一次 gift 拾取记录的最大读取字节数
GIFT_LOG_TAIL_BYTES = 512 * 1024


class GapReason(StrEnum):
    """Event 填充循环结束原因。"""
    RESTART = "restart"
    STOPPED = "stopped"
    DEADLINE = "deadline"
    INACTIVE = "inactive"
    OTHER_READY = "other_ready"


def event_mode(item):
    """返回 Event 运行模式；未知值按资源 + gift 处理（与旧配置行为一致）。"""
    mode = str((item or {}).get("mode") or "resource_gift").lower()
    return mode if mode in EVENT_MODES else "resource_gift"


def gift_rest_minutes(item):
    """返回 gift 模式沉寂分钟数；缺失或非法按默认 90，限制在 1–1440。"""
    try:
        value = int((item or {}).get("gift_rest_minutes", GIFT_REST_DEFAULT_MINUTES))
    except (TypeError, ValueError):
        return GIFT_REST_DEFAULT_MINUTES
    return max(1, min(GIFT_REST_MAX_MINUTES, value))


def _iter_log_lines_reversed(path, max_bytes=GIFT_LOG_TAIL_BYTES):
    """从日志文件尾部反向逐行读取（最多读尾部 max_bytes 字节）。"""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            pos = max(0, size - max_bytes)
            fh.seek(pos)
            data = fh.read(size - pos)
    except OSError:
        return
    for raw in reversed(data.splitlines()):
        yield raw.decode("utf-8", errors="replace")


class EventScriptMixin:
    """Event 脚本流程：进活动战斗页点 Fight、扫描资源点拾取；空档持续填充与 gift 沉寂。"""

    def _open_event_page(self, name, item, rounds=3):
        """确保进到活动战斗页并按一次 Fight 开新一波。

        返回 (是否成功, Fight 后可用于资源扫描的当前帧)；复用已有帧做冻结对比，
        避免同一步骤连续重复截图。
        1) 已经在活动页：只点 Fight；
        2) 不在活动页但在主界面：点 Event 入口，进页后按 1) 点 Fight；
        3) 两边都不是：先退回主界面，再按 2) 走。
        每步截图确认，最多 rounds 轮，进不去就如实记日志返回 (False, None)。
        """
        entry = list(item.get("entry") or self._scale_point(EVENT_ENTRY_POS))
        fight = list(item.get("fight") or self._scale_point([140, 1668]))
        entry_wait = float(item.get("entry_wait", 0.8))
        fight_wait = float(item.get("fight_wait", 0.8))
        for i in range(rounds):
            if self._stop_flag.is_set() or self._round_invalid:
                return False, None
            current = self._grab_checked(0.6)
            state = self._page_state_of(current) if current is not None else None
            if state == "event":
                if i:
                    self._log("%s 已进到活动战斗页" % name)
                else:
                    self._log("%s 已在活动页，点 Fight 开新一波" % name)
                before_fp = self._device.fingerprint(current)
                self._click(fight[0], fight[1])
                self._sleep(fight_wait)
                after = self._grab_checked(0.2)
                # 点 Fight 该出新一波（怪物/资源/飘字），一帧不动就是卡死的先兆
                self._recovery.note_frozen(before_fp, self._device.fingerprint(after), "点 Fight")
                return True, after
            if state == "main":
                self._log("%s 在主界面，点 Event 入口" % name)
                self._click(entry[0], entry[1])
                self._sleep(entry_wait)
                after = self._grab_checked(0.6)
                after_state = (self._page_state_of(after)
                               if after is not None else None)
                if after_state == "event":
                    self._log("%s 已进到活动战斗页" % name)
                    before_fp = self._device.fingerprint(after)
                    self._click(fight[0], fight[1])
                    self._sleep(fight_wait)
                    post = self._grab_checked(0.2)
                    self._recovery.note_frozen(before_fp,
                                      self._device.fingerprint(post), "点 Fight")
                    return True, post
                if after_state == "main":
                    self._log("%s 点了 Event 入口但还停主界面，重试" % name)
                elif after_state == "other":
                    self._log("%s 点 Event 后不是活动页（当前是别的页面），重试" % name)
                else:
                    self._log("%s 点 Event 后截不到图，重试" % name)
                continue
            if state == "other":
                self._log("%s 既不在活动页也不在主界面，先退回主界面" % name)
                self._back_to_main(tries=2, quiet=True)
                if self._round_invalid:
                    return False, None
                continue
            # state is None：截不到图，稍等再看
            if not self._sleep(1.0):
                return False, None
        self._log("%s 连试 %d 次没进到活动页，这一趟跳过" % (name, rounds))
        return False, None

    def _run_event_filler(self, item, deadline, pause_base, enter, miss,
                          ready_fn, active_fn):
        """Event 持续填充：没有其他就绪脚本时按原节奏一轮轮扫描。"""
        total = 0
        ran_any = False

        while not self._stop_flag.is_set():
            if self._round_invalid:
                return GapReason.RESTART, enter, miss, total, ran_any
            if self.paused:
                time.sleep(0.1)
                continue
            remain = self._gap_remaining(deadline, pause_base)
            if remain <= 0:
                return GapReason.DEADLINE, enter, miss, total, ran_any
            if not active_fn():
                return GapReason.INACTIVE, enter, miss, total, ran_any
            if remain <= 3.0:
                if not self._gap_wait(0.5):
                    return self._gap_stop_reason(), enter, miss, total, ran_any
                continue
            if ready_fn():
                return GapReason.OTHER_READY, enter, miss, total, ran_any
            if not self._recovery.guard_foreground(EVENT_ITEM):
                # 被弹到商店/桌面之类的页面，拉回游戏后重新进活动页
                enter = True
                if not self._gap_wait(3.0):
                    return self._gap_stop_reason(), enter, miss, total, ran_any
                continue
            self._set_current(EVENT_ITEM, "gap")
            self._cur_since = self._wait_log_at = time.monotonic()
            started = time.monotonic()
            got = self._run_event(EVENT_ITEM, item, enter=enter)
            ran_any = True
            enter = False
            if got:
                miss = 0
                total += got
                self.hits[EVENT_ITEM] += got
                self._hit(EVENT_ITEM, self.hits[EVENT_ITEM])
            else:
                miss += 1
                if miss >= 10:
                    miss = 0
                    enter = True
                    self._log("活动页连着没东西可捡，重新进一次")
            self._set_current(None, None)
            # 扫描间隔 5 秒（从上一趟开始算，扣掉扫描本身耗时；暂停期间不消耗）
            wait_left = max(0.0, 5.0 - (time.monotonic() - started))
            while (not self._stop_flag.is_set() and wait_left > 0):
                if self._round_invalid:
                    return GapReason.RESTART, enter, miss, total, ran_any
                if self.paused:
                    time.sleep(0.1)
                    continue
                if self._gap_remaining(deadline, pause_base) <= 0:
                    return GapReason.DEADLINE, enter, miss, total, ran_any
                if not active_fn():
                    return GapReason.INACTIVE, enter, miss, total, ran_any
                if (self._gap_remaining(deadline, pause_base) > 3.0
                        and ready_fn()):
                    return GapReason.OTHER_READY, enter, miss, total, ran_any
                t0 = time.monotonic()
                time.sleep(min(0.2, wait_left))
                wait_left -= time.monotonic() - t0
        return self._gap_stop_reason(), enter, miss, total, ran_any

    def _run_event_gift_check(self, item):
        """gift 模式单次检查：进活动页点 Fight，只捡 gift，随后回主界面。

        返回 (是否真正执行了检查, 拾取 gift 数)；前台校验失败不算已检查，
        不进入冷却，稍后重试。
        """
        if not self._recovery.guard_foreground(EVENT_ITEM):
            return False, 0
        self._set_current(EVENT_ITEM, "gap")
        self._cur_since = self._wait_log_at = time.monotonic()
        got = self._run_event(EVENT_ITEM, item, enter=True)
        self._set_current(None, None)
        if self._stop_flag.is_set() or self._round_invalid:
            return True, got
        self._back_to_main(quiet=True)
        return True, got

    def _find_last_gift_pickup(self):
        """从最近日志（今天、昨天）反向找最后一条 gift 拾取记录的墙钟时间戳。"""
        logs_dir = LOGS_DIR
        if not os.path.isdir(logs_dir):
            logs_dir = LOGS_DIR
        now = time.time()
        for offset in (0, 1):
            day = time.strftime("%Y%m%d", time.localtime(now - offset * 86400))
            path = os.path.join(logs_dir, "run-%s.log" % day)
            if not os.path.isfile(path):
                continue
            for line in _iter_log_lines_reversed(path):
                if ("已拾取" not in line or "gift" not in line
                        or "Event" not in line):
                    continue
                if len(line) < 21 or line[0] != "[" or line[20] != "]":
                    continue
                try:
                    return time.mktime(
                        time.strptime(line[1:20], "%Y-%m-%d %H:%M:%S"))
                except ValueError:
                    continue
        return None

    def _restore_gift_rest(self):
        """启动时按日志里最后一次 gift 拾取恢复剩余沉寂时间（按时长配置算）。"""
        ts = self._find_last_gift_pickup()
        if ts is None:
            return
        rest_secs = gift_rest_minutes(self._item_cfg(EVENT_ITEM)) * 60.0
        elapsed = time.time() - ts
        if elapsed < 0 or elapsed >= rest_secs:
            return
        remain = rest_secs - elapsed
        self._gift_ready_at = time.monotonic() + remain
        self._log("读取日志：上次 gift 拾取在 %s，继续沉寂 %d 分钟"
                  % (time.strftime("%H:%M", time.localtime(ts)),
                     int(math.ceil(remain / 60.0))))

    def _run_event(self, name, item, enter=True):
        """活动：确保进到活动战斗页（见 _open_event_page）→ 扫左右两列资源点逐个点掉。"""
        bands = item.get("bands") or [
            self._scale_box([240, 350, 360, 1460]),
            self._scale_box([720, 350, 830, 1460]),
        ]
        threshold = float(item.get("threshold", 0.78))
        ky = self._viewport.ky if self._viewport.ky > 0 else 1.0
        try:
            base_scales = [float(s) for s in (item.get("scales") or [0.92, 1.0, 1.08])]
        except (TypeError, ValueError):
            base_scales = [0.92, 1.0, 1.08]
        scales = [s * ky for s in base_scales if s > 0] or [ky]
        gift_scales = tuple(s * ky for s in (0.95, 1.0, 1.05))
        gap = float(item.get("tap_gap", 0.45))
        try:
            nms = int(round(float(item.get("nms_distance", 45)) * ky))
        except (TypeError, ValueError):
            nms = int(round(45 * ky))

        tpls = getattr(self, "_prepared_event_templates", None) or {}
        if not tpls:
            tpls = prepare_templates(load_event_templates())
            self._prepared_event_templates = tpls
        gift_only = event_mode(item) == "gift_only"
        if gift_only:
            tpls = {k: v for k, v in tpls.items() if k.lower() == "gift"}
        if not tpls:
            if gift_only:
                self._log("%s 缺少 gift 模板（templates\\event 里放 gift）" % name)
            else:
                self._log("%s 缺少活动资源模板（templates\\event 里放 Bauble/Cookie/Gingerbread/"
                          "Sleigh Bell/Holly 及（G）版和 gift）" % name)
            return 0
        for tname, template in tpls.items():
            template.prepare(gift_scales
                             if tname.lower() == "gift" else scales)

        entry_frame = None
        if enter:
            self._log("%s 正在确认活动页状态" % name)
            if not self._recovery.guard_foreground(name):
                return 0
            ok, entry_frame = self._open_event_page(name, item)
            if not ok:
                return 0

        total = 0
        frame = (entry_frame if entry_frame is not None
                 else self._grab_checked(0))
        if frame is not None:
            points = find_event_points(frame, tpls, bands, threshold, scales, nms,
                                       gift_scales=gift_scales, ky=ky)
            for cx, cy, tname, score in points:
                if self._stop_flag.is_set():
                    break
                self._click(cx, cy)
                total += 1
                shot = None
                if tname == "gift":
                    # 每次点 gift 都留一张当次识别帧，沿用 card-shots 的目录、命名与清理规则
                    shot = self._recognizer.save_shot(
                        frame, "EventGift_%d_%d" % (cx, cy), force=True)
                if gap:
                    self._sleep(gap)
                # 只报 gift，普通资源点刷屏就不记了
                if tname == "gift":
                    self._note_gift()
                    self._log("%s 已拾取 (%d,%d) %s ｜ 截图：%s"
                              % (name, cx, cy, tname, shot or "未保存"))
        return total

    def _run_event_action(self, name, item, last_run, done):
        # 活动页：进 Event → Fight，再扫左右两列资源点逐个点掉
        last_run[name] = time.monotonic()
        got = self._run_event(name, item)
        if got:
            self._record_hits(name, got)
            self._log("%s 本轮完成（拾取 %d 个）" % (name, got))
        elif not self._stop_flag.is_set():
            self._log("%s 本轮跳过" % name)
        self._maybe_stop_after(name, item, "已收完一轮，自动停止")
        return self._finish_action(name, done)
