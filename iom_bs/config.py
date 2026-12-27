# -*- coding: utf-8 -*-
"""配置：路径常量、脚本归属常量、默认值、加载校验、保存（损坏备份 + 原子写）。

配置边界（方案 1A）：config.json 只保留常用可调项；坐标、区域、等待秒数、
内部阈值固定在 vision.py / 脚本常量。配置结构版本 CONFIG_VERSION = 2，
不读取旧版 v1.31 的键；旧文件在首次保存前按 2A 备份到 logs\\config-backup\\。
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass

from . import CONFIG_VERSION

# ---------------------------------------------------------------- 路径常量

if getattr(sys, "frozen", False):
    # 打包版（onedir）：配置、模板、模型和日志都放在 exe 旁边，可随时替换
    BASE_DIR = os.path.dirname(sys.executable)
    # 图标与界面小资源由 --add-data 打进 _internal\（sys._MEIPASS），与 exe 同级目录无关
    ASSETS_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    # 源码版：iom_bs 包的上一级是项目根目录（有 templates/ 或 config.json）
    _pkg_dir = os.path.dirname(os.path.abspath(__file__))
    _parent = os.path.dirname(_pkg_dir)
    if (os.path.isfile(os.path.join(_parent, "config.json"))
            or os.path.isdir(os.path.join(_parent, "templates"))):
        BASE_DIR = _parent
    else:
        BASE_DIR = _pkg_dir
    ASSETS_DIR = os.path.join(_pkg_dir, "assets")

ICON_PATH = os.path.join(ASSETS_DIR, "app.ico")

CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
DATA_DIR = os.path.join(BASE_DIR, "data")
BEST_FLOOR_DATA_PATH = os.path.join(DATA_DIR, "best_floor_data.json")
STATUE_COSTS_DATA_PATH = os.path.join(DATA_DIR, "statue_costs.json")
STARGAZING_DATA_PATH = os.path.join(DATA_DIR, "stargazing_data.json")
MODELS_DIR = os.path.join(BASE_DIR, "models", "rapidocr")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
CARD_SHOT_DIR = os.path.join(LOGS_DIR, "card-shots")
CONFIG_BACKUP_DIR = os.path.join(LOGS_DIR, "config-backup")
FREEZE_DUMP_DIR = os.path.join(LOGS_DIR, "freeze-dump")
CODES_STATE_PATH = os.path.join(LOGS_DIR, "codes-state.json")
GAME_JSON_PATH = os.path.join(LOGS_DIR, "game-stats.json")
AUTOFARM_STATE_PATH = os.path.join(LOGS_DIR, "autofarm-state.json")
CONSTRUCT_STATE_PATH = os.path.join(LOGS_DIR, "construct-state.json")
STATUE_CACHE_PATH = os.path.join(LOGS_DIR, "statue-wiki-cache.json")
STARGAZING_STATE_PATH = os.path.join(LOGS_DIR, "stargazing-state.json")
STARGAZING_CACHE_PATH = os.path.join(LOGS_DIR, "stargazing-wiki-cache.json")

# ---------------------------------------------------------------- 脚本归属常量

# 子项名称固定，不可改名：有模板的子项模板文件名必须与之一致
ITEM_NAMES = ["Construct", "Stargazing", "AutoFarm", "Card", "Store", "Lootbug",
              "Founder&Lootfrog", "Bomb", "Obelisk", "Drone", "Event", "Arcanist", "Codes"]
CONSTRUCT_ITEM = "Construct"
STARGAZING_ITEM = "Stargazing"
AUTOFARM_ITEM = "AutoFarm"
EVENT_ITEM = "Event"
ARCANIST_ITEM = "Arcanist"
CODES_ITEM = "Codes"
# 固定分支归属：所有脚本只能在本集合对应的分支内拖动排序（当前版本不再有跨分支脚本）
MAIN_ONLY_ITEMS = {CONSTRUCT_ITEM, STARGAZING_ITEM, AUTOFARM_ITEM,
                   "Card", "Store", "Lootbug", "Founder&Lootfrog", "Bomb", "Drone"}
GAP_ONLY_ITEMS = {EVENT_ITEM, ARCANIST_ITEM, "Obelisk", CODES_ITEM}
# Construct 自动建造雕像常量
STATUE_STAGES = ("normal", "gilded", "platinized")
STATUE_STAGE_LABELS = {
    "normal": "建造 (Normal)",
    "gilded": "镀金 (Gilded)",
    "platinized": "白金化 (Platinized)",
}
CONSTRUCT_WIKI_REFRESH_DEFAULT_HOURS = 24
CONSTRUCT_WIKI_REFRESH_MIN_HOURS = 1
CONSTRUCT_WIKI_REFRESH_MAX_HOURS = 168
# Stargazing 自动观星常量
STARGAZING_UPGRADE_MODES = ("queue", "cheapest")
STARGAZING_QUEUE_MAX = 30
STARGAZING_WIKI_REFRESH_DEFAULT_HOURS = 24
STARGAZING_WIKI_REFRESH_MIN_HOURS = 1
STARGAZING_WIKI_REFRESH_MAX_HOURS = 168
# 游戏 JSON 轮前抓取间隔（分钟，设置页可调）
GAME_JSON_INTERVAL_MIN = 1
GAME_JSON_INTERVAL_MAX = 1440
GAME_JSON_INTERVAL_DEFAULT = 30
# AutoFarm 4 套无人机预设键名
AUTOFARM_PRESET_KEYS = ("ore_void", "ore_no_void", "vein_void", "vein_no_void")
AUTOFARM_QUEUE_MAX = 50
# Codes 脚本检查间隔（小时，⚙ 可调）；成功后按间隔等下一轮，异常时按 30 分钟重试
CODES_INTERVAL_MIN_HOURS = 1
CODES_INTERVAL_MAX_HOURS = 24
CODES_INTERVAL_DEFAULT_HOURS = 6

# 炸弹面板 13 种炸弹：名称 -> 面板里的点击坐标（上排 6 个 + 下排 7 个）
BOMB_CELLS = [
    ("Gem Bomb (G)", (163, 1330)),
    ("Cherry Bomb", (273, 1330)),
    ("Battery Bomb", (383, 1330)),
    ("D20 Bomb", (493, 1330)),
    ("Founders Bomb", (603, 1330)),
    ("Veinmorpher (G)", (713, 1330)),
    ("Basic Bomb", (163, 1450)),
    ("Chain Bomb", (273, 1450)),
    ("Bomb Of Plenty (G)", (383, 1450)),
    ("Exp Bomb (G)", (493, 1450)),
    ("MEGABOMB", (603, 1450)),
    ("Infinity Bomb", (713, 1450)),
    ("Transmuter Bomb (G)", (823, 1450)),
]
BOMB_NAMES = [name for name, _ in BOMB_CELLS]

# Event 拾取模式（当前命名）：gift 等价旧版 gift_only；雪花模式为占位
EVENT_MODES = ("snowflake_resource_gift", "resource_gift", "gift")
EVENT_MODE_LABELS = {
    "snowflake_resource_gift": "雪花 + 资源 + gift（占位）",
    "resource_gift": "资源 + gift",
    "gift": "gift",
}
GIFT_QUIET_DEFAULT_MINUTES = 90
GIFT_QUIET_MAX_MINUTES = 1440


def normalize_script_partition(order, gap_order, names=None):
    """把挂机脚本与间隔脚本规范成互斥且覆盖全部已注册脚本的两个列表。

    固定分支的脚本无论配置写在哪只保留在对应分支；重复项保留在主列表，
    缺失项按归属补全（间隔专属脚本补进间隔列表，其余补进主列表）。
    """
    names = list(ITEM_NAMES if names is None else names)
    valid = set(names)
    main, gap, seen = [], [], set()
    sources = ((order, main, GAP_ONLY_ITEMS), (gap_order, gap, MAIN_ONLY_ITEMS))
    for seq, out, blocked in sources:
        if not isinstance(seq, (list, tuple)):
            continue
        for name in seq:
            if name in valid and name not in seen and name not in blocked:
                seen.add(name)
                out.append(name)
    for name in names:
        if name not in seen:
            if name in GAP_ONLY_ITEMS:
                gap.append(name)
            else:
                main.append(name)
            seen.add(name)
    return main, gap


# ---------------------------------------------------------------- 默认配置

def default_config() -> dict:
    """方案 §5 的默认配置（schema version 2）。"""
    return {
        "version": CONFIG_VERSION,
        "engine": {
            "adb_path": r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
            "adb_serial": "127.0.0.1:5555",
            "device_base": [1080, 1920],
            "interval_ms": 400,
            "press_ms": 120,
            "run_once_timeout": 120,
            "item_timeout": 30,
            "card_shot": True,
            "card_shot_keep_days": 7,
            "scales": [0.97, 1.0, 1.03],
        },
        "auto_start": False,
        "game_json": {
            "enabled": False,
            "interval_minutes": GAME_JSON_INTERVAL_DEFAULT,
        },
        "window": {"pos": [439, 30], "size": [1340, 0]},
        "loop": {"gap_minutes": 15, "gap_seconds": 0},
        "scripts": {
            "main_order": ["Construct", "Stargazing", "AutoFarm", "Card", "Store",
                           "Lootbug", "Founder&Lootfrog", "Bomb", "Drone"],
            "gap_order": ["Obelisk", "Event", "Arcanist", "Codes"],
            "items": {
                "Construct": {
                    "enabled": False,
                    "target_stage": "normal",
                    "target_count": 9,
                    "max_hours": 0.0,
                    "wiki_refresh_hours": CONSTRUCT_WIKI_REFRESH_DEFAULT_HOURS,
                    "batch_mode_statues": 1,
                    "switch_contract_on_mode_change": False,
                },
                "Stargazing": {
                    "enabled": False,
                    "hold_center": False,
                    "skip_game_speed_debuff": True,
                    "skip_bomb_slow_debuff": True,
                    "star_queue": [],
                    "drones": [],
                    "auto_bomb": "",
                    "switch_contract_before_star": False,
                    "regular_upgrades": {
                        "enabled": False,
                        "mode": "queue",
                        "queue": [],
                        "cheapest_list": [],
                        "farm_missing_vein": False,
                    },
                    "super_star_upgrades": {
                        "enabled": False,
                        "mode": "queue",
                        "queue": [],
                        "cheapest_list": [],
                    },
                    "black_hole": {
                        "enabled": False,
                        "target_level": 1,
                    },
                    "wiki_refresh_hours": STARGAZING_WIKI_REFRESH_DEFAULT_HOURS,
                },
                "AutoFarm": {
                    "enabled": False,
                    "queue": [],
                    "show_w4_for_w1_w3": False,
                    "vein_morph_chance": 0.0,
                    "vein_golden_chance": 0.0,
                    "switch_contract_before_farm": False,
                    "drone_presets": {
                        "ore_void": [],
                        "ore_no_void": [],
                        "vein_void": [],
                        "vein_no_void": [],
                    },
                    "finish_default": {
                        "enabled": True,
                        "floor": 1,
                        "drones": [],
                        "auto_bomb": "Bomb Of Plenty (G)",
                    },
                },
                "Card": {"enabled": True},
                "Drone": {"enabled": True, "upgrade": True, "buy_oil": True, "refuel": True},
                "Store": {"enabled": True, "min_fill": 0.5},
                "Founder&Lootfrog": {"enabled": True},
                "Lootbug": {"enabled": True, "drift_threshold": 150},
                "Bomb": {"enabled": True,
                         "queue": ["Cherry Bomb", "Gem Bomb (G)", "Battery Bomb",
                                   "D20 Bomb", "Founders Bomb"],
                         "close_panel": True},
                "Obelisk": {"enabled": False, "hold_seconds": 66, "cooldown_seconds": 35},
                "Event": {"enabled": True, "pick_mode": "resource_gift",
                          "gift_quiet_minutes": 90},
                "Arcanist": {"enabled": True},
                "Codes": {"enabled": True,
                          "interval_hours": CODES_INTERVAL_DEFAULT_HOURS},
            },
        },
    }


# ---------------------------------------------------------------- Config 数据模型


@dataclass
class EngineConfig:
    adb_path: str
    adb_serial: str
    device_base: list
    interval_ms: int
    press_ms: int
    run_once_timeout: float
    item_timeout: float
    card_shot: bool
    card_shot_keep_days: int
    scales: list


@dataclass
class WindowConfig:
    pos: list
    size: list


@dataclass
class LoopConfig:
    gap_minutes: int
    gap_seconds: int


@dataclass
class GameJsonConfig:
    enabled: bool = False
    interval_minutes: int = GAME_JSON_INTERVAL_DEFAULT


@dataclass
class ScriptsConfig:
    main_order: list
    gap_order: list
    items: dict


@dataclass
class Config:
    version: int = CONFIG_VERSION
    engine: EngineConfig = None
    auto_start: bool = False
    game_json: GameJsonConfig = None
    window: WindowConfig = None
    loop: LoopConfig = None
    scripts: ScriptsConfig = None

    def to_dict(self) -> dict:
        """序列化为 config.json 的结构。"""
        gj = self.game_json or GameJsonConfig()
        return {
            "version": self.version,
            "engine": {
                "adb_path": self.engine.adb_path,
                "adb_serial": self.engine.adb_serial,
                "device_base": list(self.engine.device_base),
                "interval_ms": self.engine.interval_ms,
                "press_ms": self.engine.press_ms,
                "run_once_timeout": self.engine.run_once_timeout,
                "item_timeout": self.engine.item_timeout,
                "card_shot": bool(self.engine.card_shot),
                "card_shot_keep_days": self.engine.card_shot_keep_days,
                "scales": [float(s) for s in self.engine.scales],
            },
            "auto_start": bool(self.auto_start),
            "game_json": {
                "enabled": bool(gj.enabled),
                "interval_minutes": int(gj.interval_minutes),
            },
            "window": {"pos": list(self.window.pos), "size": list(self.window.size)},
            "loop": {"gap_minutes": self.loop.gap_minutes,
                     "gap_seconds": self.loop.gap_seconds},
            "scripts": {
                "main_order": list(self.scripts.main_order),
                "gap_order": list(self.scripts.gap_order),
                "items": copy.deepcopy(self.scripts.items),
            },
        }

    def item(self, name: str) -> dict:
        return self.scripts.items.get(name) or {}


# ---------------------------------------------------------------- 校验工具


def _type_ok(value, default) -> bool:
    """宽松类型校验：bool 不能当数字，数字可接受 int/float。"""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str)
    if isinstance(default, list):
        return isinstance(value, list)
    return True


def _take(section: dict, key: str, default, warnings: list, path: str):
    """缺键补默认（不告警）；类型不符回退默认并记日志。"""
    if not isinstance(section, dict) or key not in section:
        return copy.deepcopy(default)
    value = section[key]
    if isinstance(default, list):
        # 数值列表逐项校验
        if (isinstance(value, list) and value
                and all(_type_ok(v, default[0]) for v in value)):
            return [type(default[0])(v) for v in value]
        warnings.append("%s 类型不符，已回退默认值" % path)
        return copy.deepcopy(default)
    if not _type_ok(value, default):
        warnings.append("%s 类型不符，已回退默认值" % path)
        return copy.deepcopy(default)
    if isinstance(default, int) and not isinstance(default, bool):
        return int(value)
    if isinstance(default, float):
        return float(value)
    return value


def _section(data: dict, key: str, warnings: list) -> dict:
    value = data.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        warnings.append("%s 不是对象，已回退默认值" % key)
        return {}
    return value


def _clean_drone_list(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for s in raw:
        if isinstance(s, str) and s.strip() and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= 5:
            break
    return out


def _merge_autofarm(user: dict, base: dict, warnings: list) -> dict:
    out = copy.deepcopy(base)
    out["enabled"] = _take(user, "enabled", base["enabled"], warnings, "scripts.items.AutoFarm.enabled")
    out["show_w4_for_w1_w3"] = _take(
        user, "show_w4_for_w1_w3", base["show_w4_for_w1_w3"], warnings,
        "scripts.items.AutoFarm.show_w4_for_w1_w3")
    out["switch_contract_before_farm"] = _take(
        user, "switch_contract_before_farm", base["switch_contract_before_farm"],
        warnings, "scripts.items.AutoFarm.switch_contract_before_farm")
    for pkey in ("vein_morph_chance", "vein_golden_chance"):
        val = user.get(pkey)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            out[pkey] = max(0.0, min(1.0, float(val)))
        elif val is not None:
            warnings.append("scripts.items.AutoFarm.%s 类型不符，已回退默认值" % pkey)
    raw_q = user.get("queue")
    if isinstance(raw_q, list):
        cleaned_q = []
        for entry in raw_q[:AUTOFARM_QUEUE_MAX]:
            if not isinstance(entry, dict):
                continue
            kind = str(entry.get("kind") or "ore").lower()
            if kind not in ("ore", "vein"):
                continue
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            target = str(entry.get("target") or "").strip()
            try:
                max_min = max(0, min(10080, int(entry.get("max_minutes", 0) or 0)))
            except (TypeError, ValueError):
                max_min = 0
            cleaned_q.append({
                "kind": kind, "name": name, "target": target, "max_minutes": max_min,
            })
        out["queue"] = cleaned_q
    elif raw_q is not None:
        warnings.append("scripts.items.AutoFarm.queue 类型不符，已回退默认值")
    raw_presets = user.get("drone_presets")
    if isinstance(raw_presets, dict):
        for pk in AUTOFARM_PRESET_KEYS:
            out["drone_presets"][pk] = _clean_drone_list(raw_presets.get(pk))
    elif raw_presets is not None:
        warnings.append("scripts.items.AutoFarm.drone_presets 类型不符，已回退默认值")
    raw_fin = user.get("finish_default")
    if isinstance(raw_fin, dict):
        fd = out["finish_default"]
        fd["enabled"] = _take(raw_fin, "enabled", fd["enabled"], warnings,
                              "scripts.items.AutoFarm.finish_default.enabled")
        fl = raw_fin.get("floor")
        if isinstance(fl, int) and not isinstance(fl, bool):
            fd["floor"] = max(1, min(132, fl))
        fd["drones"] = _clean_drone_list(raw_fin.get("drones"))
        ab = raw_fin.get("auto_bomb")
        if isinstance(ab, str) and ab in BOMB_NAMES:
            fd["auto_bomb"] = ab
    elif raw_fin is not None:
        warnings.append("scripts.items.AutoFarm.finish_default 类型不符，已回退默认值")
    return out


def _merge_construct(user: dict, base: dict, warnings: list) -> dict:
    out = copy.deepcopy(base)
    out["enabled"] = _take(user, "enabled", base["enabled"], warnings, "scripts.items.Construct.enabled")
    stage = user.get("target_stage")
    if isinstance(stage, str) and stage in STATUE_STAGES:
        out["target_stage"] = stage
    elif stage is not None:
        warnings.append("scripts.items.Construct.target_stage 取值未知，已回退默认值")
    cnt = user.get("target_count")
    if isinstance(cnt, int) and not isinstance(cnt, bool):
        out["target_count"] = max(1, min(9, cnt))
    elif cnt is not None:
        warnings.append("scripts.items.Construct.target_count 类型不符，已回退默认值")
    mh = user.get("max_hours")
    if isinstance(mh, (int, float)) and not isinstance(mh, bool):
        out["max_hours"] = max(0.0, min(9999.0, float(mh)))
    elif mh is not None:
        warnings.append("scripts.items.Construct.max_hours 类型不符，已回退默认值")
    wrh = user.get("wiki_refresh_hours")
    if isinstance(wrh, int) and not isinstance(wrh, bool):
        out["wiki_refresh_hours"] = max(
            CONSTRUCT_WIKI_REFRESH_MIN_HOURS,
            min(CONSTRUCT_WIKI_REFRESH_MAX_HOURS, wrh),
        )
    elif wrh is not None:
        warnings.append("scripts.items.Construct.wiki_refresh_hours 类型不符，已回退默认值")
    bms = user.get("batch_mode_statues")
    if isinstance(bms, int) and not isinstance(bms, bool):
        out["batch_mode_statues"] = max(1, min(9, bms))
    elif bms is not None:
        warnings.append("scripts.items.Construct.batch_mode_statues 类型不符，已回退默认值")
    out["switch_contract_on_mode_change"] = _take(
        user, "switch_contract_on_mode_change", base["switch_contract_on_mode_change"],
        warnings, "scripts.items.Construct.switch_contract_on_mode_change")
    return out


def _clean_upgrade_queue(raw_q) -> list[dict]:
    if not isinstance(raw_q, list):
        return []
    cleaned = []
    for entry in raw_q[:STARGAZING_QUEUE_MAX]:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        try:
            lvl = max(1, min(200, int(entry.get("target_level", 1) or 1)))
        except (TypeError, ValueError):
            lvl = 1
        cleaned.append({"name": name, "target_level": lvl})
    return cleaned


def _clean_str_list(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for s in raw:
        if isinstance(s, str) and s.strip() and s not in seen:
            seen.add(s)
            out.append(s.strip())
    return out


def _merge_stargazing(user: dict, base: dict, warnings: list) -> dict:
    out = copy.deepcopy(base)
    p = "scripts.items.Stargazing"
    for bkey in ("enabled", "hold_center", "skip_game_speed_debuff",
                 "skip_bomb_slow_debuff", "switch_contract_before_star"):
        out[bkey] = _take(user, bkey, base[bkey], warnings, "%s.%s" % (p, bkey))
    raw_sq = user.get("star_queue")
    if isinstance(raw_sq, list):
        cleaned_sq = []
        for entry in raw_sq[:STARGAZING_QUEUE_MAX]:
            if not isinstance(entry, dict):
                continue
            nm = str(entry.get("name") or "").strip()
            if not nm:
                continue
            mode = str(entry.get("mode") or "amount").lower()
            if mode not in ("amount", "level"):
                mode = "amount"
            t_amt = str(entry.get("target_amount") or "").strip()
            try:
                t_lvl = max(1, min(200, int(entry.get("target_level", 1) or 1)))
            except (TypeError, ValueError):
                t_lvl = 1
            cleaned_sq.append({
                "name": nm,
                "mode": mode,
                "target_amount": t_amt,
                "target_level": t_lvl,
            })
        out["star_queue"] = cleaned_sq
    elif raw_sq is not None:
        warnings.append("%s.star_queue 类型不符，已回退默认值" % p)

    out["drones"] = _clean_drone_list(user.get("drones"))
    ab = user.get("auto_bomb")
    if isinstance(ab, str) and (ab == "" or ab in BOMB_NAMES):
        out["auto_bomb"] = ab
    elif ab is not None:
        warnings.append("%s.auto_bomb 取值未知，已回退默认值" % p)

    for ukey, has_farm_vein in (("regular_upgrades", True), ("super_star_upgrades", False)):
        raw_u = user.get(ukey)
        if isinstance(raw_u, dict):
            dst = out[ukey]
            dst["enabled"] = _take(raw_u, "enabled", dst["enabled"], warnings,
                                   "%s.%s.enabled" % (p, ukey))
            mode = raw_u.get("mode")
            if isinstance(mode, str) and mode in STARGAZING_UPGRADE_MODES:
                dst["mode"] = mode
            elif mode is not None:
                warnings.append("%s.%s.mode 取值未知，已回退默认值" % (p, ukey))
            dst["queue"] = _clean_upgrade_queue(raw_u.get("queue"))
            dst["cheapest_list"] = _clean_str_list(raw_u.get("cheapest_list"))
            if has_farm_vein:
                dst["farm_missing_vein"] = _take(
                    raw_u, "farm_missing_vein", dst["farm_missing_vein"], warnings,
                    "%s.%s.farm_missing_vein" % (p, ukey))
        elif raw_u is not None:
            warnings.append("%s.%s 不是对象，已回退默认值" % (p, ukey))

    raw_bh = user.get("black_hole")
    if isinstance(raw_bh, dict):
        bh = out["black_hole"]
        bh["enabled"] = _take(raw_bh, "enabled", bh["enabled"], warnings,
                              "%s.black_hole.enabled" % p)
        tl = raw_bh.get("target_level")
        if isinstance(tl, int) and not isinstance(tl, bool):
            bh["target_level"] = max(1, min(30, tl))
        elif tl is not None:
            warnings.append("%s.black_hole.target_level 类型不符，已回退默认值" % p)
    elif raw_bh is not None:
        warnings.append("%s.black_hole 不是对象，已回退默认值" % p)

    wrh = user.get("wiki_refresh_hours")
    if isinstance(wrh, int) and not isinstance(wrh, bool):
        out["wiki_refresh_hours"] = max(
            STARGAZING_WIKI_REFRESH_MIN_HOURS,
            min(STARGAZING_WIKI_REFRESH_MAX_HOURS, wrh),
        )
    elif wrh is not None:
        warnings.append("%s.wiki_refresh_hours 类型不符，已回退默认值" % p)
    return out


def _merge_items(raw_items, defaults: dict, warnings: list) -> dict:
    """以默认 items 为底，逐脚本合并用户值；类型不符回退默认并记日志。"""
    raw_items = raw_items if isinstance(raw_items, dict) else {}
    out = {}
    for name in ITEM_NAMES:
        base = copy.deepcopy(defaults[name])
        user = raw_items.get(name)
        if not isinstance(user, dict):
            if user is not None:
                warnings.append("scripts.items.%s 不是对象，已回退默认值" % name)
            out[name] = base
            continue
        if name == AUTOFARM_ITEM:
            out[name] = _merge_autofarm(user, base, warnings)
            continue
        if name == CONSTRUCT_ITEM:
            out[name] = _merge_construct(user, base, warnings)
            continue
        if name == STARGAZING_ITEM:
            out[name] = _merge_stargazing(user, base, warnings)
            continue
        out[name] = base
        for key, default in base.items():
            path = "scripts.items.%s.%s" % (name, key)
            if key == "queue":
                value = user.get("queue")
                if (isinstance(value, list)
                        and all(isinstance(v, str) for v in value)
                        and all(v in BOMB_NAMES for v in value)):
                    out[name][key] = list(value)
                else:
                    if value is not None:
                        warnings.append("%s 含未知炸弹名或类型不符，已回退默认值" % path)
                continue
            if key == "pick_mode":
                value = user.get("pick_mode")
                if isinstance(value, str) and value in EVENT_MODES:
                    out[name][key] = value
                elif value is not None:
                    warnings.append("%s 取值未知，已回退默认值" % path)
                continue
            if key == "gift_quiet_minutes":
                value = user.get("gift_quiet_minutes")
                if isinstance(value, int) and not isinstance(value, bool):
                    out[name][key] = max(1, min(GIFT_QUIET_MAX_MINUTES, value))
                elif value is not None:
                    warnings.append("%s 类型不符，已回退默认值" % path)
                continue
            if key == "min_fill":
                value = user.get("min_fill")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[name][key] = max(0.0, min(1.0, float(value)))
                elif value is not None:
                    warnings.append("%s 类型不符，已回退默认值" % path)
                continue
            if key == "drift_threshold":
                value = user.get("drift_threshold")
                if isinstance(value, int) and not isinstance(value, bool):
                    out[name][key] = max(0, value)
                elif value is not None:
                    warnings.append("%s 类型不符，已回退默认值" % path)
                continue
            if key == "hold_seconds":
                value = user.get("hold_seconds")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[name][key] = max(1.0, float(value))
                elif value is not None:
                    warnings.append("%s 类型不符，已回退默认值" % path)
                continue
            if key == "cooldown_seconds":
                value = user.get("cooldown_seconds")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    out[name][key] = max(0.0, float(value))
                elif value is not None:
                    warnings.append("%s 类型不符，已回退默认值" % path)
                continue
            if key == "interval_hours":
                value = user.get("interval_hours")
                if isinstance(value, int) and not isinstance(value, bool):
                    out[name][key] = max(CODES_INTERVAL_MIN_HOURS,
                                         min(CODES_INTERVAL_MAX_HOURS, value))
                elif value is not None:
                    warnings.append("%s 类型不符，已回退默认值" % path)
                continue
            out[name][key] = _take(user, key, default, warnings, path)
    return out


def config_from_dict(data, warnings: list | None = None) -> Config:
    """把 dict 校验成 Config：缺键补默认，类型不符回退默认并记日志。"""
    warnings = warnings if warnings is not None else []
    defaults = default_config()
    if not isinstance(data, dict):
        warnings.append("配置根节点不是对象，已临时使用默认配置")
        data = {}
    engine_raw = _section(data, "engine", warnings)
    d_engine = defaults["engine"]
    engine = EngineConfig(
        adb_path=_take(engine_raw, "adb_path", d_engine["adb_path"], warnings, "engine.adb_path"),
        adb_serial=_take(engine_raw, "adb_serial", d_engine["adb_serial"], warnings, "engine.adb_serial"),
        device_base=_take(engine_raw, "device_base", d_engine["device_base"], warnings, "engine.device_base"),
        interval_ms=_take(engine_raw, "interval_ms", d_engine["interval_ms"], warnings, "engine.interval_ms"),
        press_ms=_take(engine_raw, "press_ms", d_engine["press_ms"], warnings, "engine.press_ms"),
        run_once_timeout=_take(engine_raw, "run_once_timeout", d_engine["run_once_timeout"], warnings, "engine.run_once_timeout"),
        item_timeout=_take(engine_raw, "item_timeout", d_engine["item_timeout"], warnings, "engine.item_timeout"),
        card_shot=_take(engine_raw, "card_shot", d_engine["card_shot"], warnings, "engine.card_shot"),
        card_shot_keep_days=_take(engine_raw, "card_shot_keep_days", d_engine["card_shot_keep_days"], warnings, "engine.card_shot_keep_days"),
        scales=_take(engine_raw, "scales", d_engine["scales"], warnings, "engine.scales"),
    )
    window_raw = _section(data, "window", warnings)
    d_window = defaults["window"]
    window = WindowConfig(
        pos=_take(window_raw, "pos", d_window["pos"], warnings, "window.pos"),
        size=_take(window_raw, "size", d_window["size"], warnings, "window.size"),
    )
    loop_raw = _section(data, "loop", warnings)
    d_loop = defaults["loop"]
    loop = LoopConfig(
        gap_minutes=max(0, _take(loop_raw, "gap_minutes", d_loop["gap_minutes"], warnings, "loop.gap_minutes")),
        gap_seconds=max(0, _take(loop_raw, "gap_seconds", d_loop["gap_seconds"], warnings, "loop.gap_seconds")),
    )
    scripts_raw = _section(data, "scripts", warnings)
    d_scripts = defaults["scripts"]
    raw_items = scripts_raw.get("items") if isinstance(scripts_raw.get("items"), dict) else {}
    items = _merge_items(raw_items, d_scripts["items"], warnings)
    main_order, gap_order = normalize_script_partition(
        scripts_raw.get("main_order") if isinstance(scripts_raw.get("main_order"), list) else d_scripts["main_order"],
        scripts_raw.get("gap_order") if isinstance(scripts_raw.get("gap_order"), list) else d_scripts["gap_order"],
    )
    scripts = ScriptsConfig(main_order=main_order, gap_order=gap_order, items=items)
    gj_raw = _section(data, "game_json", warnings)
    d_gj = defaults["game_json"]
    gj_interval = _take(gj_raw, "interval_minutes", d_gj["interval_minutes"], warnings,
                        "game_json.interval_minutes")
    game_json = GameJsonConfig(
        enabled=_take(gj_raw, "enabled", d_gj["enabled"], warnings, "game_json.enabled"),
        interval_minutes=max(GAME_JSON_INTERVAL_MIN, min(GAME_JSON_INTERVAL_MAX, int(gj_interval))),
    )
    return Config(
        version=CONFIG_VERSION,
        engine=engine,
        auto_start=_take(data, "auto_start", False, warnings, "auto_start"),
        game_json=game_json,
        window=window,
        loop=loop,
        scripts=scripts,
    )


# ---------------------------------------------------------------- 加载与保存

@dataclass
class LoadResult:
    """load_config 的结果：配置 + 告警 + 是否需要立即写盘（首次生成/版本不符）。"""
    config: Config
    warnings: list
    corrupt: bool = False          # 文件存在但 JSON 损坏/根节点非对象：不立即覆盖
    needs_write: bool = False      # 文件不存在或 version != 2：用默认值并写盘


def load_config(path: str = CONFIG_PATH) -> LoadResult:
    """读取 config.json。

    - 文件不存在：默认配置，needs_write=True；
    - version 不是 2（如旧版 v1.31 配置）：默认配置，needs_write=True（保存前自动备份原件）；
    - JSON 损坏或根节点不是对象：告警并临时用默认配置，不立即覆盖原文件。
    """
    if not os.path.isfile(path):
        return LoadResult(config_from_dict(default_config()), [], needs_write=True)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError) as exc:
        return LoadResult(
            config_from_dict(default_config()),
            ["config.json 读取失败（%s），临时使用默认配置，原文件未改动" % exc],
            corrupt=True,
        )
    if not isinstance(raw, dict):
        return LoadResult(
            config_from_dict(default_config()),
            ["config.json 根节点不是对象，临时使用默认配置，原文件未改动"],
            corrupt=True,
        )
    if raw.get("version") != CONFIG_VERSION:
        return LoadResult(
            config_from_dict(default_config()),
            ["config.json 版本不是 %d（实际 %r），按新配置重新生成" % (CONFIG_VERSION, raw.get("version"))],
            needs_write=True,
        )
    warnings: list[str] = []
    cfg = config_from_dict(raw, warnings)
    return LoadResult(cfg, warnings)


def backup_config(path: str = CONFIG_PATH, backup_dir: str = CONFIG_BACKUP_DIR) -> str | None:
    """把现有 config.json 完整备份到 logs\\config-backup\\，返回备份路径；失败返回 None。"""
    if not os.path.isfile(path):
        return ""
    try:
        os.makedirs(backup_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = os.path.join(backup_dir, "config-%s.json" % stamp)
        n = 1
        while os.path.exists(target):
            target = os.path.join(backup_dir, "config-%s-%d.json" % (stamp, n))
            n += 1
        shutil.copy2(path, target)
        return target
    except OSError:
        return None


# 本进程是否已备份过原件（首次保存前备份一次）
_backed_up_this_session = False


def save_config(cfg: Config, path: str = CONFIG_PATH, *,
                log=None) -> bool:
    """保存配置：首次保存前备份原件（备份失败取消保存），临时文件原子替换写盘。

    返回是否成功；log 是可选的回调 (text) -> None，用于记录失败原因。
    """
    global _backed_up_this_session
    if not _backed_up_this_session:
        backup = backup_config(path)
        if backup is None:
            msg = "配置保存已取消：备份原 config.json 到 logs\\config-backup\\ 失败"
            if log is not None:
                log(msg)
            return False
        _backed_up_this_session = True
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cfg.to_dict(), fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except OSError as exc:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        if log is not None:
            log("配置保存失败：%s" % exc)
        return False