# -*- coding: utf-8 -*-
"""IOM - Best Floor To Farm V3.4.6 纯 Python 离线计算引擎。

静态表外置在 data\\best_floor_data.json（86 种 Ore、21 种 Vein、132 层词条）；
计算公式 1:1 对齐 V3.4.6（Best Ore / Best Veins / Floors），零外部依赖、毫秒级计算。
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass

from .config import BEST_FLOOR_DATA_PATH

_DATA_CACHE: dict | None = None
_DATA_MTIME: float = -1.0


def _round_half_up(x: float) -> int:
    """对齐 Excel ROUND(x, 0)：0.5 远离 0 进位（Python 内置 round 为奇偶舍入）。"""
    return int(math.floor(x + 0.5))


def load_best_floor_data(path: str = BEST_FLOOR_DATA_PATH) -> dict:
    """加载外置数据表并按 mtime 缓存，替换文件后自动生效。"""
    global _DATA_CACHE, _DATA_MTIME
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = -1.0
    if _DATA_CACHE is not None and mtime == _DATA_MTIME:
        return _DATA_CACHE
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    floors = _build_floors(raw)
    ores_by_name = {o["name"]: o for o in raw["ores"]}
    ores_by_index = {o["index"]: o for o in raw["ores"]}
    veins_by_name = {v["name"]: v for v in raw["veins"]}
    data = {
        "meta": {
            "source": raw.get("source", ""),
            "sheet_version": raw.get("sheet_version", ""),
            "game_version": raw.get("game_version", ""),
        },
        "world_floor_caps": {int(k): int(v) for k, v in raw["world_floor_caps"].items()},
        "ores": raw["ores"],
        "veins": raw["veins"],
        "ores_by_name": ores_by_name,
        "ores_by_index": ores_by_index,
        "veins_by_name": veins_by_name,
        "floors": floors,
    }
    _DATA_CACHE = data
    _DATA_MTIME = mtime
    return data


def _build_floors(raw: dict) -> list[dict]:
    """构建 1..132 层静态矿石分布与负面词条乘数（对齐 Floors!A2:N133）。"""
    modifiers = raw.get("floor_modifiers") or []
    max_floor = int(raw.get("max_floor", 132))
    out = []
    for f in range(1, max_floor + 1):
        world = 1 if f <= 42 else (2 if f <= 72 else (3 if f <= 102 else 4))
        ore_a = _round_half_up(f / 2.0) + max(0, int(math.floor((f - 13) / 6.0)))
        ore_b = ore_a + 1
        share_a = 0.8 if (f % 2 == 1) else 0.5
        share_b = 1.0 - share_a
        gf_list = [m["golden_floor_chance"] for m in modifiers
                   if m["from"] <= f <= m["to"] and m.get("golden_floor_chance") is not None]
        gf = max(gf_list) if gf_list else None
        rb_x = math.prod(
            (m["rainbow_multi_x"] for m in modifiers
             if m["from"] <= f <= m["to"] and m.get("rainbow_multi_x") is not None),
            start=1.0,
        )
        go_x = math.prod(
            (m["golden_ore_multi_x"] for m in modifiers
             if m["from"] <= f <= m["to"] and m.get("golden_ore_multi_x") is not None),
            start=1.0,
        )
        pr_d = sum(
            m["prismatic_chance_delta"] for m in modifiers
            if m["from"] <= f <= m["to"] and m.get("prismatic_chance_delta") is not None
        )
        po_x = math.prod(
            (m["portal_chance_x"] for m in modifiers
             if m["from"] <= f <= m["to"] and m.get("portal_chance_x") is not None),
            start=1.0,
        )
        sp_x = math.prod(
            (m["game_speed_x"] for m in modifiers
             if m["from"] <= f <= m["to"] and m.get("game_speed_x") is not None),
            start=1.0,
        )
        out.append({
            "floor": f,
            "world": world,
            "ore_a": ore_a,
            "ore_b": ore_b,
            "share_a": share_a,
            "share_b": share_b,
            "golden_floor_override": gf,
            "rainbow_x": rb_x,
            "golden_ore_x": go_x,
            "prismatic_delta": pr_d,
            "portal_x": po_x,
            "speed_x": sp_x,
            "negative": (gf is not None or rb_x != 1.0 or go_x != 1.0
                         or pr_d != 0.0 or po_x != 1.0),
        })
    return out


def list_ores(path: str = BEST_FLOOR_DATA_PATH) -> list[dict]:
    return list(load_best_floor_data(path)["ores"])


def list_veins(path: str = BEST_FLOOR_DATA_PATH) -> list[dict]:
    return list(load_best_floor_data(path)["veins"])


@dataclass(frozen=True)
class FarmRecommendation:
    """一次计算器的结构化输出（Ore 与 Vein 共用）。"""
    kind: str                    # "ore" | "vein"
    name: str
    unlocked: bool
    best_floor: int | None
    use_void: bool
    recommended_bomb: str        # "Bomb Of Plenty (G)" | "Transmuter Bomb (G)" | "Veinmorpher (G)"
    top5: tuple                  # ((floor, relative_value), ...)
    veins_per_hour: float | None = None
    ores_per_hour: float | None = None
    bars_per_hour: float | None = None
    can_oneshot: bool = True
    warning: str = ""


def _pct(stats: dict, key: str) -> float:
    try:
        return min(max(float(stats.get(key, 0.0) or 0.0) / 100.0, 0.0), 1.0)
    except (TypeError, ValueError):
        return 0.0


def _raw_pct(stats: dict, key: str) -> float:
    try:
        return max(0.0, float(stats.get(key, 0.0) or 0.0) / 100.0)
    except (TypeError, ValueError):
        return 0.0


def _num(stats: dict, key: str, default: float = 0.0) -> float:
    try:
        val = stats.get(key, default)
        return float(default if val is None else val)
    except (TypeError, ValueError):
        return float(default)


def _w4_speed_mod(quests_done: float) -> float:
    if quests_done >= 23:
        return 0.2
    if quests_done >= 15:
        return 0.3
    if quests_done >= 12:
        return 0.4
    if quests_done >= 7:
        return 0.5
    if quests_done >= 4:
        return 0.6
    if quests_done >= 1:
        return 0.7
    return 0.8


def _base_game_speed(stats: dict, floors: list[dict]) -> tuple[float, bool, float, int]:
    cur_floor = int(_num(stats, "current_floor", 1))
    fn_arr = stats.get("fishing_notices_array") or []
    w3_fast = bool(fn_arr[14]) if isinstance(fn_arr, list) and len(fn_arr) > 14 else False
    w4_mod = _w4_speed_mod(_num(stats, "world_4_quest_progress", 0.0))
    worlds = max(1, min(4, int(_num(stats, "worlds_unlocked", 1))))
    cur_sp_x = floors[cur_floor - 1]["speed_x"] if 1 <= cur_floor <= len(floors) else 1.0
    speed = (
        _num(stats, "game_speed_multi", 1.0)
        / (0.7 if (73 <= cur_floor <= 102 and not w3_fast) else 1.0)
        / ((1.0 - w4_mod) if (103 <= cur_floor <= 132) else 1.0)
        / cur_sp_x
    )
    return speed, w3_fast, w4_mod, worlds


def _can_oneshot_ore(stats: dict, ore: dict) -> bool:
    """对齐 Floors!AY2:AY87：判断炸弹能否 100% 一发秒杀该矿石。"""
    add_multi = _num(stats, "bomb_additional_multiplier", 0.0)
    bomb_dmg = _num(stats, "bomb_damage", 0.0) * min(1.0 + add_multi, 99999.0)
    red = float(ore.get("damage_reduction", 0.0) or 0.0)
    hp = float(ore.get("health", 0.0) or 0.0)
    cc = _pct(stats, "bomb_crit_chance")
    sc = _pct(stats, "bomb_super_crit_chance")
    uc = _pct(stats, "bomb_ultra_crit_chance")
    oc = _pct(stats, "bomb_omega_crit_chance")
    tier = str(ore.get("crit_tier_needed") or "")
    if tier == "Super" and sc < 1.0:
        return False
    if tier == "Ultra" and uc < 1.0:
        return False
    if tier == "Omega" and oc < 1.0:
        return False
    bd = bomb_dmg - bomb_dmg * red
    bdc = bd * _num(stats, "bomb_crit_damage", 1.0)
    bds = bdc * _num(stats, "bomb_super_crit_damage", 1.0)
    bdu = bds * _num(stats, "bomb_ultra_crit_damage", 1.0)
    bdo = bdu * _num(stats, "bomb_omega_crit_damage", 1.0)
    if bd > hp:
        return True
    if cc >= 1.0 and bdc > hp:
        return True
    if sc >= 1.0 and bds > hp:
        return True
    if uc >= 1.0 and bdu > hp:
        return True
    if oc >= 1.0 and bdo > hp:
        return True
    return False


def calc_best_ore(stats: dict, ore_name: str, *, show_w4: bool = False,
                  data_path: str = BEST_FLOOR_DATA_PATH) -> FarmRecommendation:
    """按 V3.4.6 Best Ore 完整公式计算指定矿石的最佳楼层、Void 无人机与炸弹。"""
    data = load_best_floor_data(data_path)
    ore = data["ores_by_name"].get(ore_name)
    if ore is None:
        return FarmRecommendation(
            kind="ore", name=ore_name, unlocked=False, best_floor=None,
            use_void=False, recommended_bomb="Bomb Of Plenty (G)", top5=(),
            warning="未知矿石：%s" % ore_name,
        )
    floors = data["floors"]
    ore_idx = int(ore["index"])
    base_speed, w3_fast, w4_mod, worlds = _base_game_speed(stats, floors)
    if int(ore["world"]) > worlds:
        return FarmRecommendation(
            kind="ore", name=ore_name, unlocked=False, best_floor=None,
            use_void=False, recommended_bomb="Bomb Of Plenty (G)", top5=(),
            warning="%s 位于 World %d（当前已解锁 World %d）" % (ore_name, ore["world"], worlds),
        )

    v5 = _pct(stats, "golden_floor_chance")
    v6 = _num(stats, "golden_floor_multi", 1.0)
    v7 = _pct(stats, "rainbow_floor_chance")
    v8 = _num(stats, "rainbow_floor_multi", 1.0)
    v9 = _pct(stats, "galactic_floor_chance")
    v10 = _num(stats, "galactic_floor_multi", 1.0)
    v11 = _pct(stats, "prismatic_floor_chance")
    v12 = _num(stats, "prismatic_floor_multi", 1.0)
    v13 = _pct(stats, "golden_ore_chance")
    v14 = _num(stats, "golden_ore_multi", 1.0)
    v15 = _pct(stats, "rainbow_ore_chance")
    v16 = _num(stats, "rainbow_ore_multi", 1.0)
    v17 = _num(stats, "ore_income_multi", 1.0)
    v18 = _num(stats, "ores_per_screen", 10.0)
    v19 = _pct(stats, "void_portal_chance")
    void_fueled = bool(stats.get("is_drone_void_equipped_and_fueled", False))
    v20 = 0.0 if v19 == 0.0 else (1.0 if not void_fueled else _num(stats, "void_portal_multi", 0.0))
    v21 = _pct(stats, "golden_void_portal_chance")
    v22 = _num(stats, "golden_void_portal_multi", 1.0)
    v23 = _pct(stats, "rainbow_void_portal_chance")
    v24 = _num(stats, "rainbow_void_portal_multi", 1.0)
    v25 = _pct(stats, "galactic_void_portal_chance")
    v26 = _num(stats, "galactic_void_portal_multi", 1.0)
    v27 = _num(stats, "void_portal_base_multi", 1.0)

    aa12 = 2880.0
    aa23 = v19 * v21 * v23 * v25
    aa21 = v19 * v21 * v23 - aa23
    aa19 = v19 * v21 - (aa21 + aa23)
    aa17 = v19 - (aa19 + aa21 + aa23)
    ab17 = v20 * v27
    ab19 = ab17 * v22
    ab21 = ab19 * v24
    ab23 = ab21 * v26
    y3 = v19 if v19 < 1.0 else _raw_pct(stats, "void_portal_chance")
    y4 = aa17 * ab17 + aa19 * ab19 + aa21 * ab21 + aa23 * ab23
    y5 = _raw_pct(stats, "prismatic_floor_chance")

    # 理想楼层分母（对齐 Best Ore!X34 / X35）
    aa4 = (1.0 - v5) * (1.0 - v7)
    ab4 = v17
    aa5 = v5 * (1.0 - v7)
    ab5 = v6 * ab4
    aa6 = v5 * v7 * (1.0 - v9)
    ab6 = ab5 * v8
    aa7 = v5 * v7 * v9 * (1.0 - v11)
    ab7 = ab6 * v10
    aa8 = v5 * v7 * v9 * v11
    ab8 = ab7 * v12
    aa9 = (1.0 - v5) * v7 * (1.0 - v9)
    ab9 = v8 * ab4
    aa10 = (1.0 - v5) * v7 * v9 * (1.0 - v11)
    ab10 = ab9 * v10
    aa11 = (1.0 - v5) * v7 * v9 * v11
    ab11 = ab10 * v12
    ab27 = (1.0 - v13) + v13 * v14
    ab28 = (1.0 - v13) + v13 * v14 * ((1.0 - v15) + v15 * v16)
    sum_fl = (aa4 * ab4 + aa5 * ab5 + aa6 * ab6 + aa7 * ab7
              + aa8 * ab8 + aa9 * ab9 + aa10 * ab10 + aa11 * ab11)
    x34 = v18 * sum_fl * max(ab27, ab28) * (aa12 * base_speed)
    x35 = v18 * ((1.0 - v19) + y4 / ore_idx) * sum_fl * max(ab27, ab28) * (aa12 * base_speed)

    world_cap = data["world_floor_caps"][worlds]
    cap = min(world_cap, 132 if (show_w4 or ore_idx > 66) else 102)

    base_rows = []
    void_rows = []
    for fl in floors:
        f = fl["floor"]
        g = v5 if fl["golden_floor_override"] is None else fl["golden_floor_override"]
        pz = v11 if fl["prismatic_delta"] == 0.0 else min(max(y5 + fl["prismatic_delta"], 0.0), 1.0)
        ore_m = max(
            (1.0 - v13) + v13 * v14 * fl["golden_ore_x"],
            (1.0 - v13) + v13 * v14 * fl["golden_ore_x"] * ((1.0 - v15) + v15 * v16),
        )
        p_val = (
            ore_m * v17 * ((1.0 - g) + g * v6)
            * ((1.0 - v7) + v7 * fl["rainbow_x"] * v8
               * ((1.0 - v9) + v9 * v10 * ((1.0 - pz) + pz * v12)))
        )
        w_speed = ((1.0 if w3_fast else 0.7) if fl["world"] == 3
                   else ((1.0 - w4_mod) if fl["world"] == 4 else 1.0))
        q_val = aa12 * base_speed * fl["speed_x"] * w_speed
        r_val = 1.0 if v19 <= 0.0 else min(fl["portal_x"] * y3, 1.0) / v19
        s_val = ((fl["share_a"] if fl["ore_a"] == ore_idx else 0.0)
                 + (fl["share_b"] if fl["ore_b"] == ore_idx else 0.0))
        t_val = ((fl["share_a"] / fl["ore_a"] if fl["ore_a"] >= ore_idx else 0.0)
                 + (fl["share_b"] / fl["ore_b"] if fl["ore_b"] >= ore_idx else 0.0))
        u_val = v18 * s_val * p_val * q_val
        v_val = v18 * ((1.0 - r_val * v19) * s_val + r_val * y4 * t_val) * p_val * q_val
        if u_val > 0.0 and f <= world_cap:
            base_rows.append((f, u_val))
        if v_val > 0.0 and f <= cap:
            void_rows.append((f, v_val))

    base_rows.sort(key=lambda x: (-x[1], x[0]))
    void_rows.sort(key=lambda x: (-x[1], x[0]))
    x38 = base_rows[0][1] if base_rows else 0.0
    x42 = void_rows[0][1] if void_rows else 0.0
    owned_arr = stats.get("drones_suit_owned_array") or []
    void_owned = bool(owned_arr[7]) if isinstance(owned_arr, list) and len(owned_arr) > 7 else False
    use_void = (False if x38 >= x42 else True) if v19 > 0.0 else void_owned

    # 炸弹对比（对齐 Best Ore!Y69:Y71）
    v36 = max(1e-9, float(ore["base_cost"]) * _num(stats, "bar_craft_cost_multi", 1.0))
    v37 = min(_pct(stats, "free_craft_chance"), 0.999999)
    v38 = _raw_pct(stats, "double_craft_chance")
    v39 = _raw_pct(stats, "triple_craft_chance")
    v40 = _raw_pct(stats, "craft_5x_chance")
    v41 = _raw_pct(stats, "craft_10x_chance")
    v42 = _raw_pct(stats, "craft_20x_chance")
    v43 = _raw_pct(stats, "craft_100x_chance")
    v44 = _raw_pct(stats, "bomb_of_plenty_make_gold_chance")
    v45 = _num(stats, "bomb_of_plenty_multi", 1.0)
    v46 = _num(stats, "bomb_transmuter_multi", 1.0)
    v47 = _pct(stats, "bomb_trans_apply_bop_chance")

    y65 = v13 * (1.0 - v15)
    y66 = v13 * v15
    y64 = 1.0 - (y65 + y66)
    y67 = y64 + y65 * v14 + y66 * v14 * v16
    z65 = (v13 + (1.0 - v13) * v44) * (1.0 - v15)
    z66 = (v13 + (1.0 - v13) * v44) * v15
    z64 = 1.0 - (z65 + z66)
    z67 = z64 + z65 * v14 + z66 * v14 * v16
    y69 = (
        (1.0 / (1.0 - v37))
        * (1.0 + min(v38, 1.0) * 1.0)
        * (1.0 + min(v39, 1.0) * 2.0)
        * (1.0 + min(v40, 1.0) * 4.0)
        * (1.0 + min(v41, 1.0) * 9.0)
        * (1.0 + min(v42, 1.0) * 19.0)
        * (1.0 + min(v43, 1.0) * 99.0)
    )
    y70 = v45 * y69 / v36 * z67
    y71 = (v45 * y69 / v36 * (1.0 - v47)
           + y67 * v46 * (1.0 - v47)
           + v45 * z67 * y69 / v36 * v47
           + z67 * v45 * v46 * v47)
    bomb = "Transmuter Bomb (G)" if y71 > y70 else "Bomb Of Plenty (G)"

    chosen = void_rows if use_void else base_rows
    denom = (x35 if use_void else x34) or 1.0
    best_floor = chosen[0][0] if chosen else None
    top1_oph = chosen[0][1] if chosen else 0.0
    bar_out_multi = max(1.0, _num(stats, "bar_output_multi", 1.0))
    # y70 / y71 已包含炸弹倍率、金矿转化、免费/多倍合成期望与单次矿锭消耗 v36；
    # 除以基础矿倍率 y67 即为「每 1 份基础原矿产出期望对应的矿锭数」，再乘 bar_output_multi
    best_bar_factor = max(y70, y71) / max(y67, 1e-9) * bar_out_multi
    est_bph = top1_oph * best_bar_factor if top1_oph > 0.0 else 0.0
    top5 = tuple((f, val / denom) for f, val in chosen[:5])
    oneshot = _can_oneshot_ore(stats, ore)
    warn = "" if oneshot else "当前炸弹无法 100%% 一发秒杀 %s" % ore_name
    return FarmRecommendation(
        kind="ore", name=ore_name, unlocked=best_floor is not None,
        best_floor=best_floor, use_void=use_void, recommended_bomb=bomb,
        top5=top5, ores_per_hour=top1_oph, bars_per_hour=est_bph,
        can_oneshot=oneshot, warning=warn,
    )


def estimate_raw_ore_for_bars(stats: dict, ore_name: str, missing_bars: float, *,
                              safety_buffer: float = 1.15,
                              data_path: str = BEST_FLOOR_DATA_PATH) -> float:
    """将缺少的矿锭（Bar）按当前账号合成期望反推为所需原矿（Ore），默认加 +15% 余量。"""
    need = float(missing_bars or 0.0)
    if need <= 0.0:
        return 0.0
    data = load_best_floor_data(data_path)
    ore = data["ores_by_name"].get(ore_name)
    base_cost = float(ore["base_cost"]) if ore is not None else 10.0
    v36 = max(1e-9, base_cost * _num(stats, "bar_craft_cost_multi", 1.0))
    v37 = min(_pct(stats, "free_craft_chance"), 0.999999)
    v38 = _raw_pct(stats, "double_craft_chance")
    v39 = _raw_pct(stats, "triple_craft_chance")
    v40 = _raw_pct(stats, "craft_5x_chance")
    v41 = _raw_pct(stats, "craft_10x_chance")
    v42 = _raw_pct(stats, "craft_20x_chance")
    v43 = _raw_pct(stats, "craft_100x_chance")
    y69 = (
        (1.0 / (1.0 - v37))
        * (1.0 + min(v38, 1.0) * 1.0)
        * (1.0 + min(v39, 1.0) * 2.0)
        * (1.0 + min(v40, 1.0) * 4.0)
        * (1.0 + min(v41, 1.0) * 9.0)
        * (1.0 + min(v42, 1.0) * 19.0)
        * (1.0 + min(v43, 1.0) * 99.0)
    )
    bar_out = max(1.0, _num(stats, "bar_output_multi", 1.0))
    bars_per_ore = (y69 * bar_out) / v36
    buf = max(1.0, float(safety_buffer or 1.0))
    return (need / max(bars_per_ore, 1e-12)) * buf


def calc_best_vein(stats: dict, vein_name: str, *,
                   morph_chance: float = 0.0,
                   golden_chance: float = 0.0,
                   show_w4: bool = False,
                   data_path: str = BEST_FLOOR_DATA_PATH) -> FarmRecommendation:
    """按 V3.4.6 Best Veins 完整公式计算指定矿脉的最佳楼层与是否启用 Void 无人机。"""
    data = load_best_floor_data(data_path)
    vein = data["veins_by_name"].get(vein_name)
    if vein is None:
        return FarmRecommendation(
            kind="vein", name=vein_name, unlocked=False, best_floor=None,
            use_void=False, recommended_bomb="Veinmorpher (G)", top5=(),
            warning="未知矿脉：%s" % vein_name,
        )
    floors = data["floors"]
    base_speed, w3_fast, w4_mod, worlds = _base_game_speed(stats, floors)
    world_cap = data["world_floor_caps"][worlds]
    if int(vein["first_floor"]) > world_cap:
        return FarmRecommendation(
            kind="vein", name=vein_name, unlocked=False, best_floor=None,
            use_void=False, recommended_bomb="Veinmorpher (G)", top5=(),
            warning="%s 位于 World %d（当前已解锁 World %d）" % (vein_name, vein["world"], worlds),
        )
    vein_res = int(_num(stats, "vein_researched_array", 0))
    if int(vein["index"]) > vein_res:
        return FarmRecommendation(
            kind="vein", name=vein_name, unlocked=False, best_floor=None,
            use_void=False, recommended_bomb="Veinmorpher (G)", top5=(),
            warning="%s 尚未在研究中解锁（已研究 %d 种）" % (vein_name, vein_res),
        )

    v5 = _num(stats, "vein_spawn_rate_multi", 1.0)
    v6 = _num(stats, "vein_income_multi", 1.0)
    v7 = _pct(stats, "golden_vein_chance")
    v8 = _num(stats, "golden_vein_multi", 1.0)
    v9 = _pct(stats, "rainbow_vein_chance")
    v10 = _num(stats, "rainbow_vein_multi", 1.0)
    v11 = _pct(stats, "gleaming_vein_chance")
    v12 = _num(stats, "gleaming_vein_multi", 1.0)
    v13 = _num(stats, "ores_per_screen", 10.0)
    v14 = _pct(stats, "void_portal_chance")
    void_fueled = bool(stats.get("is_drone_void_equipped_and_fueled", False))
    v15 = 0.0 if v14 == 0.0 else (1.0 if not void_fueled else _num(stats, "void_portal_multi", 0.0))
    v16 = _pct(stats, "golden_void_portal_chance")
    v17 = _num(stats, "golden_void_portal_multi", 1.0)
    v18 = _pct(stats, "rainbow_void_portal_chance")
    v19 = _num(stats, "rainbow_void_portal_multi", 1.0)
    v20 = _pct(stats, "galactic_void_portal_chance")
    v21 = _num(stats, "galactic_void_portal_multi", 1.0)
    v22 = _num(stats, "void_portal_base_multi", 1.0)

    aa12 = v14 * v16 * v18 * v20
    aa10 = v14 * v16 * v18 - aa12
    aa8 = v14 * v16 - (aa10 + aa12)
    aa6 = v14 - (aa8 + aa10 + aa12)
    ab6 = v15 * v22
    ab8 = ab6 * v17
    ab10 = ab8 * v19
    ab12 = ab10 * v21
    ab14 = (1.0 - v14) + aa6 * ab6 + aa8 * ab8 + aa10 * ab10 + aa12 * ab12
    v67 = 0.0 if v14 == 0.0 else (aa6 * ab6 + aa8 * ab8 + aa10 * ab10 + aa12 * ab12) / v14
    v98 = v14 if v14 < 1.0 else _raw_pct(stats, "void_portal_chance")

    vein_2x = int(_num(stats, "vein_2x_spawn_array", 0))
    has_2x = int(vein["index"]) <= vein_2x
    mc = max(0.0, min(1.0, float(morph_chance or 0.0)))
    gc = max(0.0, min(1.0, float(golden_chance or 0.0)))
    v61 = mc * v13 + (1.0 - mc) * min(v13, v5 * (2.0 if has_2x else 1.0) / float(vein["rarity"]))
    v62 = (
        gc * v8 * (1.0 + v7 * v9 * (v10 - 1.0))
        + (1.0 - gc) * ((1.0 - v7) + v7 * (1.0 - v9) * v8 + v7 * v9 * v8 * v10)
    ) * ((1.0 - v11) + v11 * v12)

    cap = min(world_cap, 132 if (show_w4 or int(vein["world"]) == 4) else 102)
    first_ore = int(vein["first_ore"])
    last_ore = int(vein["last_ore"])
    am = {}
    for oi in range(1, len(data["ores"]) + 1):
        if oi < first_ore:
            am[oi] = 0.0
        elif oi >= last_ore:
            am[oi] = (last_ore - first_ore + 1) / oi
        else:
            am[oi] = (oi - first_ore + 1) / oi

    with_void = []
    no_void = []
    for fl in floors:
        f = fl["floor"]
        if f > cap:
            continue
        ae = (fl["portal_x"] if v14 <= 0.0
              else (1.0 / v14 if fl["portal_x"] * v98 >= 1.0 else fl["portal_x"] * v98 / v14))
        w_speed = ((1.0 if w3_fast else 0.7) if fl["world"] == 3
                   else ((1.0 - w4_mod) if fl["world"] == 4 else 1.0))
        af = 2880.0 * base_speed * fl["speed_x"] * w_speed
        ag = 1.0 if int(vein["first_floor"]) <= f <= int(vein["last_floor"]) else 0.0
        ah = 0.0 if v13 == 0.0 else (am[fl["ore_a"]] * fl["share_a"] + am[fl["ore_b"]] * fl["share_b"])
        vph_nv = v61 * ag * af * v6 * v62
        vph_wv = v61 * ((1.0 - v14 * ae) * ag + v14 * ae * ah * v67) * af * v6 * v62
        if vph_nv > 0.0:
            no_void.append((f, vph_nv))
        if vph_wv > 0.0:
            with_void.append((f, vph_wv))

    aa17 = max((x[1] for x in with_void), default=0.0)
    aa18 = max((x[1] for x in no_void), default=0.0)
    owned_arr = stats.get("drones_suit_owned_array") or []
    void_owned = bool(owned_arr[7]) if isinstance(owned_arr, list) and len(owned_arr) > 7 else False
    use_void = (False if aa18 >= aa17 else True) if v14 > 0.0 else void_owned

    chosen = sorted(with_void if use_void else no_void, key=lambda x: (-x[1], x[0]))
    aa19 = v61 * 2880.0 * base_speed * v6 * v62
    aa20 = (aa19 * (ab14 if use_void else 1.0)) or 1.0
    best_floor = chosen[0][0] if chosen else None
    top1_vph = chosen[0][1] if chosen else 0.0
    top5 = tuple((f, val / aa20) for f, val in chosen[:5])
    return FarmRecommendation(
        kind="vein", name=vein_name, unlocked=best_floor is not None,
        best_floor=best_floor, use_void=use_void,
        recommended_bomb="Veinmorpher (G)", top5=top5,
        veins_per_hour=top1_vph,
    )


def recommend_for_target(stats: dict, kind: str, name: str, *,
                         show_w4: bool = False,
                         morph_chance: float = 0.0,
                         golden_chance: float = 0.0,
                         data_path: str = BEST_FLOOR_DATA_PATH) -> FarmRecommendation:
    """统一入口：按 kind ('ore' | 'vein') 分发到 Best Ore / Best Veins。"""
    if str(kind).lower() == "vein":
        return calc_best_vein(stats, name, morph_chance=morph_chance,
                              golden_chance=golden_chance, show_w4=show_w4,
                              data_path=data_path)
    return calc_best_ore(stats, name, show_w4=show_w4, data_path=data_path)
