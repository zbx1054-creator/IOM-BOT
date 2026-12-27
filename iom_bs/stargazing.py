# -*- coding: utf-8 -*-
"""自动观星（Stargazing）纯算法层：Wiki 成本与 5 组楼层表抓取解析、精确升级公式、技能判定与选星规划。

不依赖 UI / ADB，供引擎脚本与参数窗实时预览共用。
"""

from __future__ import annotations

import json
import math
import os
import re
import time
from dataclasses import dataclass

from .config import STARGAZING_CACHE_PATH, STARGAZING_DATA_PATH
from .game_json import parse_game_number
from .statues import STAR_INDEX, STAR_NAMES

STARGAZING_WIKI_API_URL = (
    "https://shminer.miraheze.org/w/api.php"
    "?action=parse&page=Stargazing&prop=wikitext&format=json&formatversion=2"
)
STARGAZING_WIKI_TIMEOUT = 18.0
STARGAZING_SCHEMA_VERSION = 1

# Game JSON skill_tree_nodes_array 中 Ctrl+F 'Stars' 的实证索引（对齐社区计算器 IOM.CTRL_F_NODE = 38）
CTRL_F_SKILL_INDEX = 38
CTRL_S_MIN_OBELISK_LEVEL = 55
ROTATION_KEYS = ("A", "B", "C", "D", "E")

# 16 项普通升级顺序（与 Game JSON stars_regular_upgrades_array[0..15] 1:1 对应）
REGULAR_UPGRADE_NAMES = (
    "Upgrade Telescope",
    "Auto-Catch Stars",
    "Star Spawn Rate",
    "Double Star Chance",
    "Super Star Spawn Rate",
    "Star Supernova Chance",
    "Super Star 10x Chance",
    "Star Supergiant Chance",
    "Capper Upper",
    "Super Star Supergiant Chance",
    "All Star Multiplier",
    "Super Star Radiant Chance",
    "Star Radiant Multi",
    "Novagiant Combo Multi",
    "Super Star Radiant Multi",
    "All Supergiant Multi",
)

# 22 项超新星升级顺序（与 Game JSON stars_super_star_upgrades_array[0..21] 1:1 对应）
SUPER_STAR_UPGRADE_NAMES = (
    "Rainbow Vein Chance",
    "Double Contract Points",
    "Experience Gain",
    "Item Duration",
    "Base Game Speed",
    "Star Level Caps",
    "Aries, Gemini, Cancer Cap",
    "Virgo, Aqua, Ophi Cap",
    "Supergiant Star Multiplier",
    "Golden Ore Multiplier",
    "Banked Freebies & Lootbugs",
    "Elixir & Void Grade Cap",
    "Unlock The Black Hole",
    "Lootbug Loot Multiplier",
    "Novagiant Combo Multiplier",
    "Fish Income Multiplier",
    "Galactic Floor Chance",
    "Golden Ore Chance",
    "Star Radiant Chance",
    "Galactic Portal Multi",
    "Arcanist Mana Regen",
    "Unlock Spell: Blue Giant",
)


def _normalize_cost_type(raw: str) -> str:
    """规范化 Wiki 消耗品名称，使 Deepsea Vein 与 best_floor_data.json 对齐。"""
    s = " ".join(str(raw or "").strip().split())
    if s.lower() == "deepsea vein":
        return "Deep Sea Vein"
    if s.lower() in ("super star", "super stars"):
        return "Super Star"
    return s


@dataclass(frozen=True)
class StargazingProgress:
    """从 Game JSON 解析出的完整观星进度与技能解锁状态。"""
    telescope_level: int
    star_levels: dict             # {star_name: int}
    regular_levels: tuple         # 长度 16
    super_star_levels: tuple      # 长度 22
    has_ctrl_f: bool
    may_have_ctrl_s: bool         # obelisk_level >= 55（最终结合 Wish 按钮确认）
    obelisk_level: int
    black_hole_level: int


# ---------------------------------------------------------------- Wiki 抓取与解析


