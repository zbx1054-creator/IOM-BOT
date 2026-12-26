# -*- coding: utf-8 -*-
"""生命周期编排：崩溃日志、开机自启动、退出收尾。"""

from __future__ import annotations

import os
import sys
import threading
import time
import traceback

from .config import BASE_DIR, LOGS_DIR

# 开机自启动注册表项（HKCU Run，不需要管理员权限）；
# 与原版 IdleObeliskMinerAssistant 分开，避免互相覆盖
AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "IOM-BOT"

_crash_fp = None


def install_crash_log():
    """闪退留证据：未捕获异常和原生崩溃都写到 logs\\crash.log。"""
    global _crash_fp
    import faulthandler
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
    except Exception:
        pass
    path = os.path.join(LOGS_DIR, "crash.log")
    try:
        fp = open(path, "a", encoding="utf-8")
        fp.write("\n===== 启动 %s =====\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        fp.flush()
        faulthandler.enable(file=fp, all_threads=True)
    except Exception:
        fp = None
    _crash_fp = fp

    def _write(title, text):
        if fp is None:
            return
        try:
            fp.write("[%s] %s\n%s\n" % (time.strftime("%H:%M:%S"), title, text))
            fp.flush()
        except Exception:
            pass

    def _hook(exc_type, exc, tb):
        _write("未捕获异常",
               "".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    def _thread_hook(args):
        if args.exc_type is SystemExit:
            return
        _write("线程异常 %s" % getattr(args.thread, "name", "?"),
               "".join(traceback.format_exception(args.exc_type, args.exc_value,
                                                  args.exc_traceback)))

    sys.excepthook = _hook
    try:
        threading.excepthook = _thread_hook
    except Exception:
        pass
    return fp


def autostart_command() -> str:
    """写进注册表的启动命令：打包版直接用 exe，源码版用 pythonw 跑 iom_bs/__main__.py。"""
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    runner = pyw if os.path.isfile(pyw) else exe
    entry = os.path.join(BASE_DIR, "iom_bs", "__main__.py")
    return '"%s" "%s"' % (runner, entry)


def autostart_enabled() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as key:
            try:
                value, _ = winreg.QueryValueEx(key, AUTOSTART_NAME)
                return bool(value)
            except FileNotFoundError:
                return False
    except Exception:
        return False


def set_autostart(enable: bool) -> tuple[bool, str]:
    """开/关开机自启动，返回 (是否成功, 实际写入的命令或错误信息)。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
            if enable:
                command = autostart_command()
                winreg.SetValueEx(key, AUTOSTART_NAME, 0, winreg.REG_SZ, command)
                back, _ = winreg.QueryValueEx(key, AUTOSTART_NAME)
                return True, back
            try:
                winreg.DeleteValue(key, AUTOSTART_NAME)
            except FileNotFoundError:
                pass
            return True, ""
    except Exception as exc:
        return False, str(exc)