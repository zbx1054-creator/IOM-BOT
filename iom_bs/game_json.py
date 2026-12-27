# -*- coding: utf-8 -*-
"""共享游戏 JSON 数据底座：持久化读写、双保险剪贴板、大数字解析与格式化。

纯基础层模块（不导入 ui / engine），供引擎轮前自动抓取与各类下游计算器共用。
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import re
import time

GAME_JSON_SCHEMA_VERSION = 1
GAME_JSON_INTERVAL_MIN = 1
GAME_JSON_INTERVAL_MAX = 1440
GAME_JSON_INTERVAL_DEFAULT = 30
GAME_JSON_RETRY_SECONDS = 300       # 抓取失败短冷却（5 分钟），绝不阻塞其他脚本

# 11 种无人机套装（按 Suits 页网格 0..10 顺序；与 Export Stats To JSON 字段对应）
DRONE_SUITS = (
    ("Bomb Bear Suit", "bear"),
    ("Chain Bomber Suit", "chain"),
    ("Midas Suit", "midas"),
    ("Frogger Suit", "frogger"),
    ("Veinseeker Suit", "veinseeker"),
    ("Starburst Suit", "starburst"),
    ("Elixir Suit", "elixir"),
    ("Void Suit", "void"),
    ("Angler Suit", "angler"),
    ("Prism Suit", "prism"),
    ("Minotaur Suit", "minotaur"),
)
DRONE_SUIT_NAMES = tuple(name for name, _ in DRONE_SUITS)
DRONE_SUIT_INDEX = {name: idx for idx, (name, _) in enumerate(DRONE_SUITS)}
VOID_SUIT_NAME = "Void Suit"

# 游戏大数字后缀（小写），按 10^3 递增（对齐 V3.4.6 Floors!AX 公式与游戏内 Standard 记法）
_NUM_SUFFIXES = (
    "k", "m", "b", "t", "q", "qi", "sx", "sp", "oc", "no",
    "dc", "udc", "ddc", "tdc", "qdc", "qidc", "sxdc", "spdc", "ocdc", "nodc",
)
_SUFFIX_MULT = {suf: 1000.0 ** (i + 1) for i, suf in enumerate(_NUM_SUFFIXES)}
# Wiki W4 Gilded 表使用 qadc 作为 10^45（与 qdc 等价）
_SUFFIX_MULT["qadc"] = 1000.0 ** 15
_NUM_RE = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*(?:[eE]\+?(\d+)|([a-zA-Z]+))?\s*$"
)


def parse_game_number(text) -> float | None:
    """解析游戏大数字：支持纯数字、逗号分隔、科学计数法（1.23e12）及后缀（500m / 1.5qi）。"""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        val = float(text)
        return val if math.isfinite(val) and val >= 0 else None
    raw = str(text or "").strip().replace(",", "").replace(" ", "")
    if not raw:
        return None
    # OCR 常见轻度误读归一（仅在数字上下文里处理明显字符）
    m = _NUM_RE.match(raw)
    if not m:
        return None
    base = float(m.group(1))
    if base < 0:
        return None
    exp_str = m.group(2)
    suf_str = m.group(3)
    if exp_str is not None:
        val = float("%se%s" % (m.group(1), exp_str))
        return val if math.isfinite(val) else None
    if suf_str is not None:
        mult = _SUFFIX_MULT.get(suf_str.lower())
        if mult is None:
            return None
        val = base * mult
        return val if math.isfinite(val) else None
    return base if math.isfinite(base) else None


def format_game_number(value: float | None) -> str:
    """把大数字格式化为易读短串（小值整数/两位小数，大值科学计数法）。"""
    if value is None or not math.isfinite(float(value)):
        return "—"
    v = float(value)
    if v < 1e6:
        if abs(v - round(v)) < 1e-6:
            return str(int(round(v)))
        return "%.2f" % v
    exp = int(math.floor(math.log10(abs(v))))
    mant = v / (10.0 ** exp)
    return "%.2fe%d" % (mant, exp)


def clamp_json_interval(minutes) -> int:
    try:
        val = int(minutes)
    except (TypeError, ValueError):
        return GAME_JSON_INTERVAL_DEFAULT
    return max(GAME_JSON_INTERVAL_MIN, min(GAME_JSON_INTERVAL_MAX, val))


def validate_game_stats_payload(raw_text: str) -> tuple[dict | None, str]:
    """校验从剪贴板读到的文本是否为合法 Idle Obelisk Miner Stats JSON。"""
    text = str(raw_text or "").strip()
    if not text or not text.startswith("{"):
        return None, "内容不是 JSON 对象"
    try:
        data = json.loads(text)
    except ValueError as exc:
        return None, "JSON 解析失败：%s" % exc
    if not isinstance(data, dict):
        return None, "JSON 根节点不是对象"
    stats = data.get("stats")
    if not isinstance(stats, dict) or len(stats) < 20:
        return None, "缺少 stats 字段或字段数过少"
    if "current_floor" not in stats and "worlds_unlocked" not in stats:
        return None, "不是有效的 IOM Stats JSON"
    return data, ""


def load_game_json_cache(path: str) -> tuple[dict, bool]:
    """读取落盘的游戏 JSON 缓存，返回 (record, ok)。

    record 结构：{schema, fetched_at, next_update_at, version, data}。
    """
    empty = {
        "schema": GAME_JSON_SCHEMA_VERSION,
        "fetched_at": 0.0,
        "next_update_at": 0.0,
        "version": "",
        "data": None,
    }
    if not path or not os.path.isfile(path):
        return empty, False
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return empty, False
    if not isinstance(raw, dict) or not isinstance(raw.get("data"), dict):
        return empty, False
    stats = (raw["data"] or {}).get("stats")
    if not isinstance(stats, dict):
        return empty, False
    return {
        "schema": int(raw.get("schema", GAME_JSON_SCHEMA_VERSION)),
        "fetched_at": float(raw.get("fetched_at", 0.0) or 0.0),
        "next_update_at": float(raw.get("next_update_at", 0.0) or 0.0),
        "version": str(raw.get("version") or raw["data"].get("version") or ""),
        "data": raw["data"],
    }, True


def save_game_json_cache(path: str, payload: dict, *,
                         fetched_at: float | None = None,
                         next_update_at: float = 0.0) -> bool:
    """原子落盘最新一份游戏 JSON（带抓取与下次更新时间元数据）。"""
    now = time.time() if fetched_at is None else float(fetched_at)
    record = {
        "schema": GAME_JSON_SCHEMA_VERSION,
        "fetched_at": now,
        "next_update_at": float(next_update_at or 0.0),
        "version": str(payload.get("version") or ""),
        "data": payload,
    }
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def equipped_drones_from_stats(stats: dict) -> list[str]:
    """从游戏导出的 stats 字典提取当前已装备的无人机套装名列表。"""
    if not isinstance(stats, dict):
        return []
    out = []
    for name, key in DRONE_SUITS:
        if bool(stats.get("is_drone_%s_equipped" % key, False)):
            out.append(name)
    return out


def owned_drones_from_stats(stats: dict) -> set[str]:
    """从 stats['drones_suit_owned_array'] 提取已拥有无人机套装名集合。"""
    if not isinstance(stats, dict):
        return set(DRONE_SUIT_NAMES)
    arr = stats.get("drones_suit_owned_array")
    if not isinstance(arr, list) or not arr:
        return set(DRONE_SUIT_NAMES)
    owned = set()
    for idx, (name, _) in enumerate(DRONE_SUITS):
        if idx < len(arr) and bool(arr[idx]):
            owned.add(name)
    return owned


def drone_slot_cap_from_stats(stats: dict) -> int:
    """读取账号当前可同时装备的无人机槽位数（1..5）。"""
    if not isinstance(stats, dict):
        return 5
    try:
        cnt = int(float(stats.get("drone_count", 5) or 5))
    except (TypeError, ValueError):
        return 5
    return max(1, min(5, cnt))


# ---------------------------------------------------------------- Windows 剪贴板（双保险降级通道）

_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002


def read_windows_clipboard() -> tuple[str | None, bool]:
    """用 Win32 API 读 Windows 剪贴板文本；返回 (text_or_None, ok)。

    仅在 Windows 下可用；剪贴板无文本时返回 ("", True)，被占用返回 (None, False)。
    """
    if os.name != "nt":
        return None, False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_int
    user32.CloseClipboard.restype = ctypes.c_int
    user32.IsClipboardFormatAvailable.argtypes = [ctypes.c_uint]
    user32.IsClipboardFormatAvailable.restype = ctypes.c_int
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_int

    opened = False
    for _ in range(5):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.03)
    if not opened:
        return None, False
    try:
        if not user32.IsClipboardFormatAvailable(_CF_UNICODETEXT):
            return "", True
        handle = user32.GetClipboardData(_CF_UNICODETEXT)
        if not handle:
            return "", True
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None, False
        try:
            text = ctypes.wstring_at(ptr)
            return text, True
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_windows_clipboard(text: str | None) -> bool:
    """用 Win32 API 写回 Windows 剪贴板文本（用于读取完 JSON 后立即还原用户原剪贴板）。"""
    if os.name != "nt":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_int
    user32.EmptyClipboard.restype = ctypes.c_int
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.CloseClipboard.restype = ctypes.c_int
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_int
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p

    opened = False
    for _ in range(5):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.03)
    if not opened:
        return False
    try:
        user32.EmptyClipboard()
        if not text:
            return True
        buf = ctypes.create_unicode_buffer(text)
        size = ctypes.sizeof(buf)
        handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE, size)
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            kernel32.GlobalFree(handle)
            return False
        try:
            ctypes.memmove(ptr, buf, size)
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(_CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def read_adb_clipboard(adb_input) -> str | None:
    """尝试纯 ADB 读取安卓剪贴板（Android 10+ 支持 cmd clipboard get-text；失败返回 None）。"""
    if adb_input is None:
        return None
    try:
        res = adb_input.shell(["shell", "cmd", "clipboard", "get-text"], timeout=5)
    except Exception:
        return None
    if not res.ok:
        return None
    out = (res.stdout or "").strip()
    if not out or "No shell command" in out or not out.startswith("{"):
        return None
    return out
