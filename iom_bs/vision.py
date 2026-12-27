# -*- coding: utf-8 -*-
"""视觉基础：路径规则、模板加载、数字字模、活动模板与多尺度匹配。

坐标、区域、等待秒数、内部阈值固定写在本文件（build_geometry）；
config.json 只提供常用可调项（启用开关、min_fill、drift_threshold、
炸弹队列、Obelisk 长按/冷却、Event 模式与 gift 沉寂时间等）。
"""

from __future__ import annotations

import copy
import math
import os

import cv2
import numpy as np

from .config import (
    ARCANIST_ITEM, AUTOFARM_ITEM, CODES_ITEM, CONSTRUCT_ITEM, ITEM_NAMES,
    STARGAZING_ITEM, TEMPLATE_DIR,
)

# 数字/计数/活动 UI 常量
NO_TEMPLATE_ITEMS = {CONSTRUCT_ITEM, STARGAZING_ITEM, AUTOFARM_ITEM, "Card", "Store",
                     "Lootbug", "Founder&Lootfrog", "Bomb", "Obelisk", "Event",
                     "Arcanist", CODES_ITEM}
SUPPORTED_EXT = (".png", ".jpg", ".jpeg", ".bmp")

# ---------------------------------------------------------------- 固定几何（v1 config.items 同形）

BOMB_CELLS = [[163, 1330], [273, 1330], [383, 1330], [493, 1330], [603, 1330],
              [713, 1330], [163, 1450], [273, 1450], [383, 1450], [493, 1450],
              [603, 1450], [713, 1450], [823, 1450]]


def _fixed_geometry():
    """所有写死在代码里的运行期几何（基准 1080×1920）。"""
    return {
        "Card": {"action": "clear_card_popups", "cooldown": 0.0},
        "Store": {
            "action": "sequence", "trigger": "Store",
            "trigger_pos": [907, 1811], "threshold": 0.85, "cooldown": 0.0,
            "ready_if_fill": {
                "bands": [[863, 1778, 14, 70], [963, 1778, 14, 70]],
                "row_min": 0.35, "min_fill": 0.5,
            },
            "sequence": [
                {"desc": "点开右下角 Store（固定坐标）", "wait": 0.6, "pos": [907, 1811]},
                {"desc": "点 Freebie Pack 的 Claim", "template": "FreebieClaim",
                 "threshold": 0.88, "timeout": 1.5, "wait": 0.9,
                 "scroll": {"from": [1022, 1400], "to": [1022, 780], "tries": 6,
                            "wait": 1.0, "duration": 0.35, "rewind": 4, "axis_x": 1022}},
                {"desc": "按返回按钮回主界面", "wait": 1.1, "pos": [659, 1812]},
            ],
        },
        "Lootbug": {
            "action": "sequence", "trigger": "Lootbug",
            "trigger_pos": [575, 983], "drift_threshold": 150,
            "threshold": 0.85, "cooldown": 0.0,
            "sequence": [
                {"desc": "点中间那只 Lootbug", "pos": [575, 983],
                 "skip_if": "BuyChecked", "skip_if_timeout": 0.25},
                {"desc": "点 Buy Checked", "pos": [491, 738], "wait": 0.3},
            ],
        },
        "Founder&Lootfrog": {
            "action": "grid_click", "rect": [158, 372, 816, 515],
            "cols": 8, "rows": 5, "order": "row", "tap_gap": 0.05,
            "press_ms": 100, "batch": 40, "stop_after": False, "cooldown": 0.0,
        },
        "Bomb": {
            "action": "bomb_grid", "panel_toggle": [945, 1605],
            "panel_template": "FireAll", "panel_threshold": 0.8,
            "fire_all": [762, 1690], "cells": [list(c) for c in BOMB_CELLS],
            "select_wait": 0.25, "fire_wait": 0.35, "close_after": True,
            "queue": [], "cooldown": 0.0,
        },
        "Obelisk": {
            "action": "sequence", "trigger_pos": [1012, 527], "threshold": 0.85,
            "cooldown": 0.0, "press_seconds": 66.0, "fixed_cooldown_seconds": 35.0,
            "sequence": [
                {"desc": "点 Obelisk 按钮（固定坐标）", "pos": [1012, 527], "wait": 1.0},
                {"desc": "同帧识别 Claim Victory / Attack；先领奖，否则亮红就长按，冷却则返回",
                 "kind": "claim_or_attack", "template": "ClaimVictory",
                 "region": [300, 1300, 780, 1620], "threshold": 0.85, "wait": 0.3,
                 "scan_timeout": 1.5, "attack_region": [380, 1210, 320, 140],
                 "min_area": 6000, "pos": [540, 1277], "else_pos": [659, 1804]},
                {"desc": "在战斗中直接点 Exit（固定坐标）", "pos": [1012, 527], "wait": 0.3},
                {"desc": "点 Return To Mines（固定坐标）", "pos": [540, 1277], "wait": 0.5},
            ],
        },
        "Drone": {
            "action": "sequence", "trigger": "Drone", "threshold": 0.85,
            "cooldown": 5.0, "region": [860, 170, 220, 100], "miss_ends": True,
            "parts": {"upgrade": True, "oil": True, "fuel": True},
            "sequence": [
                {"desc": "点底部菜单按钮（固定坐标）", "pos": [539, 1816], "wait": 0.8},
                {"desc": "点 Drones 按钮（固定坐标）", "pos": [399, 299], "wait": 0.8},
                {"desc": "点 Fuel 按钮（固定坐标）", "pos": [798, 1675], "wait": 0.8},
                {"desc": "点 Coal Upgrades 标签（固定坐标）", "pos": [796, 154],
                 "wait": 0.8, "part": "upgrade"},
                {"desc": "检测是否有亮红按钮", "kind": "detect",
                 "region": [780, 330, 190, 1170], "wait": 0.4, "part": "upgrade"},
                {"desc": "点击可购买按钮", "kind": "click_detect", "wait": 0.2,
                 "part": "upgrade", "taps": 2},
                {"desc": "点 Generator 标签（固定坐标）", "pos": [276, 155],
                 "wait": 1.0, "part": "oil"},
                {"desc": "确保 Max 已选中", "kind": "ensure_green",
                 "region": [704, 628, 72, 58], "pos": [740, 657],
                 "green_ratio": 0.35, "wait": 0.3, "part": "oil"},
                {"desc": "点购买按钮（固定坐标）", "pos": [240, 797], "wait": 0.8,
                 "part": "oil", "taps": 2},
                {"desc": "点 Fuel Drones 标签（固定坐标）", "pos": [536, 154],
                 "wait": 0.8, "part": "fuel"},
                {"desc": "不足2天补100燃料", "kind": "drone_fuel", "max_hours": 48,
                 "slots": [
                     {"label": [130, 415, 170, 58], "pos": [876, 502]},
                     {"label": [130, 695, 170, 58], "pos": [876, 782]},
                     {"label": [130, 975, 170, 58], "pos": [876, 1062]},
                     {"label": [130, 1255, 170, 58], "pos": [876, 1342]},
                     {"label": [130, 1535, 170, 58], "pos": [876, 1622]},
                 ],
                 "wait": 0.4, "max_clicks": 30, "click_wait": 0.5, "part": "fuel"},
                {"desc": "点返回按钮回主界面（固定坐标）", "pos": [659, 1819], "wait": 1.0},
            ],
        },
        "Event": {
            "action": "event_farm", "mode": "resource_gift",
            "gift_rest_minutes": 90, "threshold": 0.75, "cooldown": 0.0,
            "entry": [1000, 1210], "fight": [140, 1668],
            "bands": [[232, 450, 372, 1512], [710, 450, 848, 1512]],
            "scales": [0.92, 1.0, 1.08], "tap_gap": 0.45,
            "entry_wait": 0.8, "fight_wait": 0.8, "nms_distance": 45,
            "stop_after": False,
        },
        ARCANIST_ITEM: {"action": "essence_balance", "cooldown": 0.0},
        CODES_ITEM: {"action": "codes_redeem", "cooldown": 0.0},
        AUTOFARM_ITEM: {"action": "auto_farm", "cooldown": 0.0},
        CONSTRUCT_ITEM: {"action": "construct_statue", "cooldown": 0.0},
        STARGAZING_ITEM: {"action": "stargazing", "cooldown": 0.0},
    }


