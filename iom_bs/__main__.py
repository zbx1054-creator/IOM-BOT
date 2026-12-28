# -*- coding: utf-8 -*-
"""IOM-BOT 入口：单实例、QApplication、托盘、主窗口、引擎线程接线、启动后自动开始。"""

from __future__ import annotations

import os
import sys

# 允许 `python iom_bs/__main__.py` 直接运行（源码版开机自启动命令用）
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import runpy
    runpy.run_module("iom_bs", run_name="__main__")
    raise SystemExit

import ctypes
import time

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import APP_NAME, APP_VERSION
from .app import install_crash_log, set_autostart
from .config import (
    CARD_SHOT_DIR, ICON_PATH, LOGS_DIR, TEMPLATE_DIR, load_config, save_config,
)
from .contracts import CommandKind, EngineCallbacks, EngineCommand, RunSnapshot
from .engine.scheduler import Engine, build_runtime_config, pop_first_matching_entry
from .logbus import LogBus, is_abnormal_entry
from .ui.main_window import MainWindow
from .ui.theme import build_qss
from .ui.tray import Tray

IPC_NAME = "IOM-BOT.ShowWindow"
SINGLE_MUTEX_NAME = "IOM-BOT.SingleInstance"
CTL_COMMANDS = ("pause", "resume", "status")
CTL_RESULT_FILE = "ctl-result.txt"
AUTO_START_DELAY_MS = 3000      # 打开满 3 秒后自动开始挂机
LOG_PUMP_MS = 33                # 日志合批投递（约 30fps）
STATUS_POLL_MS = 400            # 快照轮询间隔

_SINGLE_MUTEX = None


def _send_control(command: str) -> tuple[bool, str]:
    """向已运行实例发控制命令；返回 (是否送达, 回复文本)。"""
    sock = QLocalSocket()
    sock.connectToServer(IPC_NAME)
    if not sock.waitForConnected(500):
        return False, ""
    sock.write(command.encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(500)
    if command == "show":
        sock.disconnectFromServer()
        return True, ""
    data = b""
    deadline = time.monotonic() + 1.5
    while not data.endswith(b"\n"):
        left = int((deadline - time.monotonic()) * 1000)
        if left <= 0:
            break
        if not sock.waitForReadyRead(left):
            break
        data += bytes(sock.readAll())
    sock.disconnectFromServer()
    return True, data.decode("utf-8", "replace").strip()


def _notify_existing():
    """通知已经在跑的实例把窗口叫到前台。"""
    _send_control("show")


def _single_instance_guard() -> bool:
    """Windows 命名互斥量保证只跑一个实例；已有实例则通知它显示窗口并返回 False。"""
    global _SINGLE_MUTEX
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, SINGLE_MUTEX_NAME)
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            _notify_existing()
            return False
        _SINGLE_MUTEX = handle  # 必须持有引用，否则句柄被释放就失效了
        return True
    except Exception:
        return True


def _start_show_server(control) -> QLocalServer:
    """本地控制通道：show / pause / resume / status，非 show 命令回一行状态文本。"""
    QLocalServer.removeServer(IPC_NAME)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(IPC_NAME)

    def _on_conn():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            try:
                conn.waitForReadyRead(500)
                command = bytes(conn.readAll()).decode("utf-8", "replace").strip()
                reply = control(command)
                if reply:
                    conn.write((reply + "\n").encode("utf-8"))
                    conn.flush()
                    conn.waitForBytesWritten(500)
                conn.disconnectFromServer()
            except Exception:
                pass

    server.newConnection.connect(_on_conn)
    return server


def _idle_snapshot() -> RunSnapshot:
    """未运行时的空快照（与引擎 stopped 状态口径一致）。"""
    return RunSnapshot(
        phase="stopped", last_error="", rounds_completed=0, round_display=None,
        round_pending=False, current_name="", current_branch="", step_index=0,
        step_total=0, step_label="", round_done=0, round_total=0,
        obelisk_ready_at=0.0, gap_total=0.0, gap_remaining=0.0, gift_total=0,
        shot_dir=CARD_SHOT_DIR, adb_serial="", obelisk_main_enabled=False,
        obelisk_gap_enabled=False)


class _EngineBridge(QObject):
    """引擎线程 → 界面线程的信号桥（跨线程自动走 QueuedConnection）。"""

    log_line = Signal(str, str)     # (text, item)
    hit = Signal(str, int)          # (name, total)
    done = Signal()
    item_off = Signal(str)          # 引擎主动关闭某脚本时同步界面与配置
    queue_pop = Signal(str, object, object)  # (item, path_keys, entry) 队列任务完成后自动移除
    json_synced = Signal(bool, str) # (ok, message) 游戏 JSON 导出结果
    json_worker_done = Signal()     # 单次手动导出线程收尾