def fetch_stargazing_wikitext(timeout: float = STARGAZING_WIKI_TIMEOUT) -> str:
    """请求 MediaWiki API 拉取 Stargazing 页完整 wikitext。"""
    from curl_cffi import requests

    resp = requests.get(STARGAZING_WIKI_API_URL, impersonate="chrome", timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError("Wiki 返回 HTTP %d" % resp.status_code)
    data = resp.json()
    wikitext = ((data.get("parse") or {}).get("wikitext") or "")
    if not wikitext.strip():
        raise RuntimeError("Wiki Stargazing wikitext 为空")
    return wikitext


def _parse_kv_map(raw: str, *, value_is_num: bool = True) -> dict[str, float | str]:
    out: dict[str, float | str] = {}
    for part in str(raw or "").split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        v = v.strip()
        if not k or not v:
            continue
        if value_is_num:
            num = parse_game_number(v)
            if num is not None:
                out[k] = float(num)
        else:
            out[k] = _normalize_cost_type(v)
    return out


def _parse_cost_table_call(body: str) -> dict:
    """解析单个 {{CostTable|...}} 调用参数，输出可离线重算的标准化结构。"""
    # 把模板内的 {{=}} 暂替避免干扰 key=value 拆分
    cleaned = str(body or "").replace("{{=}}", "__EQ__")
    parts = [p.strip() for p in cleaned.split("|")]
    pos_args: list[str] = []
    kw_args: dict[str, str] = {}
    for p in parts:
        if "=" in p and not p.startswith("class__EQ__"):
            k, v = p.split("=", 1)
            kw_args[k.strip()] = v.replace("__EQ__", "=").strip()
        else:
            pos_args.append(p.replace("__EQ__", "="))

    # 位置参数规范：0=name, 1=max_level, 2=scaling, 3=class, 4=mode, 5=base_cost, 6=cost_type
    name = pos_args[0] if len(pos_args) > 0 else ""
    max_level = int(float(pos_args[1])) if len(pos_args) > 1 and pos_args[1] else 1
    scaling = float(pos_args[2]) if len(pos_args) > 2 and pos_args[2] else 1.0
    mode = (pos_args[4].lower() if len(pos_args) > 4 and pos_args[4] else "exponential")
    base_cost = float(parse_game_number(pos_args[5]) or 0.0) if len(pos_args) > 5 else 0.0
    cost_type = _normalize_cost_type(pos_args[6]) if len(pos_args) > 6 else ""

    return {
        "wiki_name": name,
        "max_level": max_level,
        "scaling": scaling,
        "mode": mode,
        "base_cost": base_cost,
        "cost_type": cost_type,
        "starting_level_offset": int(kw_args.get("startingLevelOffset", "0") or "0"),
        "rounding": str(kw_args.get("rounding", "round") or "round").lower(),
        "formula": str(kw_args.get("formula", "") or ""),
        "override_level": _parse_kv_map(kw_args.get("overrideLevel", ""), value_is_num=True),
        "override_scaling": _parse_kv_map(kw_args.get("overrideScaling", ""), value_is_num=True),
        "override_cost_type": _parse_kv_map(kw_args.get("overrideCostType", ""), value_is_num=False),
    }


def _extract_section(wikitext: str, heading: str) -> str:
    pat = r"(?m)^" + re.escape(heading) + r"\s*$(.*?)(?=^==|\Z)"
    m = re.search(pat, wikitext, flags=re.S)
    return m.group(1) if m else ""


def _parse_star_floors(wikitext: str) -> dict[str, dict[str, dict]]:
    """解析 ==Star Floors & Star Wish== 下的 23 颗星 × Set A~E 楼层与减益标签。"""
    sec = _extract_section(wikitext, "==Star Floors & Star Wish==")
    if not sec:
        return {}
    out: dict[str, dict[str, dict]] = {}
    for block in re.split(r"(?m)^\|-\s*$", sec):
        lines = [
            ln.strip() for ln in block.splitlines()
            if ln.strip().startswith("|") and not ln.strip().startswith("|}")
        ]
        if not lines:
            continue
        cells: list[str] = []
        for ln in lines:
            for part in re.split(r"\|\|", ln.lstrip("|")):
                cells.append(part.strip())
        if len(cells) < 7:
            continue
        star_name = cells[1].strip()
        if star_name not in STAR_INDEX:
            continue
        rot_map: dict[str, dict] = {}
        for idx, rot in enumerate(ROTATION_KEYS):
            cell = cells[2 + idx]
            fm = re.search(r"\b(\d{1,3})\b", cell)
            if not fm:
                continue
            floor_num = int(fm.group(1))
            low = cell.lower()
            rot_map[rot] = {
                "floor": floor_num,
                "reduced_game_speed": ("reducedgamespeed" in low or "reduced game speed" in low),
                "reduced_bomb_recharge": ("reducedbombrecharge" in low or "reduced bomb recharge" in low),
            }
        if len(rot_map) == 5:
            out[star_name] = rot_map
    return out


def _parse_upgrade_meta_tables(wikitext: str) -> tuple[list[dict], list[dict]]:
    """提取 16 项普通升级与 22 项超新星升级的望远镜解锁等级与前置要求。"""
    reg_sec = _extract_section(wikitext, "==Upgrades==")
    reg_meta: list[dict] = []
    for block in re.split(r"(?m)^\|-\s*$", reg_sec):
        if "Upgrade\"></div>" not in block:
            continue
        lines = [ln.strip().lstrip("|").strip() for ln in block.splitlines() if ln.strip().startswith("|")]
        if len(lines) >= 5:
            tm = re.search(r"\b(\d+)\b", lines[4])
            reg_meta.append({"telescope_req": int(tm.group(1)) if tm else 0})

    ss_sec = _extract_section(wikitext, "===Super Stars Upgrades===")
    ss_meta: list[dict] = []
    for block in re.split(r"(?m)^\|-\s*$", ss_sec):
        if "SSUpgrade" not in block and "UnlockBlackHole" not in block:
            continue
        cells = []
        for ln in block.splitlines():
            s = ln.strip()
            if s.startswith("|") and not s.startswith("|}"):
                for p in re.split(r"\|\|", s.lstrip("|")):
                    cells.append(p.strip())
        if len(cells) >= 5:
            tm = re.search(r"\b(\d+)\b", cells[3])
            um = re.search(r"\b(\d+)\b", cells[4])
            ss_meta.append({
                "telescope_req": int(tm.group(1)) if tm else 0,
                "prev_unlock_level": int(um.group(1)) if um else 0,
            })
    return reg_meta, ss_meta


def _parse_black_hole(wikitext: str) -> list[dict]:
    """解析 ==Black Hole== 30 级奖励与区间表（供未来黑洞模块展示与预估）。"""
    sec = _extract_section(wikitext, "==Black Hole==")
    rows: list[dict] = []
    for block in re.split(r"(?m)^\|-.*$", sec):
        cells = []
        for ln in block.splitlines():
            s = ln.strip()
            if s.startswith("|") and not s.startswith("|}"):
                for p in re.split(r"\|\|", s.lstrip("|")):
                    cells.append(p.strip())
        if len(cells) < 6 or not re.fullmatch(r"\d+", cells[0]):
            continue
        lv = int(cells[0])
        bonus = re.sub(r"<br\s*/?>", " ", cells[2])
        bonus = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", bonus)
        bonus = re.sub(r"\[\[([^\]]*)\]\]", r"\1", bonus)
        bonus = " ".join(bonus.split()).strip()
        rows.append({"level": lv, "bonus": bonus})
    rows.sort(key=lambda r: r["level"])
    return rows


def parse_stargazing_wikitext(wikitext: str) -> dict:
    """完整解析 Wiki Stargazing 页，返回结构化字典（含 23 星、16 普通升级、22 超新星升级、5 组楼层、30 级黑洞）。"""
    text = str(wikitext or "")
    star_sec = _extract_section(text, "===Star Costs===")
    upg_sec = _extract_section(text, "===Upgrade Costs===")
    ss_sec = _extract_section(text, "===Super Stars Upgrade Costs===")

    raw_stars = [_parse_cost_table_call(m) for m in re.findall(r"\{\{CostTable\|([^\n]+)\}\}", star_sec)]
    raw_upgs = [_parse_cost_table_call(m) for m in re.findall(r"\{\{CostTable\|([^\n]+)\}\}", upg_sec)]
    raw_ss = [_parse_cost_table_call(m) for m in re.findall(r"\{\{CostTable\|([^\n]+)\}\}", ss_sec)]

    if len(raw_stars) < 20 or len(raw_upgs) < 16 or len(raw_ss) < 20:
        raise ValueError(
            "Wiki Stargazing 解析项数异常（stars=%d, upg=%d, ss=%d）"
            % (len(raw_stars), len(raw_upgs), len(raw_ss))
        )

    reg_meta, ss_meta = _parse_upgrade_meta_tables(text)
    stars_list = []
    for idx, entry in enumerate(raw_stars):
        entry["index"] = idx
        entry["name"] = STAR_NAMES[idx] if idx < len(STAR_NAMES) else entry["wiki_name"]
        stars_list.append(entry)

    reg_list = []
    for idx, entry in enumerate(raw_upgs):
        entry["index"] = idx
        entry["name"] = (REGULAR_UPGRADE_NAMES[idx]
                         if idx < len(REGULAR_UPGRADE_NAMES) else entry["wiki_name"])
        meta = reg_meta[idx] if idx < len(reg_meta) else {}
        entry["telescope_req"] = int(meta.get("telescope_req", 0))
        reg_list.append(entry)

    ss_list = []
    for idx, entry in enumerate(raw_ss):
        entry["index"] = idx
        entry["name"] = (SUPER_STAR_UPGRADE_NAMES[idx]
                         if idx < len(SUPER_STAR_UPGRADE_NAMES) else entry["wiki_name"])
        meta = ss_meta[idx] if idx < len(ss_meta) else {}
        entry["telescope_req"] = int(meta.get("telescope_req", 0))
        entry["prev_unlock_level"] = int(meta.get("prev_unlock_level", 0))
        ss_list.append(entry)

    floors = _parse_star_floors(text)
    if len(floors) < 20:
        raise ValueError("Wiki Star Floors 解析数量不足（仅 %d 颗）" % len(floors))

    return {
        "schema_version": STARGAZING_SCHEMA_VERSION,
        "source": "shminer.miraheze.org/wiki/Stargazing",
        "fetched_at": time.time(),
        "stars": stars_list,
        "regular_upgrades": reg_list,
        "super_star_upgrades": ss_list,
        "star_floors": floors,
        "black_hole": _parse_black_hole(text),
    }


def save_stargazing_cache(data: dict, path: str = STARGAZING_CACHE_PATH) -> bool:
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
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


def refresh_wiki_stargazing_data(cache_path: str = STARGAZING_CACHE_PATH, *,
                                 timeout: float = STARGAZING_WIKI_TIMEOUT) -> dict:
    wt = fetch_stargazing_wikitext(timeout=timeout)
    parsed = parse_stargazing_wikitext(wt)
    save_stargazing_cache(parsed, cache_path)
    return parsed


def _valid_sg_data(raw) -> bool:
    return (isinstance(raw, dict)
            and isinstance(raw.get("stars"), list) and len(raw["stars"]) >= 20
            and isinstance(raw.get("star_floors"), dict) and len(raw["star_floors"]) >= 20)


def load_stargazing_data(cache_path: str = STARGAZING_CACHE_PATH,
                         baseline_path: str = STARGAZING_DATA_PATH) -> tuple[dict, str]:
    """加载观星数据：优先本地 Wiki 缓存，失败回退内置基线。"""
    for label, path in (("cache", cache_path), ("baseline", baseline_path)):
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            continue
        if _valid_sg_data(raw):
            return raw, label
    return {"schema_version": STARGAZING_SCHEMA_VERSION, "stars": [],
            "regular_upgrades": [], "super_star_upgrades": [], "star_floors": {}}, "empty"


def should_refresh_stargazing_wiki(refresh_hours: int,
                                   cache_path: str = STARGAZING_CACHE_PATH) -> bool:
    if not cache_path or not os.path.isfile(cache_path):
        return True
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not _valid_sg_data(raw):
            return True
        fetched_at = float(raw.get("fetched_at") or 0.0)
    except (OSError, ValueError, TypeError):
        return True
    return (time.time() - fetched_at) >= max(1, int(refresh_hours or 24)) * 3600.0


# ---------------------------------------------------------------- 精确 CostTable 成本计算


def _apply_rounding(val: float, mode: str) -> float:
    if mode == "floor":
        return float(math.floor(val))
    return float(math.floor(val + 0.5))


def eval_cost_table_level(entry: dict, target_level: int) -> tuple[str, float] | None:
    """计算 CostTable 升到 target_level（1-based；星星因 offset=1 从 2 起）的单级消耗 (cost_type, amount)。"""
    lv = int(target_level)
    max_lv = int(entry.get("max_level", 1) or 1)
    offset = int(entry.get("starting_level_offset", 0) or 0)
    first_buy_lv = 1 + offset
    if lv < first_buy_lv or lv > max_lv:
        return None

    ov_lv = {int(k): float(v) for k, v in (entry.get("override_level") or {}).items()}
    ov_sc = {int(k): float(v) for k, v in (entry.get("override_scaling") or {}).items()}
    ov_ct = {int(k): str(v) for k, v in (entry.get("override_cost_type") or {}).items()}
    cost_type = ov_ct.get(lv) or str(entry.get("cost_type") or "")
    rounding = str(entry.get("rounding") or "round").lower()
    mode = str(entry.get("mode") or "exponential").lower()
    base_cost = float(entry.get("base_cost") or 0.0)
    base_sc = float(entry.get("scaling") or 1.0)

    if mode == "formula":
        n = lv - first_buy_lv
        if lv in ov_lv:
            amt = ov_lv[lv]
        else:
            # Wiki 后期 Super Star 公式：baseCost * (costScaling + n * 0.01) ^ n
            amt = base_cost * ((base_sc + n * 0.01) ** n)
        return cost_type, _apply_rounding(amt, rounding)

    # exponential 递推（完全对齐 Wiki {{CostTable}} 语义）
    cur_cost = base_cost
    cur_sc = base_sc
    for step in range(first_buy_lv, lv + 1):
        if step in ov_sc:
            cur_sc = ov_sc[step]
        if step == first_buy_lv:
            cur_cost = ov_lv.get(step, base_cost)
        elif step in ov_lv:
            cur_cost = ov_lv[step]
        else:
            cur_cost = cur_cost * cur_sc
    return cost_type, _apply_rounding(cur_cost, rounding)


def star_entry_by_name(star_name: str, data: dict) -> dict | None:
    for item in data.get("stars") or []:
        if item.get("name") == star_name:
            return item
    return None


def star_upgrade_cost(star_name: str, to_level: int, data: dict) -> float | None:
    entry = star_entry_by_name(star_name, data)
    if entry is None:
        return None
    res = eval_cost_table_level(entry, to_level)
    return res[1] if res is not None else None


def star_total_cost(star_name: str, cur_level: int, target_level: int, data: dict) -> float:
    """计算某颗星从 cur_level 升到 target_level 所需累计星星数。"""
    entry = star_entry_by_name(star_name, data)
    if entry is None:
        return 0.0
    start = max(2, int(cur_level) + 1)
    end = min(int(entry.get("max_level", 1) or 1), int(target_level))
    total = 0.0
    for lv in range(start, end + 1):
        res = eval_cost_table_level(entry, lv)
        if res is not None:
            total += res[1]
    return total


# ---------------------------------------------------------------- Game JSON 进度与技能判定


def read_stargazing_progress(stats: dict) -> StargazingProgress:
    """从 Game JSON stats 提取全部观星等级、Ctrl+F / Ctrl+S 与黑洞等级。"""
    st = stats if isinstance(stats, dict) else {}
    raw_stars = st.get("stars_star_level_array") or []
    star_levels = {}
    for idx, nm in enumerate(STAR_NAMES):
        try:
            lv = int(round(float(raw_stars[idx]))) if idx < len(raw_stars) else 0
        except (TypeError, ValueError):
            lv = 0
        star_levels[nm] = max(0, lv)

    raw_reg = st.get("stars_regular_upgrades_array") or []
    reg_levels = tuple(
        max(0, int(round(float(raw_reg[i])))) if i < len(raw_reg) else 0
        for i in range(len(REGULAR_UPGRADE_NAMES))
    )

    raw_ss = st.get("stars_super_star_upgrades_array") or []
    ss_levels = tuple(
        max(0, int(round(float(raw_ss[i])))) if i < len(raw_ss) else 0
        for i in range(len(SUPER_STAR_UPGRADE_NAMES))
    )

    skills = st.get("skill_tree_nodes_array") or []
    has_ctrl_f = (
        isinstance(skills, list)
        and len(skills) > CTRL_F_SKILL_INDEX
        and float(skills[CTRL_F_SKILL_INDEX] or 0.0) >= 1.0
    )
    ob_lv = int(round(float(st.get("obelisk_level", 0.0) or 0.0)))
    bh_lv = int(round(float(st.get("black_hole_level", 0.0) or 0.0)))

    return StargazingProgress(
        telescope_level=reg_levels[0] if reg_levels else 0,
        star_levels=star_levels,
        regular_levels=reg_levels,
        super_star_levels=ss_levels,
        has_ctrl_f=has_ctrl_f,
        may_have_ctrl_s=(ob_lv >= CTRL_S_MIN_OBELISK_LEVEL),
        obelisk_level=ob_lv,
        black_hole_level=bh_lv,
    )


def regular_upgrade_cap(idx: int, progress: StargazingProgress, entry: dict) -> int:
    """计算某项普通升级在当前账号条件下的可升上限（含望远镜解锁与 Capper Upper）。"""
    t_req = int(entry.get("telescope_req", 0) or 0)
    if t_req > 0 and progress.telescope_level < t_req:
        return 0
    max_lv = int(entry.get("max_level", 1) or 1)
    # 索引 4..7（Super Star Spawn / Supernova / 10x / Supergiant）基础上限 20，Capper Upper（idx=8）每级 +1
    if 4 <= idx <= 7:
        capper = progress.regular_levels[8] if len(progress.regular_levels) > 8 else 0
        return min(max_lv, 20 + capper)
    return max_lv


def super_star_upgrade_unlocked(idx: int, progress: StargazingProgress, entry: dict) -> bool:
    t_req = int(entry.get("telescope_req", 0) or 0)
    if t_req > 0 and progress.telescope_level < t_req:
        return False
    prev_req = int(entry.get("prev_unlock_level", 0) or 0)
    if prev_req > 0 and idx > 0:
        prev_lv = progress.super_star_levels[idx - 1]
        if prev_lv < prev_req:
            return False
    return True


# ---------------------------------------------------------------- 楼层轮换反推与选星规划


def detect_rotation_from_floor(star_name: str, floor: int, data: dict) -> str | None:
    """由某颗星当前 Sighting 楼层反推本轮处于 Set A~E 哪一组（Aries 5 组楼层互异，一次唯一命中）。"""
    rot_map = ((data.get("star_floors") or {}).get(star_name) or {})
    matches = [rot for rot, info in rot_map.items() if int(info.get("floor", -1)) == int(floor)]
    return matches[0] if len(matches) == 1 else None


def floor_has_selected_debuff(star_name: str, rotation: str,
                              skip_game_speed: bool, skip_bomb_slow: bool,
                              data: dict) -> tuple[bool, int | None, str]:
    """检查指定星星在指定轮换 Set 下的楼层是否命中用户勾选的减益。"""
    info = (((data.get("star_floors") or {}).get(star_name) or {}).get(rotation))
    if not info:
        return False, None, ""
    fl = int(info.get("floor", 0))
    reasons = []
    if skip_game_speed and bool(info.get("reduced_game_speed", False)):
        reasons.append("游戏减速")
    if skip_bomb_slow and bool(info.get("reduced_bomb_recharge", False)):
        reasons.append("炸弹减速")
    return bool(reasons), fl, "、".join(reasons)


def pick_star_for_ctrl_f(candidate_names: list[str], rotation: str | None,
                         skip_game_speed: bool, skip_bomb_slow: bool,
                         data: dict) -> tuple[str | None, list[str], bool, str]:
    """Ctrl+F 选星：跳过命中减益的星（记入 suspended），若全命中则回退队首。

    返回 (选中星名, 被挂起星名列表, 是否因全中减益而回退队首, 备注)。
    """
    if not candidate_names:
        return None, [], False, ""
    if not rotation or (not skip_game_speed and not skip_bomb_slow):
        return candidate_names[0], [], False, ""

    suspended: list[str] = []
    for nm in candidate_names:
        bad, fl, reason = floor_has_selected_debuff(
            nm, rotation, skip_game_speed, skip_bomb_slow, data)
        if not bad:
            note = ("楼层 %d（Set %s）无减益" % (fl, rotation)) if fl else ("Set %s" % rotation)
            return nm, suspended, False, note
        suspended.append(nm)

    # 全部候选都命中减益 → 按确认策略不空等，照常刷队首并记录提示
    first = candidate_names[0]
    _bad, fl, reason = floor_has_selected_debuff(
        first, rotation, skip_game_speed, skip_bomb_slow, data)
    return first, [], True, ("全队列均命中减益，照常刷队首 %s（第 %s 层含%s）"
                             % (first, fl or "?", reason))


def pick_best_rotation_for_ctrl_s(star_name: str, skip_game_speed: bool,
                                  skip_bomb_slow: bool, data: dict) -> tuple[str | None, int | None, bool]:
    """Ctrl+S（Wish）：为目标星挑选一个不含所选减益的最优 Set A~E。

    返回 (推荐 Set 字母, 对应楼层, 是否无减益)。
    """
    rot_map = ((data.get("star_floors") or {}).get(star_name) or {})
    if not rot_map:
        return None, None, False
    for rot in ROTATION_KEYS:
        info = rot_map.get(rot)
        if not info:
            continue
        bad, fl, _reason = floor_has_selected_debuff(
            star_name, rot, skip_game_speed, skip_bomb_slow, data)
        if not bad:
            return rot, fl, True
    # 极端情况全部带减益，选 A
    info_a = rot_map.get("A") or {}
    return "A", int(info_a.get("floor", 0) or 0) or None, False


def plan_upgrades_to_buy(mode: str, queue: list[dict], cheapest_list: list[str],
                         entries: list[dict], cur_levels: tuple[int, ...],
                         cap_fn, holdings: dict[str, float], *,
                         max_buys_per_item: int = 20) -> tuple[list[tuple[str, int]], tuple[str, str, float] | None]:
    """统一规划普通升级 / 超新星升级的可买列表与首个资源缺口。

    返回:
    - buys: [(upgrade_name, buy_count), ...]（当前库存可直接购买）
    - first_missing: (upgrade_name, cost_type, missing_amount) 或 None（供可选联动刷 Vein）
    """
    by_name = {e["name"]: e for e in entries}
    sim_levels = list(cur_levels)
    sim_hold = {k: float(v) for k, v in (holdings or {}).items() if v is not None}
    buys_map: dict[str, int] = {}
    order_names: list[str] = []
    first_missing: tuple[str, str, float] | None = None

    if mode == "queue":
        for item in queue or []:
            nm = str(item.get("name") or "")
            entry = by_name.get(nm)
            if entry is None:
                continue
            idx = int(entry["index"])
            cap = int(cap_fn(idx, entry))
            goal = min(cap, int(item.get("target_level", cap) or cap))
            while sim_levels[idx] < goal and buys_map.get(nm, 0) < max_buys_per_item:
                next_lv = sim_levels[idx] + 1
                res = eval_cost_table_level(entry, next_lv)
                if res is None:
                    break
                ctype, amt = res
                have = sim_hold.get(ctype)
                if have is None or have < amt:
                    if first_missing is None and have is not None:
                        first_missing = (nm, ctype, amt - have)
                    return [(n, buys_map[n]) for n in order_names], first_missing
                sim_hold[ctype] = have - amt
                sim_levels[idx] = next_lv
                if nm not in buys_map:
                    order_names.append(nm)
                buys_map[nm] = buys_map.get(nm, 0) + 1
        return [(n, buys_map[n]) for n in order_names], first_missing

    # cheapest 模式：每次在勾选列表中找下一级成本最低的一项，买不起则看其余便宜项或记录缺口
    selected = [nm for nm in (cheapest_list or []) if nm in by_name]
    total_steps = 0
    while selected and total_steps < max_buys_per_item * 4:
        cands = []
        for nm in selected:
            entry = by_name[nm]
            idx = int(entry["index"])
            cap = int(cap_fn(idx, entry))
            if sim_levels[idx] >= cap or buys_map.get(nm, 0) >= max_buys_per_item:
                continue
            res = eval_cost_table_level(entry, sim_levels[idx] + 1)
            if res is None:
                continue
            ctype, amt = res
            cands.append((amt, idx, nm, ctype))
        if not cands:
            break
        cands.sort(key=lambda x: (x[0], x[1]))
        bought_any = False
        for amt, idx, nm, ctype in cands:
            have = sim_hold.get(ctype)
            if have is not None and have >= amt:
                sim_hold[ctype] = have - amt
                sim_levels[idx] += 1
                if nm not in buys_map:
                    order_names.append(nm)
                buys_map[nm] = buys_map.get(nm, 0) + 1
                total_steps += 1
                bought_any = True
                break
            elif first_missing is None and have is not None:
                first_missing = (nm, ctype, amt - have)
        if not bought_any:
            break
    return [(n, buys_map[n]) for n in order_names], first_missing


def current_rotation_slot(ts: float | None = None) -> tuple[str, int]:
    """返回当前设备时钟所属的 30 分钟轮换槽位标签与槽内分钟数（0..29）。

    星星于 xx:00 和 xx:30 换层；slot_minute >= 1 即对应 xx:01..xx:29 或 xx:31..xx:59。
    """
    lt = time.localtime(time.time() if ts is None else ts)
    half = 0 if lt.tm_min < 30 else 30
    slot = "%04d%02d%02d-%02d:%02d" % (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, half)
    return slot, (lt.tm_min - half)