# 配置 pick_mode -> 引擎内部沿用的 v1 模式名
_PICK_MODE_TO_ENGINE = {
    "resource_gift": "resource_gift",
    "gift": "gift_only",
    "snowflake_resource_gift": "snowflake_resource_gift",
}


def build_geometry(cfg):
    """固定坐标/阈值（代码常量）+ config 可调项，合成运行期几何（v1 items 同形）。

    每次调用返回全新字典，调用方拿到后可随意改（scaled_geometry 会再深复制）。
    """
    items = _fixed_geometry()
    scripts = cfg.scripts.items
    for name in ITEM_NAMES:
        user = scripts.get(name) or {}
        items[name]["enabled"] = bool(user.get("enabled", False))
    store = scripts.get("Store") or {}
    items["Store"]["ready_if_fill"]["min_fill"] = float(store.get("min_fill", 0.5))
    lootbug = scripts.get("Lootbug") or {}
    items["Lootbug"]["drift_threshold"] = int(lootbug.get("drift_threshold", 150))
    drone = scripts.get("Drone") or {}
    items["Drone"]["parts"] = {
        "upgrade": bool(drone.get("upgrade", True)),
        "oil": bool(drone.get("buy_oil", True)),
        "fuel": bool(drone.get("refuel", True)),
    }
    bomb = scripts.get("Bomb") or {}
    items["Bomb"]["queue"] = list(bomb.get("queue") or [])
    items["Bomb"]["close_after"] = bool(bomb.get("close_panel", True))
    obelisk = scripts.get("Obelisk") or {}
    items["Obelisk"]["press_seconds"] = float(obelisk.get("hold_seconds", 66))
    items["Obelisk"]["fixed_cooldown_seconds"] = float(obelisk.get("cooldown_seconds", 35))
    event = scripts.get("Event") or {}
    pick = str(event.get("pick_mode") or "resource_gift")
    items["Event"]["mode"] = _PICK_MODE_TO_ENGINE.get(pick, "resource_gift")
    items["Event"]["gift_rest_minutes"] = int(event.get("gift_quiet_minutes", 90))
    codes = scripts.get(CODES_ITEM) or {}
    items[CODES_ITEM]["interval_hours"] = int(
        codes.get("interval_hours", 6) or 6)
    af = scripts.get(AUTOFARM_ITEM) or {}
    items[AUTOFARM_ITEM]["queue"] = copy.deepcopy(af.get("queue") or [])
    items[AUTOFARM_ITEM]["show_w4_for_w1_w3"] = bool(af.get("show_w4_for_w1_w3", False))
    items[AUTOFARM_ITEM]["vein_morph_chance"] = float(af.get("vein_morph_chance", 0.0) or 0.0)
    items[AUTOFARM_ITEM]["vein_golden_chance"] = float(af.get("vein_golden_chance", 0.0) or 0.0)
    items[AUTOFARM_ITEM]["switch_contract_before_farm"] = bool(af.get("switch_contract_before_farm", False))
    items[AUTOFARM_ITEM]["drone_presets"] = copy.deepcopy(af.get("drone_presets") or {})
    items[AUTOFARM_ITEM]["finish_default"] = copy.deepcopy(af.get("finish_default") or {})
    con = scripts.get(CONSTRUCT_ITEM) or {}
    items[CONSTRUCT_ITEM]["target_stage"] = str(con.get("target_stage") or "normal")
    items[CONSTRUCT_ITEM]["target_count"] = max(1, min(9, int(con.get("target_count", 9) or 9)))
    items[CONSTRUCT_ITEM]["max_hours"] = max(0.0, float(con.get("max_hours", 0.0) or 0.0))
    items[CONSTRUCT_ITEM]["wiki_refresh_hours"] = int(con.get("wiki_refresh_hours", 24) or 24)
    items[CONSTRUCT_ITEM]["batch_mode_statues"] = max(1, min(9, int(con.get("batch_mode_statues", 1) or 1)))
    items[CONSTRUCT_ITEM]["switch_contract_on_mode_change"] = bool(con.get("switch_contract_on_mode_change", False))
    sg = scripts.get(STARGAZING_ITEM) or {}
    items[STARGAZING_ITEM]["hold_center"] = bool(sg.get("hold_center", False))
    items[STARGAZING_ITEM]["skip_game_speed_debuff"] = bool(sg.get("skip_game_speed_debuff", True))
    items[STARGAZING_ITEM]["skip_bomb_slow_debuff"] = bool(sg.get("skip_bomb_slow_debuff", True))
    items[STARGAZING_ITEM]["star_queue"] = copy.deepcopy(sg.get("star_queue") or [])
    items[STARGAZING_ITEM]["drones"] = list(sg.get("drones") or [])
    items[STARGAZING_ITEM]["auto_bomb"] = str(sg.get("auto_bomb") or "")
    items[STARGAZING_ITEM]["switch_contract_before_star"] = bool(sg.get("switch_contract_before_star", False))
    items[STARGAZING_ITEM]["regular_upgrades"] = copy.deepcopy(sg.get("regular_upgrades") or {})
    items[STARGAZING_ITEM]["super_star_upgrades"] = copy.deepcopy(sg.get("super_star_upgrades") or {})
    items[STARGAZING_ITEM]["black_hole"] = copy.deepcopy(sg.get("black_hole") or {})
    items[STARGAZING_ITEM]["wiki_refresh_hours"] = int(sg.get("wiki_refresh_hours", 24) or 24)
    return {"items": items}