class _MainApp:
    """把主窗口、托盘、引擎线程、日志合批与退出流程接在一起。"""

    def __init__(self, app: QApplication, bus: LogBus, cfg):
        self.qapp = app
        self.bus = bus
        self.cfg = cfg
        self.quitting = False

        self.engine: Engine | None = None
        self._json_worker: Engine | None = None
        self._json_export_busy = False
        self._stopping = False
        self._run_started = 0.0
        self._elapsed = 0.0
        self._last_snap = _idle_snapshot()
        self._bridge = _EngineBridge()

        self.window = MainWindow(cfg)
        self.window.close_requested.connect(self.quit_app)
        self.window.hide_requested.connect(self.hide_to_tray)
        self.window.start_requested.connect(self.start_engine)
        self.window.pause_requested.connect(self.pause_engine)
        self.window.resume_requested.connect(self.resume_engine)
        self.window.stop_requested.connect(self.stop_engine)

        scripts_page = self.window._pages["scripts"]
        settings_page = self.window._pages["settings"]
        scripts_page.jump_log.connect(self.window.show_log_page)
        scripts_page.config_changed.connect(self.on_config_changed)
        scripts_page.export_game_json_requested.connect(self.export_game_json_now)
        settings_page.config_changed.connect(self.on_config_changed)
        settings_page.autostart_changed.connect(self.apply_autostart)
        settings_page.export_game_json_requested.connect(self.export_game_json_now)

        self._bridge.log_line.connect(self._on_log_line)
        self._bridge.hit.connect(self._on_hit)
        self._bridge.done.connect(self._on_engine_done)
        self._bridge.item_off.connect(self._on_item_off)
        self._bridge.queue_pop.connect(self._on_queue_pop)
        self._bridge.json_synced.connect(self._on_json_synced)
        self._bridge.json_worker_done.connect(self._on_json_worker_done)

        self.tray = Tray(ICON_PATH)
        self.tray.show()
        self.tray.show_requested.connect(self.show_window)
        self.tray.quit_requested.connect(self.quit_app)
        self._show_server = _start_show_server(self._on_control)

        pos = cfg.window.pos
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            self.window.move(int(pos[0]), int(pos[1]))
        size = cfg.window.size
        self.window.resize(int(size[0]) if size and size[0] else 1340,
                           int(size[1]) if size and len(size) > 1 and size[1] else 860)

        self.window.apply_status(self._last_snap, 0.0, "stopped")

        # 日志合批：引擎线程的日志先进 LogBus，界面线程每 33ms drain 一次
        self._drain_timer = QTimer()
        self._drain_timer.setInterval(LOG_PUMP_MS)
        self._drain_timer.timeout.connect(self._pump_logs)
        self._drain_timer.start()

        self._poll_timer = QTimer()
        self._poll_timer.setInterval(STATUS_POLL_MS)
        self._poll_timer.timeout.connect(self._poll_engine)
        self._poll_timer.start()

        # 先 drain 一次启动期告警，再按配置决定 3 秒后自动开始
        self._pump_logs()
        if cfg.auto_start:
            QTimer.singleShot(AUTO_START_DELAY_MS, self._auto_start_tick)

    # ------------------------------------------------------------ 窗口/托盘

    def show_window(self):
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def hide_to_tray(self):
        self.window.hide()
        self.tray.notify_hidden()

    # ------------------------------------------------------------ 本地控制通道

    def _ctl_state(self) -> str:
        """与控制通道回复/界面状态同口径的引擎状态文本。"""
        engine = self.engine
        if engine is None:
            snap = self._last_snap
            return "error" if (snap.phase == "error" or snap.last_error) else "stopped"
        if not engine.is_alive():
            return "stopped"
        if self._stopping:
            return "stopping"
        return "paused" if engine.paused else "running"

    def _on_control(self, command: str) -> str:
        """本地 IPC 命令分发（--ctl）：show / pause / resume / status。"""
        if command == "show":
            self.show_window()
            return ""
        if command == "pause":
            self.pause_engine()
            return self._ctl_state()
        if command == "resume":
            self.resume_engine()
            return self._ctl_state()
        if command == "status":
            return self._ctl_state()
        return ""

    # ------------------------------------------------------------ 引擎控制

    def start_engine(self):
        if self.engine is not None:
            return
        if self._json_worker is not None and self._json_worker.is_alive():
            self.bus.publish("游戏JSON 正在导出中，请稍候完成后再开始挂机")
            return
        try:
            runtime = build_runtime_config(self.cfg)
        except Exception as exc:
            self.bus.publish("构建运行配置失败：%s" % exc)
            return
        callbacks = EngineCallbacks(
            on_log=self._bridge.log_line.emit,
            on_hit=self._bridge.hit.emit,
            on_done=self._bridge.done.emit,
            on_item_off=self._bridge.item_off.emit,
            on_json_synced=self._bridge.json_synced.emit,
            on_queue_pop=self._bridge.queue_pop.emit,
        )
        engine = Engine(runtime, callbacks)
        self.engine = engine
        self._stopping = False
        self._run_started = time.time()
        self._elapsed = 0.0
        self._last_snap = _idle_snapshot()
        self.window._pages["scripts"].clear_recent()
        engine.start()
        self._poll_engine()

    def _set_json_export_busy(self, busy: bool, note: str = ""):
        self._json_export_busy = bool(busy)
        self.window._pages["settings"].set_game_json_busy(busy, note)
        self.window._pages["scripts"].set_game_json_busy(busy)

    def export_game_json_now(self):
        """一键前往游戏导出最新 JSON 并写入 logs\\game-stats.json。"""
        if self._json_export_busy or (
                self._json_worker is not None and self._json_worker.is_alive()):
            return
        engine = self.engine
        if engine is not None and engine.is_alive():
            if self._stopping:
                msg = "引擎正在停止中，请稍候完成后再导出"
                self.window._pages["settings"].notify_game_json_synced(False, msg)
                self.bus.publish("游戏JSON " + msg)
                return
            if engine.paused:
                msg = "引擎已暂停，请先继续或停止引擎后再导出"
                self.window._pages["settings"].notify_game_json_synced(False, msg)
                self.bus.publish("游戏JSON " + msg)
                return
            self._set_json_export_busy(True, "已请求导出，等待当前步骤结束后自动执行…")
            engine.submit(EngineCommand(CommandKind.SYNC_GAME_JSON))
            return

        try:
            runtime = build_runtime_config(self.cfg)
        except Exception as exc:
            msg = "构建运行配置失败：%s" % exc
            self.window._pages["settings"].notify_game_json_synced(False, msg)
            self.bus.publish("游戏JSON " + msg)
            return
        callbacks = EngineCallbacks(
            on_log=self._bridge.log_line.emit,
            on_hit=self._bridge.hit.emit,
            on_done=self._bridge.json_worker_done.emit,
            on_json_synced=self._bridge.json_synced.emit,
        )
        worker = Engine(runtime, callbacks, one_shot="game_json")
        self._json_worker = worker
        self._set_json_export_busy(True, "正在连接游戏并导出 JSON，请稍候…")
        worker.start()

    def _on_json_synced(self, ok: bool, message: str):
        self._json_export_busy = False
        self.window._pages["scripts"].set_game_json_busy(False)
        self.window._pages["settings"].notify_game_json_synced(ok, message)
        if ok:
            self.window._pages["scripts"].add_recent(
                "已导出游戏 JSON" + (("（%s）" % message) if message else ""))

    def _on_json_worker_done(self):
        worker = self._json_worker
        if worker is not None:
            try:
                worker.join(0.1)
            except Exception:
                pass
            if not worker.is_alive():
                self._json_worker = None
        if self._json_export_busy:
            self._set_json_export_busy(False)

    def pause_engine(self):
        if self.engine is not None and self.engine.is_alive():
            self.engine.pause()
            self._poll_engine()

    def resume_engine(self):
        if self.engine is not None and self.engine.is_alive():
            self.engine.resume()
            self._poll_engine()

    def stop_engine(self):
        if self.engine is not None and self.engine.is_alive():
            self._stopping = True
            self.engine.stop()
            self._poll_engine()

    def _auto_start_tick(self):
        if self.quitting or self.engine is not None:
            return
        if getattr(self.cfg, "auto_start", False):
            self.start_engine()

    def _poll_engine(self):
        """每 400ms：读引擎快照刷新界面；线程退出时收尾。"""
        engine = self.engine
        if engine is None:
            snap = self._last_snap
            state = "error" if (snap.phase == "error" or snap.last_error) else "stopped"
            self.window.apply_status(snap, self._elapsed, state)
            return
        snap = engine.snapshot()
        if engine.is_alive():
            self._last_snap = snap
            self._elapsed = time.time() - self._run_started
            if self._stopping:
                state = "stopping"
            elif engine.paused:
                state = "paused"
            else:
                state = "running"
        else:
            # 线程已结束：保留最后统计（停止保留），释放引擎引用
            self._elapsed = max(0.0, time.time() - self._run_started)
            self._last_snap = snap
            self.engine = None
            self._stopping = False
            state = "error" if (snap.last_error or snap.phase == "error") else "stopped"
        self.window.apply_status(snap, self._elapsed, state)

    def _on_engine_done(self):
        # 引擎正常收尾（stop_after / 异常 / 外部停止）时立即刷新一次，不等下一次轮询
        if not self.quitting:
            self._poll_engine()

    # ------------------------------------------------------------ 日志/识别回调

    def _on_log_line(self, text: str, item: str):
        """引擎线程信号 → 界面线程：进 LogBus（落盘 + 排队）。"""
        self.bus.publish(text, item)

    def _pump_logs(self):
        entries = self.bus.drain()
        if not entries:
            return
        self.window._pages["log"].add_entries(entries)
        scripts_page = self.window._pages["scripts"]
        for entry in entries:
            if entry.category == "warn" or is_abnormal_entry(entry.text):
                scripts_page.add_recent("异常：" + entry.text)

    def _on_hit(self, name: str, total: int):
        self.window._pages["scripts"].add_recent("命中 %s（累计 %d）" % (name, total))

    def _on_item_off(self, name: str):
        item = self.cfg.scripts.items.get(name)
        if isinstance(item, dict) and item.get("enabled"):
            item["enabled"] = False
            self.window._pages["scripts"].set_item_enabled(name, False)
            save_config(self.cfg, log=self.bus.publish)

    def _on_queue_pop(self, name: str, path_keys, entry):
        item = self.cfg.scripts.items.get(name)
        if isinstance(item, dict) and isinstance(entry, dict):
            if pop_first_matching_entry(item, tuple(path_keys or ()), entry):
                save_config(self.cfg, log=self.bus.publish)

    # ------------------------------------------------------------ 配置

    def on_config_changed(self):
        ok = False
        try:
            ok = save_config(self.cfg, log=self.bus.publish)
        except Exception as exc:
            self.bus.publish("配置保存异常：%s" % exc)
        if not ok:
            self.window._pages["settings"].notify_saved(False, "写入 config.json 失败，详见日志")
            return
        note = ""
        engine = self.engine
        if engine is not None and engine.is_alive():
            try:
                engine.apply_config(build_runtime_config(self.cfg))
                note = " · 已同步运行中的引擎"
            except Exception as exc:
                self.bus.publish("同步引擎配置失败：%s" % exc)
        self.window._pages["settings"].notify_saved(True, note)
        self.bus.publish("配置已保存到 config.json" + ("，并同步到运行中的引擎" if note else ""))

    def apply_autostart(self, enable: bool):
        ok, info = set_autostart(bool(enable))
        if ok:
            self.bus.publish("开机自启动已%s" % ("开启" if enable else "关闭"))
        else:
            self.bus.publish("开机自启动设置失败：%s" % info)
            self.window._pages["settings"].on_shown()

    # ------------------------------------------------------------ 退出

    def quit_app(self):
        if self.quitting:
            return
        self.quitting = True
        self._drain_timer.stop()
        self._poll_timer.stop()
        engine = self.engine
        if engine is not None and engine.is_alive():
            try:
                engine.stop()
                engine.join(2.0)
            except Exception:
                pass
        self.engine = None
        worker = self._json_worker
        if worker is not None and worker.is_alive():
            try:
                worker.stop()
                worker.join(2.0)
            except Exception:
                pass
        self._json_worker = None
        self.cfg.window.pos = [self.window.x(), self.window.y()]
        self.cfg.window.size = [self.window.width(), self.window.height()]
        save_config(self.cfg)
        self.window.shutdown()
        self.window._allow_close = True
        self.tray.hide()
        self.window.close()
        self.bus.close()
        self.qapp.quit()


