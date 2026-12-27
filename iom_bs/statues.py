# -*- coding: utf-8 -*-
"""自动建造雕像（Construct）纯算法层：Wiki 成本抓取与解析、缓存、进度与耗时估算。

不依赖 UI / ADB，供引擎脚本与参数窗预览共同调用。
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass

from .best_floor import recommend_for_target
from .config import (
    STATUE_CACHE_PATH, STATUE_COSTS_DATA_PATH, STATUE_STAGE_LABELS, STATUE_STAGES,
)
from .game_json import parse_game_number

CONSTRUCT_WIKI_API_URL = (
    "https://shminer.miraheze.org/w/api.php"
    "?action=parse&page=Construct&prop=wikitext&format=json&formatversion=2"
)
CONSTRUCT_WIKI_TIMEOUT = 18.0
STATUE_COSTS_SCHEMA_VERSION = 1

# 矿车 Tab 6（Stars）Row 1..23 固定顺序（Row 0 为 Super Stars，见 docs/UI元素表/12-Stargazing.md）
STAR_NAMES = (
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
    "Ophiuchus", "Orion", "Hercules", "Draco", "Cetus", "Phoenix",
    "Eridanus", "Lynx", "Vulpecula", "Corvus", "Hydra",
)
STAR_INDEX = {name: idx for idx, name in enumerate(STAR_NAMES)}

# 游戏 JSON 的三组雕像映射到世界编号与中文名
STATUE_SETS = (
    (1, 1, "World 1 雕像组"),
    (2, 3, "World 3 雕像组"),
    (3, 4, "World 4 雕像组"),
)
_SET_WORLD = {sid: w for sid, w, _ in STATUE_SETS}

STAGE_TO_LEVEL = {"normal": 1, "gilded": 2, "platinized": 3}
LEVEL_TO_STAGE = {1: "normal", 2: "gilded", 3: "platinized"}


@dataclass(frozen=True)
class StatueStep:
    """一次雕像升级步骤（建造 / 镀金 / 白金化第 N 座）。"""
    set_id: int                  # 1=W1, 2=W3, 3=W4
    world: int                   # 1, 3, 4
    stage: str                   # "normal" | "gilded" | "platinized"
    step: int                    # 1..9
    bars: tuple                  # ((ore_name, float_amount, raw_str), ...)
    veins: tuple                 # ((vein_name, float_amount, raw_str), ...)
    stars: tuple                 # ((star_name, float_amount, raw_str), ...)
    gems: int

    @property
    def label(self) -> str:
        st_name = STATUE_STAGE_LABELS.get(self.stage, self.stage).split()[0]
        return "W%d %s #%d" % (self.world, st_name, self.step)


@dataclass(frozen=True)
class StatueSetProgress:
    """单个雕像组在 Game JSON 中的当前完成度。"""
    set_id: int
    world: int
    label: str
    levels: tuple                # 长度 9，值 0..3
    normal_done: int
    gilded_done: int
    platinized_done: int
    max_stage: str               # set1/set2 为 "platinized"，set3 视成本表通常为 "gilded"


# ---------------------------------------------------------------- Wiki 抓取与解析


def fetch_construct_wikitext(timeout: float = CONSTRUCT_WIKI_TIMEOUT) -> str:
    """请求 MediaWiki API 拉取 Construct 页完整 wikitext。"""
    from curl_cffi import requests

    resp = requests.get(CONSTRUCT_WIKI_API_URL, impersonate="chrome", timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError("Wiki 返回 HTTP %d" % resp.status_code)
    data = resp.json()
    wikitext = ((data.get("parse") or {}).get("wikitext") or "")
    if not wikitext.strip():
        raise RuntimeError("Wiki Construct wikitext 为空")
    return wikitext


def _parse_wiki_cost_cell(cell: str) -> tuple[str | None, str | None]:
    """解析单个表格单元格里的 {{Gems|...}} 或 {{ShortNum|val|suf}}{{Sprite|name}}。"""
    gm = re.search(r"\{\{\s*Gems\s*\|\s*([0-9.,]+)\s*\}\}", cell, re.I)
    if gm:
        return gm.group(1).replace(",", ""), "Gems"
    sm = re.search(r"\{\{\s*ShortNum\s*\|\s*([0-9.]+)\s*\|\s*([^}|]+)\s*\}\}", cell, re.I)
    sp = re.search(r"\{\{\s*Sprite\s*\|\s*([^}|]+)", cell, re.I)
    if sm and sp:
        num = sm.group(1).strip()
        suf = sm.group(2).strip()
        val_str = num if suf == "0" else ("%s%s" % (num, suf))
        return val_str, sp.group(1).strip()
    return None, None


def parse_construct_wikitext(wikitext: str) -> dict:
    """解析 Construct 页的 World 1 / World 3 / World 4 雕像成本表。"""
    text = str(wikitext or "")
    headings = (
        ("1", "World 1 Statue Costs"),
        ("2", "World 3 Statue Costs"),
        ("3", "World 4 Statue Costs"),
    )
    sets_out: dict[str, dict[str, list[dict]]] = {}
    total_steps = 0
    for set_key, heading in headings:
        pat = (r"(?m)^===\s*" + re.escape(heading)
               + r"\s*===\s*$(.*?)(?=^===\s*|^==\s*|\Z)")
        m = re.search(pat, text, flags=re.S)
        if not m:
            continue
        sec = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S)
        tabs = re.split(r"(?m)^\s*\|-\|\s*$", sec)
        tiers: dict[str, list[dict]] = {}
        for tab in tabs:
            tm = re.search(
                r"(?:World\s+\d+\s+)?(Normal|Gilded|Platinized|Statue)\s+Statue\s+Cost",
                tab, re.I,
            )
            if tm:
                tier_raw = tm.group(1).lower()
            else:
                tm2 = re.search(
                    r"World\s+\d+\s+(Normal|Gilded|Platinized)?\s*Statue\s+Cost",
                    tab, re.I,
                )
                tier_raw = (tm2.group(1).lower() if (tm2 and tm2.group(1)) else "normal")
            if tier_raw in ("normal", "statue"):
                tier = "normal"
            elif "gild" in tier_raw:
                tier = "gilded"
            else:
                tier = "platinized"

            rows = []
            for block in re.split(r"(?m)^\|-\s*$", tab):
                lines = [
                    ln.strip() for ln in block.splitlines()
                    if ln.strip().startswith("|")
                    and not ln.strip().startswith("|+")
                    and not ln.strip().startswith("|}")
                ]
                if not lines:
                    continue
                cells = []
                for ln in lines:
                    for part in re.split(r"\|\|", ln.lstrip("|")):
                        cells.append(part.strip())
                if not cells or not re.fullmatch(r"[1-9]", cells[0]):
                    continue
                step_num = int(cells[0])
                bars, veins, stars, gems = [], [], [], 0
                for c in cells[1:]:
                    val_str, item_name = _parse_wiki_cost_cell(c)
                    if not val_str or not item_name:
                        continue
                    if item_name == "Gems":
                        gems = int(round(float(val_str)))
                    elif item_name.endswith(" Bar"):
                        bars.append({"name": item_name[:-4].strip(), "amount": val_str})
                    elif item_name.endswith(" Vein"):
                        veins.append({"name": item_name, "amount": val_str})
                    else:
                        stars.append({"name": item_name, "amount": val_str})
                rows.append({
                    "step": step_num,
                    "bars": bars,
                    "veins": veins,
                    "stars": stars,
                    "gems": gems,
                })
            if rows:
                rows.sort(key=lambda r: r["step"])
                tiers[tier] = rows
                total_steps += len(rows)
        if tiers:
            sets_out[set_key] = tiers

    if total_steps < 54:
        raise ValueError("解析雕像成本表步骤数过少（仅 %d 步），可能 Wiki 改版" % total_steps)
    return {
        "schema_version": STATUE_COSTS_SCHEMA_VERSION,
        "source": "shminer.miraheze.org/wiki/Construct#Statues",
        "fetched_at": time.time(),
        "star_names": list(STAR_NAMES),
        "sets": sets_out,
    }


def refresh_wiki_statue_costs(cache_path: str = STATUE_CACHE_PATH, *,
                              timeout: float = CONSTRUCT_WIKI_TIMEOUT) -> dict:
    """在线拉取 Wiki 最新雕像成本并原子写入本地缓存，返回最新成本表。"""
    wikitext = fetch_construct_wikitext(timeout=timeout)
    parsed = parse_construct_wikitext(wikitext)
    save_statue_costs_cache(parsed, cache_path)
    return parsed


def save_statue_costs_cache(data: dict, path: str = STATUE_CACHE_PATH) -> bool:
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


def _validate_costs_dict(raw) -> bool:
    if not isinstance(raw, dict):
        return False
    sets = raw.get("sets")
    if not isinstance(sets, dict) or not sets.get("1"):
        return False
    return True


def load_statue_costs(cache_path: str = STATUE_CACHE_PATH,
                      baseline_path: str = STATUE_COSTS_DATA_PATH) -> tuple[dict, str]:
    """加载雕像成本表：优先使用有效的本地 Wiki 缓存，否则回退内置基线。

    返回 (成本表字典, 来源标签 'cache' | 'baseline')。
    """
    for label, path in (("cache", cache_path), ("baseline", baseline_path)):
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            continue
        if _validate_costs_dict(raw):
            return raw, label
    return {"schema_version": STATUE_COSTS_SCHEMA_VERSION, "sets": {}}, "empty"


def should_refresh_wiki_cache(refresh_hours: int,
                              cache_path: str = STATUE_CACHE_PATH) -> bool:
    """判断本地 Wiki 缓存是否缺失或已超过刷新周期。"""
    if not cache_path or not os.path.isfile(cache_path):
        return True
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not _validate_costs_dict(raw):
            return True
        fetched_at = float(raw.get("fetched_at") or 0.0)
    except (OSError, ValueError, TypeError):
        return True
    interval_sec = max(1, int(refresh_hours or 24)) * 3600.0
    return (time.time() - fetched_at) >= interval_sec


# ---------------------------------------------------------------- 进度读取与步骤规划


def _max_stage_for_set(costs_data: dict, set_id: int) -> str:
    tiers = ((costs_data.get("sets") or {}).get(str(set_id)) or {})
    for st in ("platinized", "gilded", "normal"):
        if tiers.get(st):
            return st
    return "normal"


def read_all_statue_progress(stats: dict, costs_data: dict) -> list[StatueSetProgress]:
    """读取 3 组雕像（W1/W3/W4）在 Game JSON 中的当前完成度。"""
    out = []
    for set_id, world, label in STATUE_SETS:
        levels = []
        for idx in range(9):
            key = "statue_%d_set%d" % (idx, set_id)
            try:
                lv = int(round(float(stats.get(key, 0.0) or 0.0)))
            except (TypeError, ValueError):
                lv = 0
            levels.append(max(0, min(3, lv)))
        lv_t = tuple(levels)
        out.append(StatueSetProgress(
            set_id=set_id,
            world=world,
            label=label,
            levels=lv_t,
            normal_done=sum(1 for x in lv_t if x >= 1),
            gilded_done=sum(1 for x in lv_t if x >= 2),
            platinized_done=sum(1 for x in lv_t if x >= 3),
            max_stage=_max_stage_for_set(costs_data, set_id),
        ))
    return out


def detect_active_statue_set(stats: dict, costs_data: dict) -> StatueSetProgress:
    """按 W1 → W3 → W4 顺序定位当前正在进行的未满级雕像组（全满则返回 W4）。"""
    all_prog = read_all_statue_progress(stats, costs_data)
    worlds_unlocked = int(float(stats.get("worlds_unlocked", 1) or 1))
    for prog in all_prog:
        if prog.world > worlds_unlocked:
            break
        max_lv = STAGE_TO_LEVEL.get(prog.max_stage, 3)
        if any(lv < max_lv for lv in prog.levels):
            return prog
    # 全部已满时返回已解锁的最高组
    eligible = [p for p in all_prog if p.world <= worlds_unlocked]
    return eligible[-1] if eligible else all_prog[0]


def _make_step(set_id: int, stage: str, raw_row: dict) -> StatueStep:
    bars = []
    for item in raw_row.get("bars") or []:
        val = parse_game_number(item.get("amount"))
        if val is not None and val > 0:
            bars.append((str(item["name"]), float(val), str(item["amount"])))
    veins = []
    for item in raw_row.get("veins") or []:
        val = parse_game_number(item.get("amount"))
        if val is not None and val > 0:
            veins.append((str(item["name"]), float(val), str(item["amount"])))
    stars = []
    for item in raw_row.get("stars") or []:
        val = parse_game_number(item.get("amount"))
        if val is not None and val > 0:
            stars.append((str(item["name"]), float(val), str(item["amount"])))
    return StatueStep(
        set_id=set_id,
        world=_SET_WORLD.get(set_id, 1),
        stage=stage,
        step=int(raw_row["step"]),
        bars=tuple(bars),
        veins=tuple(veins),
        stars=tuple(stars),
        gems=int(raw_row.get("gems") or 0),
    )


def plan_remaining_steps(stats: dict, target_stage: str, target_count: int,
                         costs_data: dict) -> tuple[StatueSetProgress, list[StatueStep], str]:
    """生成当前活跃雕像组从当前进度到 (target_stage, target_count/9) 的有序步骤列表。

    自动补齐前置阶段（例如选镀金 3/9 而当前建造为 5/9，先输出 normal #6..#9 再输出 gilded #1..#3）。
    返回 (当前活跃组进度, 剩余步骤列表, 友好提示/告警)。
    """
    prog = detect_active_statue_set(stats, costs_data)
    want_stage = target_stage if target_stage in STATUE_STAGES else "normal"
    want_count = max(1, min(9, int(target_count or 9)))
    warn = ""

    max_lv = STAGE_TO_LEVEL.get(prog.max_stage, 3)
    want_lv = STAGE_TO_LEVEL.get(want_stage, 1)
    if want_lv > max_lv:
        warn = "%s 当前游戏尚未开放 %s，已自动封顶至 %s 9/9" % (
            prog.label, STATUE_STAGE_LABELS.get(want_stage, want_stage),
            STATUE_STAGE_LABELS.get(prog.max_stage, prog.max_stage),
        )
        want_lv = max_lv
        want_stage = prog.max_stage
        want_count = 9

    tiers = ((costs_data.get("sets") or {}).get(str(prog.set_id)) or {})
    done_by_lv = {1: prog.normal_done, 2: prog.gilded_done, 3: prog.platinized_done}
    steps: list[StatueStep] = []

    for lv in range(1, want_lv + 1):
        st = LEVEL_TO_STAGE[lv]
        rows = tiers.get(st) or []
        by_num = {int(r["step"]): r for r in rows}
        cur_done = done_by_lv[lv]
        goal_num = 9 if lv < want_lv else want_count
        for n in range(cur_done + 1, goal_num + 1):
            row = by_num.get(n)
            if row is not None:
                steps.append(_make_step(prog.set_id, st, row))

    return prog, steps, warn


def accumulate_minerals(steps: list[StatueStep]) -> tuple[dict[str, float], dict[str, float]]:
    """计算一组步骤的累计矿锭（Bar）与矿脉（Vein）总需求，保留出现顺序。"""
    bars: dict[str, float] = {}
    veins: dict[str, float] = {}
    for st in steps:
        for name, amt, _ in st.bars:
            bars[name] = bars.get(name, 0.0) + amt
        for name, amt, _ in st.veins:
            veins[name] = veins.get(name, 0.0) + amt
    return bars, veins


def estimate_missing_hours(stats: dict,
                           missing_bars: dict[str, float],
                           missing_veins: dict[str, float], *,
                           show_w4: bool = False,
                           morph_chance: float = 0.0,
                           golden_chance: float = 0.0) -> tuple[float, list[str]]:
    """基于 V3.4.6 速率估算缺失 Bar/Vein 的总挂机小时数，同时返回任何未解锁告警。"""
    total_hours = 0.0
    warnings: list[str] = []
    for ore_name, need_bar in (missing_bars or {}).items():
        if need_bar <= 0:
            continue
        calc = recommend_for_target(stats, "ore", ore_name, show_w4=show_w4)
        if not calc.unlocked or not calc.bars_per_hour or calc.bars_per_hour <= 0:
            warnings.append(calc.warning or ("无法估算 %s Bar 速率" % ore_name))
            continue
        total_hours += need_bar / calc.bars_per_hour

    for vein_name, need_vein in (missing_veins or {}).items():
        if need_vein <= 0:
            continue
        calc = recommend_for_target(
            stats, "vein", vein_name, show_w4=show_w4,
            morph_chance=morph_chance, golden_chance=golden_chance,
        )
        if not calc.unlocked or not calc.veins_per_hour or calc.veins_per_hour <= 0:
            warnings.append(calc.warning or ("无法估算 %s 速率" % vein_name))
            continue
        total_hours += need_vein / calc.veins_per_hour

    return total_hours, warnings


def estimate_step_full_hours(stats: dict, step: StatueStep, *,
                             show_w4: bool = False,
                             morph_chance: float = 0.0,
                             golden_chance: float = 0.0) -> tuple[float, list[str]]:
    """估算单座雕像按零库存起刷时的满额耗时（供参数窗预览展示）。"""
    bars = {name: amt for name, amt, _ in step.bars}
    veins = {name: amt for name, amt, _ in step.veins}
    return estimate_missing_hours(
        stats, bars, veins, show_w4=show_w4,
        morph_chance=morph_chance, golden_chance=golden_chance,
    )