# ---------------------------------------------------------------- 模板加载

def _load_images_from_dir(folder, filter_fn=None):
    """读取目录里的图片，返回 {文件名去扩展名: BGR 图}。"""
    images = {}
    if not os.path.isdir(folder):
        return images
    for filename in os.listdir(folder):
        stem, ext = os.path.splitext(filename)
        if ext.lower() not in SUPPORTED_EXT:
            continue
        if filter_fn is not None and not filter_fn(stem):
            continue
        image = imread_unicode(os.path.join(folder, filename))
        if image is not None:
            images[stem] = image
    return images


def load_templates():
    """把 templates 里的图片读进内存，键名是文件名（不含扩展名）。"""
    templates = _load_images_from_dir(TEMPLATE_DIR)
    missing = [name for name in ITEM_NAMES
               if name not in NO_TEMPLATE_ITEMS and name not in templates]
    return templates, missing


def imread_unicode(path):
    """cv2.imread 遇到中文路径会静默返回 None，统一用 fromfile + imdecode 读。"""
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


class PreparedTemplate:
    """一次运行内复用同一模板的缩放结果；原始图始终保留在 source。"""

    __slots__ = ("source", "_scaled")

    def __init__(self, image):
        if image is None:
            raise ValueError("template image is None")
        self.source = image
        self._scaled = {}

    @property
    def shape(self):
        return self.source.shape

    def at_scale(self, scale, near_one=1e-6):
        scale = float(scale)
        if not math.isfinite(scale) or scale <= 0:
            return self.source
        if abs(scale - 1.0) < near_one:
            return self.source
        image = self._scaled.get(scale)
        if image is None:
            image = cv2.resize(self.source, None, fx=scale, fy=scale,
                               interpolation=cv2.INTER_AREA)
            self._scaled[scale] = image
        return image

    def prepare(self, scales):
        for scale in scales:
            self.at_scale(scale)
        return self


def prepare_templates(templates):
    """为每轮运行创建独立缓存，不以 id(image) 做跨轮全局缓存。"""
    return {name: PreparedTemplate(image) for name, image in templates.items()}


def template_at_scale(template, scale, near_one=1e-6):
    """同时兼容 PreparedTemplate 和旧调用方传入的原始 ndarray。"""
    if isinstance(template, PreparedTemplate):
        return template.at_scale(scale, near_one=near_one)
    scale = float(scale)
    if not math.isfinite(scale) or scale <= 0:
        return template
    if abs(scale - 1.0) < near_one:
        return template
    return cv2.resize(template, None, fx=scale, fy=scale,
                      interpolation=cv2.INTER_AREA)


# 读游戏内时间文字（3d18h / 23h50m）用的单字字模，放在 templates\digits 里
DIGIT_DIR = os.path.join(TEMPLATE_DIR, "digits")
LOOTBUG_DIGIT_DIR = os.path.join(TEMPLATE_DIR, "LootbugCounterDigits")
ESSENCE_ICON_DIR = os.path.join(TEMPLATE_DIR, "essence")
BLACK_HOLE_ICON_DIR = os.path.join(TEMPLATE_DIR, "blackhole")


def load_digit_templates():
    """读 templates\\digits 下的单字图（1-5、8、d、h…），返回 {字符: 灰度图}。"""
    glyphs = {}
    for stem, image in _load_images_from_dir(DIGIT_DIR).items():
        if image.ndim == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        glyphs[stem] = image
    return glyphs


def load_lootbug_counter_digits():
    """读 templates\\LootbugCounterDigits 下的 0~9 字模（左栏同字体，二值图）。"""
    glyphs = {}
    for stem, image in _load_images_from_dir(
            LOOTBUG_DIGIT_DIR,
            lambda s: len(s) == 1 and s in "0123456789").items():
        if image.ndim == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        glyphs[stem] = ((image > 170) * 255).astype(np.uint8)
    return glyphs


def load_essence_icons():
    """读 templates\\essence 下的 Essence 种类图标，键名与种类名一致（Soft/Dense…）。"""
    return _load_images_from_dir(ESSENCE_ICON_DIR)


_BLACK_HOLE_ICONS_CACHE = None