def _run_ctl(command: str) -> int:
    """命令行控制客户端：--ctl pause|resume|status；回复写 logs\\ctl-result.txt。"""
    if command not in CTL_COMMANDS:
        return 2
    _core = QCoreApplication(sys.argv[:1])
    ok, reply = _send_control(command)
    if not ok:
        reply = "IOM-BOT 未在运行"
    elif not reply:
        reply = "IOM-BOT 无响应"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(os.path.join(LOGS_DIR, CTL_RESULT_FILE), "w", encoding="utf-8") as fp:
            fp.write(reply + "\n")
    except OSError:
        pass
    if sys.stdout is not None:
        print(reply)
    return 0 if ok and reply != "IOM-BOT 无响应" else 1


def main() -> int:
    argv = sys.argv[1:]
    if "--ctl" in argv:
        idx = argv.index("--ctl")
        command = argv[idx + 1].strip().lower() if idx + 1 < len(argv) else ""
        return _run_ctl(command)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyleSheet(build_qss())

    if not _single_instance_guard():
        return 0
    install_crash_log()
    try:
        os.makedirs(TEMPLATE_DIR, exist_ok=True)
    except OSError:
        pass
    # 必须在创建第一个窗口之前设专属 AppUserModelID，任务栏才会用本程序图标
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "IOM-BOT.%s" % APP_VERSION)
    except Exception:
        pass

    bus = LogBus(LOGS_DIR)
    result = load_config()
    cfg = result.config
    for warning in result.warnings:
        bus.publish(warning)
    if result.needs_write:
        save_config(cfg, log=bus.publish)

    main_app = _MainApp(app, bus, cfg)
    main_app.show_window()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())