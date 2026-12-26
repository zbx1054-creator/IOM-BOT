# -*- coding: utf-8 -*-
"""设备层：ADB 输入/截图、前台检测、BlueStacks/游戏进程控制、掉线重连。

自愈状态机（截屏失败阶梯、掉线/进程退出、画面冻结恢复）在 engine/recovery.py；
本模块只提供设备原语与模拟器/游戏进程控制。
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .config import TEMPLATE_DIR
from .contracts import DeviceIO, DeviceOptions, ViewportPort
from .game_json import read_adb_clipboard
from .vision import imread_unicode, match_one

# BlueStacks 5 自带的 adb；换模拟器改 config.json 的 engine.adb_path
DEFAULT_ADB = r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe"

# 打的是无控制台程序，不隐藏窗口的话每调一次 adb 就闪一个黑框
NO_WINDOW = {}
if os.name == "nt":
    NO_WINDOW = {"creationflags": 0x08000000}  # CREATE_NO_WINDOW

# 游戏包名/启动 Activity：模拟器重启、游戏被杀、崩溃停在桌面时用 am start 拉起来
GAME_PACKAGE = "com.checkbox.minershminer"
GAME_ACTIVITY = "com.checkbox.minershminer/.RunnerActivity"
# 模拟器主程序：整个实例退出时由脚本自己拉起来（engine.emulator_path 可覆盖）
DEFAULT_EMULATOR = r"C:\Program Files\BlueStacks_nxt\HD-Player.exe"
EMULATOR_PROCESS = "HD-Player.exe"
# 一次运行内最多自动启动几次模拟器，防止无限重启
MAX_EMULATOR_STARTS = 5
# 画面冻结判定：几个「点了必须变」的位置累计这么多次没变化，就认为游戏卡死
FREEZE_HITS = 3
FREEZE_DIFF = 0.5          # 缩略图平均像素差低于这个算「同一帧」
FREEZE_SIZE = (108, 192)   # 指纹缩略图尺寸


@dataclass
class AdbResult:
    """一次 ADB 进程的完整结果；returncode=1 的含义由具体命令解释。"""

    returncode: int
    stdout: object
    stderr: str = ""
    error: str = ""

    @property
    def ok(self):
        return self.returncode == 0 and not self.error


def _run_adb_process(command, timeout=12, text=True):
    """运行 ADB 并保留退出码/错误输出；异常与合法空输出严格区分。"""
    try:
        proc = subprocess.run(command, capture_output=True, timeout=timeout,
                              **NO_WINDOW)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return AdbResult(-1, "" if text else b"", error=str(exc))
    raw_out = proc.stdout or b""
    raw_err = proc.stderr or b""
    stdout = (raw_out.decode("utf-8", "ignore").strip() if text else raw_out)
    stderr = raw_err.decode("utf-8", "ignore").strip()
    return AdbResult(proc.returncode, stdout, stderr)


class AdbInput:
    """ADB 注入：截屏、点击、滑动全部走 adb，不占用电脑的鼠标键盘。"""

    kind = "adb"

    def __init__(self, adb_path=None, serial=None, press=0.12):
        self.adb = adb_path or DEFAULT_ADB
        self.serial = serial or "127.0.0.1:5555"
        self._press = float(press)
        self.device_size = (0, 0)
        self.error = ""
        self._shot_lock = threading.Lock()

    def shell(self, args, timeout=12):
        result = _run_adb_process([self.adb, "-s", self.serial] + args,
                                  timeout=timeout, text=True)
        self.error = result.error or (result.stderr if result.returncode != 0 else "")
        return result

    def prepare(self):
        connected = _run_adb_process([self.adb, "connect", self.serial],
                                     timeout=10, text=True)
        if connected.error:
            self.error = connected.error

        result = self.shell(["shell", "wm", "size"])
        if not result.ok:
            return False
        out = result.stdout
        if "Override size" in out:
            out = out.split("Override size:")[-1].strip()
        elif "Physical size" in out:
            out = out.split("Physical size:")[-1].strip()
        try:
            w, h = [int(v) for v in out.replace("x", " ").split()[:2]]
        except (TypeError, ValueError):
            return False
        if w <= 0 or h <= 0:
            return False
        self.device_size = (w, h)
        return True

    def list_devices(self):
        """adb devices 里当前在线的 serial 列表（模拟器重启后端口可能变）。"""
        result = _run_adb_process([self.adb, "devices"], timeout=12, text=True)
        if not result.ok:
            self.error = result.error or result.stderr
            return []
        out = []
        for line in result.stdout.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                out.append(parts[0])
        return out

    def screenshot(self):
        """整屏截一张，返回 BGR 图；失败返回 None。"""
        with self._shot_lock:
            result = _run_adb_process(
                [self.adb, "-s", self.serial, "exec-out", "screencap", "-p"],
                timeout=20, text=False)
        if not result.ok:
            self.error = result.error or result.stderr
            return None
        buf = np.frombuffer(result.stdout, np.uint8)
        if buf.size == 0:
            return None
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)

    def tap(self, x, y, press_ms=None):
        """游戏会吞瞬时点击，所以用「同点短滑」模拟按住再松开。"""
        dx, dy = int(round(x)), int(round(y))
        ms = int(max(110, press_ms if press_ms else self._press * 1000))
        return self.shell(["shell", "input", "swipe",
                           str(dx), str(dy), str(dx), str(dy), str(ms)]).ok

    def swipe(self, x1, y1, x2, y2, duration=0.3):
        ms = int(max(60, duration * 1000))
        return self.shell(
            ["shell", "input", "swipe",
             str(int(round(x1))), str(int(round(y1))),
             str(int(round(x2))), str(int(round(y2))), str(ms)],
            timeout=max(15, int(duration) + 10)).ok

    def tap_batch(self, points, press_ms=100, gap=0.10):
        """一条 adb shell 里连点一串坐标：省掉每点一次的进程启动，快 2~3 倍。"""
        if not points:
            return True
        steps = []
        for i, (px, py) in enumerate(points):
            if i:
                steps.append("sleep %.2f" % gap)
            dx, dy = int(round(px)), int(round(py))
            steps.append("input swipe %d %d %d %d %d" % (dx, dy, dx, dy, int(press_ms)))
        budget = len(points) * (press_ms / 1000.0 + gap) + 10
        return self.shell(["shell", "; ".join(steps)],
                          timeout=max(15, budget)).ok


class Device:
    """设备控制：ADB 截图/输入、前台检测、模拟器与游戏进程控制。

    宿主能力全部经 contracts.DeviceIO 端口调用；自愈流程见 engine/recovery.py。
    """

    def __init__(self, options: DeviceOptions, io: DeviceIO,
                 viewport: ViewportPort):
        self._options = options
        self._io = io
        self._viewport = viewport
        self._input = None
        self._emu_starts = 0
        self.game_dead_at = 0.0    # 游戏进程退出的时刻（离线收益等待用）

    # ---------- 只读属性 ----------
    @property
    def serial(self):
        return self._input.serial if self._input is not None else ""

    @property
    def device_size(self):
        return self._input.device_size if self._input is not None else (0, 0)

    @property
    def adb_path(self):
        if self._input is not None:
            return self._input.adb
        return self._options.adb_path or DEFAULT_ADB

    # ---------- 基础动作 ----------
    def long_press(self, x, y, seconds):
        """按住不放 N 秒（Obelisk 的 Attack 长按用）。"""
        if self._io.is_stopped():
            return
        self._io.wait_resume()
        if self._io.is_stopped():
            return
        self._input.swipe(x, y, x, y, max(0.3, float(seconds)))

    def prepare_adb(self):
        """构造 ADB 输入对象并检查 adb 可执行文件；真正连接由 connect_adb 做。"""
        self._input = AdbInput(self._options.adb_path,
                               self._options.adb_serial,
                               press=self._options.press_seconds)
        return os.path.isfile(self._input.adb)

    def raw_screenshot(self):
        return self._input.screenshot()

    def grab(self):
        """ADB 截一帧，返回整屏画面。"""
        frame = self._input.screenshot()
        if frame is None:
            return None
        return np.ascontiguousarray(frame)

    def tap_raw(self, x, y, press_ms=None):
        return self._input.tap(x, y, press_ms=press_ms)

    def tap_batch(self, points, press_ms=100, gap=0.10):
        return self._input.tap_batch(points, press_ms=press_ms, gap=gap)

    def click(self, x, y, press_ms=None):
        if self._io.is_stopped():
            return False
        self._io.wait_resume()
        if self._io.is_stopped():
            return False
        ok = self._input.tap(x, y, press_ms=press_ms)
        if not ok:
            self._io.log("点击 (%d, %d) 下发失败（ADB 未确认）" % (int(x), int(y)))
        return bool(ok)

    def tap_n(self, x, y, times=2, gap=0.45):
        """游戏会吞掉瞬时单击，同一个点按两下才稳。"""
        for _ in range(max(1, int(times))):
            if self._io.is_stopped():
                return
            self._io.wait_resume()
            if self._io.is_stopped():
                return
            self._input.tap(x, y)
            self._io.sleep(gap)

    def drag(self, start, end, duration=0.35):
        self._io.wait_resume()
        self._input.swipe(start[0], start[1], end[0], end[1], duration)

    def read_clipboard_adb(self):
        return read_adb_clipboard(self._input)

    # ---------- 前台 / 进程 ----------
    def _current_focus(self):
        """当前前台的 (包名, Activity)，取不到返回 (None, None)。"""
        result = self._input.shell(
            ["shell", "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'"],
            timeout=12)
        if not result.ok:
            return None, None
        for line in result.stdout.splitlines():
            if "mCurrentFocus" not in line:
                continue
            m = re.search(r"\su\d+\s+([A-Za-z0-9_.]+)/([A-Za-z0-9_.$]+)", line)
            if m:
                return m.group(1), m.group(2)
        return None, None

    def game_foreground(self):
        pkg, _ = self._current_focus()
        return pkg == GAME_PACKAGE

    def focus_state(self):
        """前台状态：game / other / unknown。unknown 是 ADB 没通，不能当成游戏掉线。"""
        pkg, act = self._current_focus()
        if not pkg:
            return "unknown", None, None
        state = "game" if pkg == GAME_PACKAGE else "other"
        if state == "game":
            # 游戏回到前台了，之前记的"退出时刻"作废
            self.game_dead_at = 0.0
        return state, pkg, act

    def game_process_alive(self):
        """明确无进程才返回 False；ADB 故障或未知退出码按存活处理。"""
        result = self._input.shell(["shell", "pidof", GAME_PACKAGE], timeout=10)
        if result.error:
            return True
        transport_words = ("offline", "unauthorized", "closed", "not found",
                           "cannot connect", "connection refused", "device")
        stderr = (result.stderr or "").lower()
        stdout = (result.stdout or "").lower() if isinstance(result.stdout, str) else ""
        detail = stderr + "\n" + stdout
        if any(word in detail for word in transport_words):
            return True
        if result.returncode == 0:
            return bool(stdout.strip())
        if result.returncode == 1 and not stderr.strip():
            return False
        return True

    # ---------- 画面指纹 ----------
    @staticmethod
    def frame_alive(frame):
        """画面是不是真内容：纯黑/纯白/花屏都当没起来。"""
        if frame is None or frame.size == 0:
            return False
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return float(gray.std()) > 12.0 and 6.0 < float(gray.mean()) < 250.0

    @staticmethod
    def fingerprint(frame):
        """整帧缩略灰度指纹，用来判断两次截图是不是同一幅死画面。"""
        if frame is None or frame.size == 0:
            return None
        small = cv2.resize(frame, FREEZE_SIZE, interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.int16)

    @staticmethod
    def frames_differ(a, b):
        """两个指纹是否算「画面变了」；拿不到任一帧时按变了处理，不误判。"""
        if a is None or b is None or a.shape != b.shape:
            return True
        return float(np.abs(a - b).mean()) >= FREEZE_DIFF

    # ---------- 模拟器 / 游戏进程控制 ----------
    def start_game(self, force=False):
        """am start 拉起游戏；force=True 先杀进程，用于卡死恢复。"""
        if force:
            stopped = self._input.shell(["shell", "am", "force-stop", GAME_PACKAGE],
                                        timeout=15)
            if not stopped.ok:
                detail = stopped.error or stopped.stderr or ("退出码 %s" % stopped.returncode)
                self._io.log("强制停止游戏失败：%s" % detail)
                return False
            self._io.sleep(1.5)
        started = self._input.shell(["shell", "am", "start", "-n", GAME_ACTIVITY],
                                    timeout=20)
        if not started.ok:
            detail = started.error or started.stderr or ("退出码 %s" % started.returncode)
            self._io.log("启动游戏失败：%s" % detail)
            return False
        return True

    def emulator_running(self):
        """BlueStacks 主进程是否在跑。查不出来时按“在跑”处理，不乱启动。"""
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq %s" % EMULATOR_PROCESS, "/NH"],
                capture_output=True, timeout=12, **NO_WINDOW)
            text = proc.stdout.decode("utf-8", "ignore").lower()
            return EMULATOR_PROCESS.lower() in text
        except Exception:
            return True

    @staticmethod
    def emulator_pids():
        """用 tasklist CSV 取 HD-Player.exe 的 PID 集合；查不到返回空集合。"""
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq %s" % EMULATOR_PROCESS,
                 "/FO", "CSV", "/NH"],
                capture_output=True, timeout=8, **NO_WINDOW)
            pids = set()
            for line in out.stdout.decode("utf-8", "ignore").splitlines():
                cols = [c.strip('"') for c in line.split('","')]
                if len(cols) >= 2 and cols[0].lower() == EMULATOR_PROCESS.lower():
                    try:
                        pids.add(int(cols[1]))
                    except ValueError:
                        pass
            return pids
        except Exception:
            return set()

    @staticmethod
    def emulator_minimized():
        """BlueStacks 主窗口是否最小化。

        最小化后游戏可能停止渲染，截图拿到的是最后一帧、画面静止是正常的，
        空档帧比对要跳过它，否则会把「没在渲染」当成「卡死」强杀。
        查不到窗口按未最小化处理（照常比对）。
        """
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            pids = Device.emulator_pids()
            if not pids:
                return False
            found = {"min": False}

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def _cb(hwnd, _):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids and user32.IsWindowVisible(hwnd):
                    found["min"] = bool(user32.IsIconic(hwnd))
                    return False
                return True

            user32.EnumWindows(_cb, 0)
            return found["min"]
        except Exception:
            return False

    def emulator_exe(self):
        path = self._io.emulator_path()
        return path if os.path.isfile(path) else ""

    def start_emulator(self):
        """启动 BlueStacks 主程序，返回是否成功发出启动命令。"""
        if self._emu_starts >= MAX_EMULATOR_STARTS:
            self._io.log("本次运行已经自动启动过 %d 次模拟器，不再重启" % self._emu_starts)
            return False
        exe = self.emulator_exe()
        if not exe:
            self._io.log("找不到模拟器程序（%s），没法自动启动" % DEFAULT_EMULATOR)
            return False
        self._emu_starts += 1
        self._io.log("模拟器进程不在，正在启动 BlueStacks（第 %d 次，约 30~60 秒）"
                     % self._emu_starts)
        try:
            subprocess.Popen([exe], **NO_WINDOW)
        except Exception as exc:
            self._io.log("启动模拟器失败：%s" % exc)
            return False
        return True

    def wait_emulator(self, timeout=240):
        """等模拟器起来并且 ADB 连上。"""
        deadline = time.monotonic() + max(30, int(timeout))
        while time.monotonic() < deadline:
            if self._io.is_stopped():
                return False
            if not self._io.sleep(5.0):
                return False
            if self.connect_adb():
                self._io.log("模拟器已启动，ADB 连上了 %s" % self._input.serial)
                self._io.refresh_geometry(log_change=True)
                return True
        self._io.log("等了 %d 秒模拟器还没起来" % timeout)
        return False

    def connect_adb(self):
        """连接 ADB；模拟器重启会换端口，连不上就在 devices 里换一个。"""
        if self._input.prepare():
            return True
        devs = [d for d in self._input.list_devices() if d != self._input.serial]
        if not devs:
            return False
        before = self._input.serial
        before_size = self._input.device_size
        # 优先 5555，其次列表里的第一个
        devs.sort(key=lambda d: (not d.endswith(":5555"), d))
        for dev in devs:
            self._input.serial = dev
            if self._input.prepare():
                self._io.update_state(adb_serial=str(dev))
                self._io.log("ADB 端口变了，已从 %s 换到 %s" % (before, dev))
                try:
                    self._io.refresh_geometry(log_change=True)
                except Exception as exc:
                    self._io.log("刷新分辨率缩放失败：%s" % exc)
                return True
        self._input.serial = before
        self._input.device_size = before_size
        return False

    def dismiss_offline_popup(self, tries=3):
        """游戏重开后会连弹「离线收益选项」和「收益明细」两屏，点 Confirm/Close 点掉。"""
        tpls = []
        for name in ("OfflineConfirm", "OfflineClose"):
            tpl = self._io.template_for_match(name)
            if tpl is None:
                path = os.path.join(TEMPLATE_DIR, name + ".png")
                tpl = imread_unicode(path) if os.path.isfile(path) else None
            if tpl is not None:
                tpls.append((name, tpl))
        if not tpls:
            return
        ky = self._viewport.ky
        try:
            ky = float(ky) if float(ky) > 0 else 1.0
        except (TypeError, ValueError):
            ky = 1.0
        scales = (0.95 * ky, 1.0 * ky, 1.05 * ky)
        for _ in range(max(1, int(tries))):
            if self._io.is_stopped():
                return
            frame = self._input.screenshot()
            if frame is None:
                return
            clicked = False
            for name, tpl in tpls:
                hit = match_one(frame, tpl, 0.85, scales)
                if hit is None:
                    continue
                score, (cx, cy) = hit
                label = "确认" if name.endswith("Confirm") else "关闭"
                self._io.log("点掉离线收益弹窗（%s）(%d,%d) %.2f" % (label, cx, cy, score))
                self.click(cx, cy)
                self._io.sleep(1.6)
                clicked = True
                break
            if not clicked:
                return