def load_black_hole_icons() -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """读 templates\\blackhole 下的 21 矿脉与 23 星星 RGBA 图标（按需缓存）。

    返回 ({vein_name: rgba}, {star_name: rgba})。
    """
    global _BLACK_HOLE_ICONS_CACHE
    if _BLACK_HOLE_ICONS_CACHE is not None:
        return _BLACK_HOLE_ICONS_CACHE
    veins: dict[str, np.ndarray] = {}
    stars: dict[str, np.ndarray] = {}
    if os.path.isdir(BLACK_HOLE_ICON_DIR):
        for fn in sorted(os.listdir(BLACK_HOLE_ICON_DIR)):
            if not fn.lower().endswith(".png"):
                continue
            path = os.path.join(BLACK_HOLE_ICON_DIR, fn)
            try:
                raw = np.fromfile(path, dtype=np.uint8)
                img = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
            except Exception:
                img = None
            if img is None:
                continue
            stem = os.path.splitext(fn)[0]
            if stem.startswith("veins-"):
                # veins-deepsea-vein -> Deep Sea Vein；veins-valley-vein -> Valley Vein
                slug = stem[len("veins-"):]
                if slug == "deepsea-vein":
                    name = "Deep Sea Vein"
                else:
                    name = " ".join(w.capitalize() for w in slug.split("-"))
                veins[name] = img
            elif stem.startswith("stars-"):
                slug = stem[len("stars-"):]
                name = slug.capitalize()
                stars[name] = img
    _BLACK_HOLE_ICONS_CACHE = (veins, stars)
    return veins, stars


EVENT_GOLD_RATIO = 0.20

# 返回按钮：红底白叉，固定出现在「菜单按钮」右侧，主界面没有它，点它即回主界面。
EVENT_EXIT_POS = (659, 1812)

# 主界面右侧 Event 入口（紫色图标 + 下方 Event 文字，中心在图标上）
EVENT_ENTRY_POS = (1000, 1210)

# 主界面底部只排一排按钮（熔炉/镐/锤/菜单/商店），菜单按钮右边那块是空白、没有返回按钮；
# 活动页和宠物面板这类页面第二排都会多出「返回按钮」。所以判主界面要同时满足：
# 菜单按钮在 + 返回按钮那块是空的。商店按钮不参与判定——部分页面会把它挡住或换掉，
# 加进来只会让主界面被判成「其它页面」。
MENU_BTN_BOX = (506, 1776, 574, 1844)
BACK_BTN_BOX = (618, 1776, 702, 1850)
MENU_BTN_RED = 0.30
BACK_BTN_MAX = 0.10

# Obelisk 战斗页：底部那排返回按钮根本不存在，战斗锁住界面，只能点右上角 Exit 退出，
# 退出来通常是结算页，再点 Return To Mines 回矿场。Exit 红块实测战斗中 0.571、准备页 0、
# 结算页 0，所以拿红占比判「是不是在打」足够。
OB_EXIT_BOX = (976, 490, 1048, 564)   # 注意是 x1,y1,x2,y2（_red_ratio 的格式，不是 x,y,w,h）
OB_EXIT_RED = 0.30
OB_EXIT_POS = (1012, 527)
OB_RETURN_POS = (540, 1277)

# 活动页底部第一排的五个按钮（Fight/Refinery/Training/Snowflakes/Rewards），
# 主界面没有这一排。按钮是纯静态 UI，实测活动页像素差 0.0、主界面 60~90，比看返回按钮稳。
EVENT_UI_DIR = os.path.join(TEMPLATE_DIR, "event", "ui")
EVENT_UI_BOXES = [
    ("Fight", (101, 1639, 179, 1721)),
    ("Refinery", (301, 1639, 379, 1721)),
    ("Training", (501, 1639, 579, 1721)),
    ("Snowflakes", (701, 1639, 779, 1721)),
    ("Rewards", (901, 1639, 979, 1721)),
]
EVENT_UI_DIFF = 15.0
EVENT_UI_HITS = 2


def event_shape_key(name):
    """把「Bauble（G）」这类名字还原成形状名「Bauble」，普通版和（G）版同形。"""
    n = name.strip()
    for suffix in ("（G）", "(G)"):
        if n.endswith(suffix):
            return n[:-len(suffix)].strip()
    return n


def event_gold_ratio(img):
    """命中块里金色像素占比，用来区分普通版和（G）版。"""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    gold = (h >= 12) & (h <= 45) & (s >= 90) & (v >= 90)
    return float(gold.mean())


_EVENT_TEMPLATES_CACHE = None


def load_event_templates():
    """活动页资源小图标放在 templates\\event 里（Bauble/Cookie/.../gift）。"""
    global _EVENT_TEMPLATES_CACHE
    if _EVENT_TEMPLATES_CACHE is None:
        _EVENT_TEMPLATES_CACHE = _load_images_from_dir(
            os.path.join(TEMPLATE_DIR, "event"))
    return _EVENT_TEMPLATES_CACHE


_EVENT_UI_CACHE = None


def load_event_ui():
    """活动页底部第一排五个按钮的小图，用来判「现在是不是活动页」。"""
    global _EVENT_UI_CACHE
    if _EVENT_UI_CACHE is not None:
        return _EVENT_UI_CACHE
    out = []
    for name, box in EVENT_UI_BOXES:
        for ext in SUPPORTED_EXT:
            path = os.path.join(EVENT_UI_DIR, name + ext)
            if not os.path.isfile(path):
                continue
            image = imread_unicode(path)
            if image is not None:
                out.append((name, box, image))
            break
    _EVENT_UI_CACHE = out
    return out


def suppress_close_candidates(candidates, min_dist, *, x_index, y_index,
                              limit=None):
    """对已按优先级排序的候选做方形 NMS，保留原元组和先后顺序。"""
    kept = []
    for candidate in candidates:
        cx, cy = candidate[x_index], candidate[y_index]
        if all(abs(cx - old[x_index]) > min_dist
               or abs(cy - old[y_index]) > min_dist for old in kept):
            kept.append(candidate)
            if limit is not None and len(kept) >= limit:
                break
    return kept


def find_event_points(frame, tpls, bands, threshold, scales, nms=45,
                      gift_threshold=0.72, gift_scales=None, ky=1.0):
    """在左右两条列带里找所有资源图标，返回 [(cx, cy, 名称, 分数)]。

    Bauble / Cookie / Gingerbread / Sleigh Bell / Holly 及其（G）版都是按实测
    尺寸截的模板，用 scales 做小范围缩放比对；同形状的普通版与（G）版共用一个
    位置，最后由命中块的金色占比决定报哪个名字（≥EVENT_GOLD_RATIO 记为（G））。
    gift 单独一套 88x84 模板和专用阈值。
    """
    groups = {}
    gift_tpl = None
    gift_scale_list = (tuple(gift_scales) if gift_scales is not None
                       else (0.95, 1.0, 1.05))
    try:
        ky = float(ky)
    except (TypeError, ValueError):
        ky = 1.0
    if not math.isfinite(ky) or ky <= 0:
        ky = 1.0
    for tname, tpl in tpls.items():
        if tname.lower() == "gift":
            gift_tpl = tpl
            continue
        groups.setdefault(event_shape_key(tname), []).append(tpl)

    cand = []
    for bx0, by0, bx1, by1 in bands:
        roi = frame[by0:by1, bx0:bx1]
        if roi.size == 0:
            continue
        if gift_tpl is not None:
            for scale in gift_scale_list:
                tpl = template_at_scale(gift_tpl, scale)
                th, tw = tpl.shape[:2]
                if th >= roi.shape[0] or tw >= roi.shape[1]:
                    continue
                res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                ys, xs = np.where(res >= gift_threshold)
                for y, x in zip(ys, xs):
                    cand.append((float(res[y, x]), "gift",
                                 int(x + bx0 + tw // 2), int(y + by0 + th // 2)))
        for shape, variants in groups.items():
            for scale in scales:
                for tpl0 in variants:
                    tpl = template_at_scale(tpl0, scale)
                    th, tw = tpl.shape[:2]
                    if th >= roi.shape[0] or tw >= roi.shape[1]:
                        continue
                    res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                    ys, xs = np.where(res >= threshold)
                    for y, x in zip(ys, xs):
                        cand.append((float(res[y, x]), shape,
                                     int(x + bx0 + tw // 2), int(y + by0 + th // 2)))

    cand.sort(reverse=True)
    kept = suppress_close_candidates(cand, nms, x_index=2, y_index=3)

    points = []
    gold_half = max(1, int(round(30 * ky)))
    for score, shape, cx, cy in kept:
        if shape == "gift":
            points.append((cx, cy, "gift", score))
            continue
        patch = frame[max(0, cy - gold_half):cy + gold_half,
                      max(0, cx - gold_half):cx + gold_half]
        gold = (event_gold_ratio(patch)
                if patch.shape[:2] == (gold_half * 2, gold_half * 2) else 0.0)
        name = shape + ("（G）" if gold >= EVENT_GOLD_RATIO else "")
        points.append((cx, cy, name, score))
    points.sort(key=lambda v: v[1])
    return points


def crop_region(frame, region):
    """按 [x, y, w, h] 裁剪并修正越界，返回 (crop, x, y)；无效时 crop 为 None。"""
    if frame is None or not region or len(region) < 4:
        return None, 0, 0
    fh, fw = frame.shape[:2]
    l, t, w, h = [int(v) for v in region[:4]]
    l = max(0, min(l, fw - 1))
    t = max(0, min(t, fh - 1))
    w = max(1, min(w, fw - l))
    h = max(1, min(h, fh - t))
    crop = frame[t:t + h, l:l + w]
    if crop.size == 0:
        return None, 0, 0
    return crop, l, t


def match_one(frame, tpl, threshold, scales, region=None):
    """整帧或指定区域找模板，支持多尺度。region 为 [x, y, w, h]。"""
    ox, oy = 0, 0
    if region:
        crop, ox, oy = crop_region(frame, region)
        if crop is None:
            return None
        frame = crop
    fh, fw = frame.shape[:2]
    best_score, best_box = 0.0, None

    for scale in scales:
        img = template_at_scale(tpl, scale)
        th, tw = img.shape[:2]
        if th > fh or tw > fw:
            continue
        result = cv2.matchTemplate(frame, img, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        if max_val > best_score:
            best_score = max_val
            best_box = (max_loc[0], max_loc[1], tw, th)

    if best_box is None or best_score < threshold:
        return None
    x, y, w, h = best_box
    return best_score, (x + w // 2 + ox, y + h // 2 + oy)


def find_all(frame, tpl, threshold, limit, min_dist, region=None,
             scales=None):
    """一帧里找出所有达到阈值的匹配点，NMS 去重（同屏多个礼包用）。

    region 给定时只在 [x, y, w, h] 内搜索，返回的坐标仍是整帧坐标。
    scales 给定时按多个缩放比例各匹配一次再合并（礼包远近大小不一）。
    """
    ox = oy = 0
    if region and len(region) >= 4:
        crop, ox, oy = crop_region(frame, region)
        if crop is None:
            return []
        frame = crop

    fh, fw = frame.shape[:2]
    limit = max(1, int(limit))
    pool = []
    for s in (scales or [1.0]):
        s = float(s)
        t = template_at_scale(tpl, s, near_one=1e-3)
        th, tw = t.shape[:2]
        if th > fh or tw > fw:
            continue
        result = cv2.matchTemplate(frame, t, cv2.TM_CCOEFF_NORMED)
        for _ in range(limit * 3):
            _, score, _, loc = cv2.minMaxLoc(result)
            if score < threshold:
                break
            pool.append((float(score), loc[0] + tw // 2 + ox,
                         loc[1] + th // 2 + oy))
            x0 = max(0, loc[0] - min_dist // 2)
            x1 = min(result.shape[1], loc[0] + min_dist // 2)
            y0 = max(0, loc[1] - min_dist // 2)
            y1 = min(result.shape[0], loc[1] + min_dist // 2)
            result[y0:y1, x0:x1] = -1.0

    pool.sort(key=lambda c: -c[0])
    return suppress_close_candidates(
        pool, min_dist * 0.7, x_index=1, y_index=2, limit=limit)


def scale_geometry(cfg, kx, ky):
    """把几何副本里所有坐标从基准分辨率换算到模拟器实际分辨率。"""

    def point(pt):
        if isinstance(pt, (list, tuple)) and len(pt) == 2:
            return [int(round(pt[0] * kx)), int(round(pt[1] * ky))]
        return pt

    def box(bx):
        if isinstance(bx, (list, tuple)) and len(bx) == 4:
            return [int(round(bx[0] * kx)), int(round(bx[1] * ky)),
                    int(round(bx[2] * kx)), int(round(bx[3] * ky))]
        return bx

    for item in (cfg.get("items") or {}).values():
        if "trigger_pos" in item:
            item["trigger_pos"] = point(item["trigger_pos"])
        if "region" in item:
            item["region"] = box(item["region"])
        if "rect" in item:
            item["rect"] = box(item["rect"])
        for key in ("entry", "fight", "panel_toggle", "fire_all"):
            if key in item:
                item[key] = point(item[key])
        if isinstance(item.get("bands"), list):
            item["bands"] = [box(band) for band in item["bands"]]
        if isinstance(item.get("cells"), list):
            item["cells"] = [point(cell) for cell in item["cells"]]
        ready_fill = item.get("ready_if_fill")
        if isinstance(ready_fill, dict) and isinstance(
                ready_fill.get("bands"), list):
            ready_fill["bands"] = [box(band) for band in ready_fill["bands"]]
        for step in item.get("sequence") or []:
            if "pos" in step:
                step["pos"] = point(step["pos"])
            if "else_pos" in step:
                step["else_pos"] = point(step["else_pos"])
            for key in ("region", "attack_region"):
                if key in step:
                    step[key] = box(step[key])
            if "dx" in step:
                step["dx"] = int(round(step["dx"] * kx))
            if "dy" in step:
                step["dy"] = int(round(step["dy"] * ky))
            if "min_area" in step:
                step["min_area"] = max(
                    1, int(round(step["min_area"] * kx * ky)))
            for slot in step.get("slots") or []:
                if "label" in slot:
                    slot["label"] = box(slot["label"])
                if "pos" in slot:
                    slot["pos"] = point(slot["pos"])
            scroll = step.get("scroll") or {}
            if "from" in scroll:
                scroll["from"] = point(scroll["from"])
            if "to" in scroll:
                scroll["to"] = point(scroll["to"])
            if "axis_x" in scroll:
                scroll["axis_x"] = int(round(scroll["axis_x"] * kx))


def scaled_geometry(cfg, kx, ky):
    """返回运行期几何副本，绝不修改调用方共享的规范几何。

    分辨率偏差不超过 1% 时只做深复制，不做坐标取整。
    """
    cloned = copy.deepcopy(cfg)
    if abs(kx - 1) > 0.01 or abs(ky - 1) > 0.01:
        scale_geometry(cloned, kx, ky)
    return cloned


class Viewport:
    """运行期几何视口：设备尺寸、基准换算倍率与模板缩放。

    按 contracts.ViewportPort 结构实现（本文件不导入 contracts）。
    两套口径分开：point/box 跟随可配置的 device_base（kx/ky）；
    frame_scale/xyxy 按当前帧对固定 1080×1920 严格换算，无容差特例。
    """

    def __init__(self, base_size=(1080, 1920)):
        self._dev_w, self._dev_h = int(base_size[0]), int(base_size[1])
        self._kx = self._ky = 1.0
        self._scales = (1.0,)

    @property
    def kx(self):
        return self._kx

    @property
    def ky(self):
        return self._ky

    @property
    def scales(self):
        return self._scales

    @property
    def dev_w(self):
        return self._dev_w

    @property
    def dev_h(self):
        return self._dev_h

    def update(self, device_size, base_size, scales):
        """按设备尺寸与基准尺寸重算倍率并记录模板缩放；返回几何是否变化。"""
        old = (self._dev_w, self._dev_h, self._kx, self._ky, self._scales)
        self._dev_w, self._dev_h = int(device_size[0]), int(device_size[1])
        self._kx = self._dev_w / float(base_size[0])
        self._ky = self._dev_h / float(base_size[1])
        self._scales = tuple(scales)
        return old != (self._dev_w, self._dev_h, self._kx, self._ky, self._scales)

    def point(self, pt):
        """把基准分辨率坐标点换算成当前设备像素。"""
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            return pt
        return [int(round(pt[0] * self._kx)), int(round(pt[1] * self._ky))]

    def box(self, box):
        """把基准分辨率 [x,y,w,h] 或 [x1,y1,x2,y2] 框换算成当前设备像素。"""
        if not isinstance(box, (list, tuple)) or len(box) < 4:
            return box
        return [int(round(box[0] * self._kx)), int(round(box[1] * self._ky)),
                int(round(box[2] * self._kx)), int(round(box[3] * self._ky))]

    @staticmethod
    def frame_scale(frame_shape):
        """按当前帧尺寸对固定 1080×1920 基准算 sx/sy（裁剪帧时不能用 kx/ky 顶替）。"""
        h, w = frame_shape[:2]
        return w / 1080.0, h / 1920.0

    def xyxy(self, box, frame_shape):
        """把基准 1080x1920 的 x1,y1,x2,y2 框换算到当前帧；严格按帧比例，无容差特例。"""
        sx, sy = self.frame_scale(frame_shape)
        x1, y1, x2, y2 = box
        return (int(round(x1 * sx)), int(round(y1 * sy)),
                int(round(x2 * sx)), int(round(y2 * sy)))

    def config_geometry(self, cfg):
        """返回按当前倍率缩放的几何副本（不修改传入对象）。"""
        return scaled_geometry(cfg, self._kx, self._ky)
# Arcanist 脚本（Essence 子页）固定坐标与判定阈值（基准 1080×1920，见 docs/UI元素表/15-Arcanist.md）
ARCANIST_MENU_POS = (539, 1816)
ARCANIST_ENTRY_POS = (600, 837)
ARCANIST_SATCHEL_POS = (950, 1695)
ARCANIST_ESSENCE_TAB_POS = (168, 1680)
ARCANIST_LEFT_POS = (820, 287)
ARCANIST_RIGHT_POS = (920, 290)
ESSENCE_NAMES = ("Soft", "Dense", "Jagged", "Necrotic", "Chromatic")
ESSENCE_BATTLE_WAIT_RATIO = 0.30      # 剩余血量低于该比例才等战斗结束
ESSENCE_BATTLE_WAIT_TIMEOUT = 120.0   # 等待战斗结束上限（秒）
ESSENCE_BATTLE_POLL = 0.4             # 等待时截帧轮询间隔（秒）

# Codes 脚本（Options → Codes 兑换面板）固定坐标与阈值（基准 1080×1920，见 docs/UI元素表/20-其他菜单页.md）
CODES_MENU_POS = (539, 1816)
CODES_OPTIONS_POS = (480, 1437)
CODES_LINK_POS = (539, 1611)
CODES_ENTRY_BOX = (472, 1562, 608, 1656)       # x1, y1, x2, y2：Options 底部 Codes 入口
CODES_ENTRY_RED_MIN = 0.50                     # 常态红/面板打开橙都算入口存在
CODES_PANEL_BOX = (90, 600, 990, 990)          # 主面板判定框
CODES_PANEL_GRAY_MIN = 0.50
CODES_ECHO_Y = (640, 720)                      # 输入回显盒所在横向带
CODES_ECHO_WHITE_MIN = 120                     # 白字像素低于此值算空态（空框 `> <` 约 72）
CODES_MSG_ZONE = (150, 645, 940, 760)          # 提示行黄字检测区（避开 Options 页左侧黄块）
CODES_YELLOW_MIN_PIXELS = 25
CODES_CLEAR_POS = (939, 972)
CODES_SUBMIT_POS = (539, 1126)
CODES_SUBMIT_BOX = (454, 1090, 626, 1164)      # Submit 按钮框
CODES_SUBMIT_READY_MIN = 0.40                  # 常态红占比上限阈值（实测 0.93）
CODES_SUBMIT_COOLDOWN_MAX = 0.15               # 冷却暗红占比上限（实测 0.004）
CODES_KEYS = {
    "Q": (133, 796), "W": (223, 796), "E": (313, 796), "R": (403, 796),
    "T": (493, 796), "Y": (583, 796), "U": (673, 796), "I": (763, 796),
    "O": (853, 796), "P": (943, 796),
    "A": (155, 884), "S": (245, 884), "D": (335, 884), "F": (425, 884),
    "G": (515, 884), "H": (605, 884), "J": (695, 884), "K": (785, 884),
    "L": (875, 884),
    "Z": (187, 972), "X": (277, 972), "C": (367, 972), "V": (457, 972),
    "B": (547, 972), "N": (637, 972), "M": (727, 972),
}
CODES_TAP_WAIT = 0.25                          # 键帽逐字点击间隔（秒）
CODES_TAP_WAIT_SLOW = 0.35                     # 回显不符重打时的慢速间隔
CODES_MENU_WAIT = 0.8                          # 底部菜单展开
CODES_PAGE_WAIT = 0.9                          # Options 页 / Codes 面板切换
CODES_SUBMIT_POLL = 0.35                       # Submit 后轮询提示间隔
CODES_SUBMIT_TIMEOUT = 7.0                     # 等提示文案上限（秒）
CODES_RESET_TIMEOUT = 6.0                      # 等提示自动清空/按钮恢复上限

# 游戏 JSON 导出（Stats → Export Stats To JSON）固定坐标与阈值（基准 1080×1920，实测）
STATS_MENU_POS = (539, 1816)
STATS_ENTRY_POS = (200, 1437)
STATS_SCROLL_START = (300, 1450)
STATS_SCROLL_END = (300, 500)
STATS_SCROLL_TIMES = 4
STATS_EXPORT_POS = (150, 1276)
STATS_EXPORT_BOX = (54, 1240, 246, 1312)       # 红(常态 0.865) / 橙(待二次确认 0.865)
STATS_EXPORT_COLOR_MIN = 0.40

# 主界面右侧 Auto 自动推层按钮（基准 1080×1920，实测：暗 0.000 / 绿 0.244）
MAIN_AUTO_POS = (1012, 1014)
MAIN_AUTO_BOX = (976, 990, 1048, 1040)
MAIN_AUTO_GREEN_MIN = 0.10

# 楼层切换弹窗（Floor Select，见 docs/UI元素表.md 1.1）
FLOOR_BTN_POS = (1012, 820)
FLOOR_CLOSE_POS = (539, 1556)
FLOOR_WORLD_POS = {1: (699, 156), 2: (789, 156), 3: (879, 156), 4: (969, 156)}
FLOOR_WORLD_BOX = {
    1: (671, 132, 727, 182),
    2: (761, 132, 817, 182),
    3: (851, 132, 907, 182),
    4: (941, 132, 997, 182),
}
FLOOR_GRID_X = (410, 830)                      # 左列奇数层、右列偶数层
FLOOR_GRID_Y0 = 221
FLOOR_GRID_DY = 62
FLOOR_GREEN_MIN = 0.30

# 右上角矿车（Currencies 资源总览，基准 1080×1920，实测单屏无滚动）
MINECART_ENTRY_POS = (1006, 62)
MINECART_CLOSE_POS = (540, 1640)
MINECART_TAB_Y = 200
MINECART_TAB_X0 = 355                          # idx=0 公文包(Veins), 1..4 World 1..4 Ores
MINECART_TAB_DX = 100
MINECART_ROW_Y0 = 260
MINECART_ROW_H = 40
MINECART_VEIN_ROW_START = 6                    # 公文包页前 6 行为 Chests/Points，第 6..26 行为 21 种 Vein
MINECART_ORE_NAME_X = (120, 355)
MINECART_ORE_VAL_X = (405, 570)
MINECART_BAR_VAL_X = (620, 820)                # 矿车 World 1..4 页右列 Bar 持有量（实测）
MINECART_VEIN_NAME_X = (120, 430)
MINECART_VEIN_VAL_X = (485, 740)
MINECART_STAR_TAB_IDX = 5                      # Tab 6 (x=855, y=200) 星星页（单屏无滚动）
MINECART_STAR_ROW_START = 1                    # Row 0 = Super Stars；Row 1..23 = 23 颗星
MINECART_STAR_NAME_X = (120, 350)
MINECART_STAR_VAL_X = (395, 640)

# 主界面顶部钻石数字区（零切页直读，3× 放大 RapidOCR，实测 100% 命中）
TOP_GEMS_BOX = (585, 48, 792, 90)

# Craft 合成页（基准 1080×1920，见 docs/UI元素表/16-Craft.md）
CRAFT_MENU_POS = (539, 1816)
CRAFT_ENTRY_POS = (200, 1117)
CRAFT_MAX_POS = (504, 1723)
CRAFT_MAX_BOX = (458, 1680, 550, 1756)         # 选中态亮绿
CRAFT_MAX_GREEN_MIN = 0.25
CRAFT_ALL_POS = (770, 1723)
CRAFT_ALL_BOX = (664, 1680, 874, 1756)         # 首击变橙、二击合成
CRAFT_ALL_COLOR_MIN = 0.25

# Construct → Statues 建造页（基准 1080×1920，实测 + 用户确认亮红与暗红同坐标）
CONSTRUCT_MENU_POS = (539, 1816)
CONSTRUCT_ENTRY_POS = (600, 657)
CONSTRUCT_STATUES_POS = (540, 1673)
STATUE_ACTION_POS = (850, 1437)
STATUE_ACTION_BOX = (750, 1378, 950, 1496)     # 暗红不可点 0.000 / 亮红可点 >= 0.30
STATUE_ACTION_RED_MIN = 0.30

# Stargazing 观星页（基准 1080×1920，见 docs/UI元素表/12-Stargazing.md 与截图 49~54 实测）
STARGAZING_MENU_POS = (539, 1816)
STARGAZING_ENTRY_POS = (800, 657)
STARGAZING_TAB_POS = {
    "stars": (240, 1673),
    "upgrades": (440, 1673),
    "super_stars": (640, 1673),
    "black_hole": (840, 1673),
}
STARGAZING_WISH_POS = (124, 313)
STARGAZING_WISH_BOX = (78, 274, 170, 352)      # 红底望远镜 Wish 按钮（解锁 Ctrl+S 时可见）
STARGAZING_WISH_RED_MIN = 0.15
STARGAZING_WISH_ROTATION_POS = {
    "A": (478, 507),
    "B": (578, 507),
    "C": (678, 507),
    "D": (778, 507),
    "E": (878, 507),
}
# Stars 子页卡片相对几何（以卡片顶部标题黄字中心 y_title 为基准）
STAR_CARD_GOTO_X = 164
STAR_CARD_GOTO_DY = 112                        # 左上角上箭头：去往该星当前层
STAR_CARD_FOLLOW_X = 164
STAR_CARD_FOLLOW_DY = 320                      # 左下角跟随按钮（Ctrl+F）
STAR_CARD_BUY_X = 820
STAR_CARD_BUY_DY = 354                         # 右侧升级/Maxed 按钮中心
STAR_CARD_BUY_HALF_W = 76
STAR_CARD_BUY_HALF_H = 38
STAR_FIRST_SIGHTING_BOX = (220, 645, 410, 745) # 首卡 Aries Sighting: Floor N 零滚动读取区
# Upgrades / Super Stars 子页卡片右侧购买按钮相对偏移
STAR_UPG_BUY_X = 820
STAR_UPG_BUY_DY = 152
STAR_UPG_BUY_HALF_W = 76
STAR_UPG_BUY_HALF_H = 56
STAR_SUPER_BUY_X = 876
STAR_SUPER_BUY_DY = 55
STAR_SUPER_BUY_HALF_W = 76
STAR_SUPER_BUY_HALF_H = 38
STAR_BUY_RED_MIN = 0.25
STAR_BUY_GREEN_MIN = 0.25
# 列表滚动参数（避开底部子页栏与顶部标题栏）
STARGAZING_SCROLL_DOWN = ((540, 1360), (540, 620))
STARGAZING_SCROLL_UP = ((540, 620), (540, 1360))
# 主界面屏幕中心长按（+25% 刷星效率，10 秒分段）
STARGAZING_HOLD_CENTER_POS = (540, 960)
STARGAZING_HOLD_SEGMENT_SECONDS = 10.0
# Black Hole（黑洞）3 槽图标与数值框及 Feed 按钮（基准 1080×1920，已基于 54_Stargazing_BlackHole.png 离线实测）
STARGAZING_BLACK_HOLE_ICON_BOXES = (
    (75, 1410, 200, 1515),                     # 槽 1：随机 Vein（Stone..Neon Vein）
    (245, 1410, 370, 1515),                    # 槽 2：随机前期星（Aries..Pisces）
    (415, 1410, 540, 1515),                    # 槽 3：随机后期星（Ophiuchus..Cetus）
)
STARGAZING_BLACK_HOLE_TEXT_BOXES = (
    (68, 1515, 206, 1602),
    (238, 1515, 376, 1602),
    (408, 1515, 546, 1602),
)
STARGAZING_BLACK_HOLE_ICON_SCORE_MIN = 0.78
STARGAZING_BLACK_HOLE_ICON_MARGIN_MIN = 0.12
STARGAZING_BLACK_HOLE_FEED_POS = (860, 1505)
STARGAZING_BLACK_HOLE_FEED_BOX = (780, 1457, 941, 1553)

# Drone Suits 子页（见 docs/UI元素表/02-Drone.md 02.1）
DRONE_MENU_POS = (539, 1816)
DRONE_ENTRY_POS = (400, 297)
DRONE_SUITS_TAB_POS = (540, 1673)
DRONE_SUIT_X0 = 44
DRONE_SUIT_Y0 = 476
DRONE_SUIT_DX = 200
DRONE_SUIT_DY = 128
DRONE_SUIT_W = 192
DRONE_SUIT_H = 128
DRONE_SUIT_EQUIPPED_WHITE_MIN = 0.25           # 顶边内侧白描边占比（实测已装 0.40 / 未装 0.00）

# Bomb 面板内置 Auto-Bomb 开关（基准 1080×1920，实测：红 Auto 0.366 / 绿 Stop 0.444）
BOMB_PANEL_TOGGLE_POS = (945, 1605)
BOMB_AUTO_POS = (135, 1280)
BOMB_AUTO_BOX = (100, 1255, 176, 1309)
BOMB_AUTO_GREEN_MIN = 0.25
BOMB_AUTO_RED_MIN = 0.20
