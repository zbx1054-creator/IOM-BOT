# -*- coding: utf-8 -*-
"""Construct 自动建造雕像脚本：读 Game JSON 进度 → 查 Wiki 需求 → 校验/建造/联动刷矿/钻石不足累计预刷。"""

from __future__ import annotations

import json
import os
import time

from ...best_floor import estimate_raw_ore_for_bars, recommend_for_target
from ...config import (
    AUTOFARM_ITEM, CONSTRUCT_ITEM, CONSTRUCT_STATE_PATH, GAME_JSON_PATH,
    STATUE_STAGE_LABELS,
)
from ...game_json import format_game_number, load_game_json_cache
from ...statues import (
    StatueStep, accumulate_minerals, estimate_missing_hours,
    load_statue_costs, plan_remaining_steps, read_all_statue_progress,
    refresh_wiki_statue_costs, should_refresh_wiki_cache,
)
from .auto_farm import _minecart_location

CONSTRUCT_MAX_BUILDS_PER_ROUND = 3
CONSTRUCT_WIKI_RETRY_SECONDS = 30 * 60


def _empty_construct_state() -> dict:
    return {
        "pending_step_label": "",
        "pending_gems": 0,
        "pending_star": "",
        "active_mode": "",
        "batch_mode": "",             # "mining" | "stargazing" | ""（同模式批量预刷记忆）
        "default_applied": False,
        "last_wiki_attempt_at": 0.0,
    }


def _load_construct_state(path: str | None = None) -> dict:
    path = CONSTRUCT_STATE_PATH if path is None else path
    empty = _empty_construct_state()
    if not path or not os.path.isfile(path):
        return empty
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return empty
    if not isinstance(raw, dict):
        return empty
    return {
        "pending_step_label": str(raw.get("pending_step_label") or ""),
        "pending_gems": int(raw.get("pending_gems", 0) or 0),
        "pending_star": str(raw.get("pending_star") or ""),
        "active_mode": str(raw.get("active_mode") or ""),
        "batch_mode": str(raw.get("batch_mode") or ""),
        "default_applied": bool(raw.get("default_applied", False)),
        "last_wiki_attempt_at": float(raw.get("last_wiki_attempt_at", 0.0) or 0.0),
    }


def _save_construct_state(state: dict, path: str | None = None):
    path = CONSTRUCT_STATE_PATH if path is None else path
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _step_minecart_requests(steps: list[StatueStep], *, include_raw_ore: bool = True,
                            include_stars: bool = True) -> list[tuple[str, str, int, int]]:
    """收集一组步骤所需读取的矿车单元格，去重保持顺序。"""
    reqs: list[tuple[str, str, int, int]] = []
    seen: set[tuple[str, str]] = set()

    def _add(kind: str, nm: str):
        key = (kind, nm)
        if key in seen:
            return
        loc = _minecart_location(kind, nm)
        if loc is None:
            return
        seen.add(key)
        reqs.append((kind, nm, loc[0], loc[1]))

    for st in steps:
        for nm, _amt, _raw in st.bars:
            _add("bar", nm)
            if include_raw_ore:
                _add("ore", nm)
        for nm, _amt, _raw in st.veins:
            _add("vein", nm)
        if include_stars:
            for nm, _amt, _raw in st.stars:
                _add("star", nm)
    return reqs


def _total_progress_sum(stats: dict, costs_data: dict) -> int:
    return sum(sum(p.levels) for p in read_all_statue_progress(stats, costs_data))


class ConstructScriptMixin:
    """自动建造雕像脚本流程（挂机分支首位）。"""

    def _maybe_refresh_statue_wiki(self, refresh_hours: int, state: dict):
        """按周期后台增量刷新 Wiki 成本表；失败静默回退内置基线，30 分钟内不重复尝试。"""
        now = time.time()
        if now - float(state.get("last_wiki_attempt_at", 0.0) or 0.0) < CONSTRUCT_WIKI_RETRY_SECONDS:
            return
        if not should_refresh_wiki_cache(refresh_hours):
            return
        state["last_wiki_attempt_at"] = now
        _save_construct_state(state)
        try:
            refresh_wiki_statue_costs()
            self._log("Construct 已从 Wiki 刷新最新雕像成本表")
        except Exception as exc:
            self._log("Construct Wiki 刷新失败（已使用本地成本表）：%s" % exc)

    def _autofarm_has_manual_queue(self, af_item: dict) -> bool:
        return bool((af_item or {}).get("enabled", False) and (af_item or {}).get("queue"))

    def _construct_farm_one_mineral(self, kind: str, target_name: str, need_delta: float,
                                    holdings: dict[tuple[str, str], float | None],
                                    stats: dict, af_item: dict, json_fetched_at: float,
                                    step_tag: str) -> str:
        """为单个缺失的 Bar 或 Vein 决定是立即 Craft All 还是切层挂矿。

        返回：
        - 'crafted_enough': BoP 合成后矿锭已补齐，调用方可立即复评
        - 'farming': 已切层/保持挂机，本轮结束
        - 'skipped': 目标未解锁，无法刷取
        """
        show_w4 = bool((af_item or {}).get("show_w4_for_w1_w3", False))
        morph_c = float((af_item or {}).get("vein_morph_chance", 0.0) or 0.0)
        gold_c = float((af_item or {}).get("vein_golden_chance", 0.0) or 0.0)

        calc_kind = "vein" if kind == "vein" else "ore"
        calc = recommend_for_target(
            stats, calc_kind, target_name, show_w4=show_w4,
            morph_chance=morph_c, golden_chance=gold_c,
        )
        if not calc.unlocked or calc.best_floor is None:
            self._log("Construct %s 缺失 %s 无法刷取：%s"
                      % (step_tag, target_name, calc.warning or "未解锁"))
            return "skipped"

        # Bar 且推荐 Bomb Of Plenty (G)：判断现有原矿是否够直接合成，否则按 +15% 目标刷原矿
        if kind == "bar" and calc.recommended_bomb == "Bomb Of Plenty (G)":
            target_ore = estimate_raw_ore_for_bars(
                stats, target_name, need_delta, safety_buffer=1.15)
            cur_ore = holdings.get(("ore", target_name))
            if cur_ore is not None and cur_ore >= target_ore:
                self._log("Construct %s %s 原矿已达合成目标（%s ≥ %s），前往 Craft All"
                          % (step_tag, target_name,
                             format_game_number(cur_ore), format_game_number(target_ore)))
                if self._craft_all_bars("Construct"):
                    # 合成后复核 Bar 持有量
                    loc = _minecart_location("bar", target_name)
                    if loc is not None:
                        new_bar, err = self._read_minecart_holding(
                            "bar", target_name, loc[0], loc[1])
                        if not err and new_bar is not None:
                            old_bar = float(holdings.get(("bar", target_name)) or 0.0)
                            holdings[("bar", target_name)] = new_bar
                            gained = max(0.0, new_bar - old_bar)
                            if gained >= need_delta * 0.999999:
                                self._log("Construct %s 合成后 %s Bar 已达标（当前 %s）"
                                          % (step_tag, target_name, format_game_number(new_bar)))
                                return "crafted_enough"
                            need_delta = max(0.0, need_delta - gained)
                            target_ore = estimate_raw_ore_for_bars(
                                stats, target_name, need_delta, safety_buffer=1.15)
                            self._log("Construct %s 合成后仍差 %s %s Bar，继续刷原矿（目标 %s）"
                                      % (step_tag, format_game_number(need_delta),
                                         target_name, format_game_number(target_ore)))
            self._log("Construct %s 缺 %s Bar %s（BoP 换算原矿目标 %s，当前原矿 %s）"
                      % (step_tag, target_name, format_game_number(need_delta),
                         format_game_number(target_ore),
                         format_game_number(cur_ore)))
        else:
            unit = "Bar" if kind == "bar" else ""
            cur_val = holdings.get((kind, target_name))
            self._log("Construct %s 缺 %s%s %s（当前 %s，策略 %s）"
                      % (step_tag, target_name, (" " + unit) if unit else "",
                         format_game_number(need_delta),
                         format_game_number(cur_val), calc.recommended_bomb))

        _, changed = self._autofarm_apply_target(
            calc_kind, target_name, stats, af_item, json_fetched_at, calc=calc)
        self._farm_owner_this_round = CONSTRUCT_ITEM
        if changed:
            self._log("Construct 已联动切至第 %d 层（%s）刷取 %s"
                      % (int(calc.best_floor), calc.recommended_bomb, target_name))
        else:
            self._log("Construct 已在第 %d 层就位，继续刷取 %s"
                      % (int(calc.best_floor), target_name))
        return "farming"

    def _construct_switch_mode_hook(self, new_mode: str, state: dict, item: dict):
        """在挖矿与观星模式切换前触发合约切换预留钩子。"""
        prev = str(state.get("batch_mode") or "")
        if prev != new_mode:
            state["batch_mode"] = new_mode
            if hasattr(self, "_maybe_switch_contract"):
                self._maybe_switch_contract(
                    new_mode,
                    bool(item.get("switch_contract_on_mode_change", False)),
                    log_prefix="Construct",
                )

    def _run_construct_action(self, name, item, last_run, done, frame=None):
        last_run[name] = time.monotonic()

        # 黑洞模式互斥：若 Stargazing 已开启黑洞模式，雕像自动让位
        if hasattr(self, "_is_black_hole_active") and self._is_black_hole_active():
            self._log("Construct 检测到已开启黑洞模式，本轮自动让位跳过")
            return self._finish_action(name, done)

        state = _load_construct_state()
        refresh_hours = int(item.get("wiki_refresh_hours", 24) or 24)
        self._maybe_refresh_statue_wiki(refresh_hours, state)

        costs_data, _src = load_statue_costs()
        if not (costs_data.get("sets") or {}):
            self._log("Construct 缺少雕像成本表数据，本轮跳过")
            return self._finish_action(name, done)

        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok or not isinstance((rec.get("data") or {}).get("stats"), dict):
            self._log("Construct 尚无可用游戏 JSON 缓存，本轮跳过")
            return self._finish_action(name, done)

        target_stage = str(item.get("target_stage") or "normal")
        target_count = max(1, min(9, int(item.get("target_count", 9) or 9)))
        max_hours = max(0.0, float(item.get("max_hours", 0.0) or 0.0))
        batch_n = max(1, min(9, int(item.get("batch_mode_statues", 1) or 1)))
        af_item = self._item_cfg(AUTOFARM_ITEM)
        show_w4 = bool((af_item or {}).get("show_w4_for_w1_w3", False))
        morph_c = float((af_item or {}).get("vein_morph_chance", 0.0) or 0.0)
        gold_c = float((af_item or {}).get("vein_golden_chance", 0.0) or 0.0)

        builds_this_round = 0
        first_frame = frame

        while builds_this_round < CONSTRUCT_MAX_BUILDS_PER_ROUND:
            if self._stop_flag.is_set() or self._round_invalid:
                return self._finish_action(name, done)

            stats = rec["data"]["stats"]
            json_fetched_at = float(rec.get("fetched_at", 0.0) or 0.0)
            prog, steps, warn = plan_remaining_steps(
                stats, target_stage, target_count, costs_data)
            if warn:
                self._log("Construct %s" % warn)

            # 1) 目标已全部达成：归位并自动关闭 Construct
            if not steps:
                stage_cn = STATUE_STAGE_LABELS.get(target_stage, target_stage).split()[0]
                self._log("Construct %s 已达成目标（%s %d/9）！"
                          % (prog.label, stage_cn, target_count))
                if not self._autofarm_has_manual_queue(af_item):
                    self._autofarm_apply_finish_default(
                        af_item, stats, log_prefix="Construct")
                _save_construct_state(_empty_construct_state())
                self._disable_item(CONSTRUCT_ITEM)
                self._log("Construct 本轮完成：已自动关闭 Construct 开关")
                return self._finish_action(name, done)

            step0 = steps[0]

            # 2) 读取顶栏钻石 + 一次性批量读取当前步（steps[0]）所需矿车库存
            cur_gems, raw_gems = self._read_top_gems(frame=first_frame)
            first_frame = None
            if cur_gems is None:
                self._log("Construct 顶栏钻石 OCR 失败（%r），本轮跳过等待下次重试" % raw_gems)
                return self._finish_action(name, done)

            reqs0 = _step_minecart_requests([step0], include_raw_ore=True, include_stars=True)
            holdings, mc_err = self._read_minecart_batch(reqs0, log_prefix="Construct")
            if mc_err:
                self._log("Construct 读取矿车失败（%s），本轮跳过" % mc_err)
                return self._finish_action(name, done)

            # 校验 steps[0] 缺口（读不到的条目保守跳过，不误判达标）
            unread = [
                nm for nm, _a, _r in step0.bars if holdings.get(("bar", nm)) is None
            ] + [
                nm for nm, _a, _r in step0.veins if holdings.get(("vein", nm)) is None
            ] + [
                nm for nm, _a, _r in step0.stars if holdings.get(("star", nm)) is None
            ]
            if unread:
                self._log("Construct %s 矿车有条目读数失败（%s），本轮跳过"
                          % (step0.label, "、".join(unread)))
                return self._finish_action(name, done)

            missing_bars = {
                nm: amt - float(holdings[("bar", nm)])
                for nm, amt, _r in step0.bars
                if float(holdings[("bar", nm)]) < amt
            }
            missing_veins = {
                nm: amt - float(holdings[("vein", nm)])
                for nm, amt, _r in step0.veins
                if float(holdings[("vein", nm)]) < amt
            }
            missing_stars = {
                nm: amt - float(holdings[("star", nm)])
                for nm, amt, _r in step0.stars
                if float(holdings[("star", nm)]) < amt
            }
            gems_short = cur_gems < step0.gems

            # 3) 分支 A：当前雕像全部资源（Bar + Vein + Star + Gems）已齐 → 立即建造
            if not missing_bars and not missing_veins and not missing_stars and not gems_short:
                self._log("Construct %s 资源全部满足（钻石 %s/%d），前往建造"
                          % (step0.label, format_game_number(cur_gems), step0.gems))
                before_sum = _total_progress_sum(stats, costs_data)
                if not self._build_next_statue(step0.label):
                    return self._finish_action(name, done)
                _, interval_min = self._game_json_cfg()
                self._sync_game_json(interval_min)
                rec2, ok2 = load_game_json_cache(GAME_JSON_PATH)
                if not ok2 or not isinstance((rec2.get("data") or {}).get("stats"), dict):
                    self._log("Construct 建造后刷新游戏 JSON 失败，下轮再核对进度")
                    return self._finish_action(name, done)
                after_sum = _total_progress_sum(rec2["data"]["stats"], costs_data)
                if after_sum <= before_sum:
                    self._log("Construct %s 点击后雕像进度未增加，暂停本轮等待下轮复核"
                              % step0.label)
                    return self._finish_action(name, done)
                rec = rec2
                builds_this_round += 1
                self._record_hits(name, 1)
                state["pending_step_label"] = ""
                state["pending_gems"] = 0
                state["pending_star"] = ""
                state["active_mode"] = "build"
                state["default_applied"] = False
                _save_construct_state(state)
                self._log("Construct %s 建造确认成功（进度已 +1）" % step0.label)
                continue

            # 4) 若本轮楼层控制权已被排在前面的脚本占用，跳过刷矿/刷星切换（仍保留上面资源已齐直接建造的能力）
            owner = getattr(self, "_farm_owner_this_round", "")
            if owner and owner != CONSTRUCT_ITEM:
                self._log("Construct %s 尚缺资源，且本轮楼层控制权已由 %s 占用，本轮跳过切层"
                          % (step0.label, owner))
                return self._finish_action(name, done)

            # 4a) 同模式批量预刷：若启用了 batch_mode_statues > 1，在切挖矿↔观星模式前先把连续 N 座雕像的当前同类资源刷齐
            cur_batch_mode = str(state.get("batch_mode") or "")
            if batch_n > 1 and len(steps) > 1 and cur_batch_mode in ("mining", "stargazing"):
                batch_steps = steps[:batch_n]
                extra_reqs = [
                    r for r in _step_minecart_requests(
                        batch_steps[1:], include_raw_ore=True, include_stars=True)
                    if (r[0], r[1]) not in holdings
                ]
                if extra_reqs:
                    extra_h, extra_err = self._read_minecart_batch(extra_reqs, log_prefix="Construct")
                    if not extra_err:
                        holdings.update(extra_h)
                if cur_batch_mode == "mining" and not missing_bars and not missing_veins and missing_stars:
                    # 仍在挖矿模式且当前座只差星星：先把连续 batch_n 座的累计矿物刷齐，再切观星
                    cum_b, cum_v = accumulate_minerals(batch_steps)
                    miss_bb = {
                        nm: amt - float(holdings[("bar", nm)])
                        for nm, amt in cum_b.items()
                        if holdings.get(("bar", nm)) is not None and float(holdings[("bar", nm)]) < amt
                    }
                    miss_bv = {
                        nm: amt - float(holdings[("vein", nm)])
                        for nm, amt in cum_v.items()
                        if holdings.get(("vein", nm)) is not None and float(holdings[("vein", nm)]) < amt
                    }
                    if miss_bb or miss_bv:
                        tag = "批量挖矿(未来%d座累计)" % len(batch_steps)
                        for nm, delta in miss_bb.items():
                            acted = self._construct_farm_one_mineral(
                                "bar", nm, delta, holdings, stats, af_item, json_fetched_at, tag)
                            if acted != "skipped":
                                _save_construct_state(state)
                                return self._finish_action(name, done)
                        for nm, delta in miss_bv.items():
                            acted = self._construct_farm_one_mineral(
                                "vein", nm, delta, holdings, stats, af_item, json_fetched_at, tag)
                            if acted != "skipped":
                                _save_construct_state(state)
                                return self._finish_action(name, done)
                elif cur_batch_mode == "stargazing" and not missing_stars and (missing_bars or missing_veins):
                    # 仍在观星模式且当前座只差矿物：先把连续 batch_n 座涉及的累计星星刷齐，再切挖矿
                    cum_stars: dict[str, float] = {}
                    for st_item in batch_steps:
                        for snm, samt, _ in st_item.stars:
                            cum_stars[snm] = cum_stars.get(snm, 0.0) + samt
                    miss_bs = {
                        snm: samt - float(holdings[("star", snm)])
                        for snm, samt in cum_stars.items()
                        if holdings.get(("star", snm)) is not None and float(holdings[("star", snm)]) < samt
                    }
                    if miss_bs and hasattr(self, "_stargazing_farm_single_star"):
                        first_star = next(iter(miss_bs.keys()))
                        self._log("Construct 批量观星模式：先补足未来 %d 座雕像累计 %s 缺口 %s 再切挖矿"
                                  % (len(batch_steps), first_star, format_game_number(miss_bs[first_star])))
                        if self._stargazing_farm_single_star(
                                first_star, stats, json_fetched_at,
                                owner_name=CONSTRUCT_ITEM, log_prefix="Construct"):
                            _save_construct_state(state)
                            return self._finish_action(name, done)

            # 4b) 分支 B：当前雕像缺 Bar 或 Vein → 检查耗时熔断并联动刷矿
            if missing_bars or missing_veins:
                est_h, est_warns = estimate_missing_hours(
                    stats, missing_bars, missing_veins,
                    show_w4=show_w4, morph_chance=morph_c, golden_chance=gold_c,
                )
                if max_hours > 0 and est_h > max_hours:
                    self._log("Construct %s 缺失矿物预计耗时 %.1f 小时，超过上限 %.1f 小时，已自动关闭 Construct"
                              % (step0.label, est_h, max_hours))
                    self._disable_item(CONSTRUCT_ITEM)
                    return self._finish_action(name, done)
                if est_warns:
                    self._log("Construct 耗时估算提示：%s" % "；".join(est_warns[:2]))

                self._construct_switch_mode_hook("mining", state, item)
                # 优先刷第一个缺失 Bar，其次第一个缺失 Vein
                acted = "skipped"
                for nm, delta in missing_bars.items():
                    acted = self._construct_farm_one_mineral(
                        "bar", nm, delta, holdings, stats, af_item, json_fetched_at, step0.label)
                    if acted != "skipped":
                        break
                if acted == "skipped":
                    for nm, delta in missing_veins.items():
                        acted = self._construct_farm_one_mineral(
                            "vein", nm, delta, holdings, stats, af_item, json_fetched_at, step0.label)
                        if acted != "skipped":
                            break
                state["active_mode"] = "farm"
                state["default_applied"] = False
                _save_construct_state(state)
                if acted == "crafted_enough":
                    # 刚合成齐了一项矿锭，立即再进下一轮循环检查是否可继续合成或直接建造
                    continue
                return self._finish_action(name, done)

            # 4c) 分支 B2：W4 雕像 Bar/Vein 已齐，缺星星（Star）→ 直接联动观星模块刷星！
            if missing_stars and hasattr(self, "_stargazing_farm_single_star"):
                first_star, star_delta = next(iter(missing_stars.items()))
                self._construct_switch_mode_hook("stargazing", state, item)
                self._log("Construct %s 缺失 W4 星星 %s %s，联动观星模块自动刷取"
                          % (step0.label, first_star, format_game_number(star_delta)))
                if self._stargazing_farm_single_star(
                        first_star, stats, json_fetched_at,
                        owner_name=CONSTRUCT_ITEM, log_prefix="Construct"):
                    state["active_mode"] = "farm_star"
                    state["pending_star"] = first_star
                    state["default_applied"] = False
                    _save_construct_state(state)
                    return self._finish_action(name, done)

            # 5) 分支 C：Bar/Vein/Star 已齐，仅缺 Gems（或无法联动刷星）→ 记忆需求并按累计需求预刷后续雕像
            short_parts = []
            if gems_short:
                short_parts.append("钻石 %s/%d" % (format_game_number(cur_gems), step0.gems))
            if missing_stars:
                star_desc = "、".join(
                    "%s 缺 %s" % (sn, format_game_number(sd))
                    for sn, sd in missing_stars.items()
                )
                short_parts.append("星星（%s）" % star_desc)
            state["pending_step_label"] = step0.label
            state["pending_gems"] = int(step0.gems) if gems_short else 0
            state["pending_star"] = (
                ",".join(missing_stars.keys()) if missing_stars else ""
            )
            self._log("Construct %s 矿物已齐，仅缺 %s；记忆需求并检查后续雕像累计矿物预刷"
                      % (step0.label, "、".join(short_parts)))

            # 一次性批量读取后续所有目标步骤（steps[1..N]）涉及到的矿物
            prefarm_started = False
            if len(steps) > 1:
                extra_reqs = [
                    r for r in _step_minecart_requests(
                        steps[1:], include_raw_ore=True, include_stars=False)
                    if (r[0], r[1]) not in holdings
                ]
                if extra_reqs:
                    extra_h, extra_err = self._read_minecart_batch(
                        extra_reqs, log_prefix="Construct")
                    if extra_err:
                        self._log("Construct 预刷读取后续矿车失败（%s），本轮暂跳过" % extra_err)
                        _save_construct_state(state)
                        return self._finish_action(name, done)
                    holdings.update(extra_h)

                for k in range(1, len(steps)):
                    cum_bars, cum_veins = accumulate_minerals(steps[: k + 1])
                    miss_cb = {
                        nm: amt - float(holdings[("bar", nm)])
                        for nm, amt in cum_bars.items()
                        if holdings.get(("bar", nm)) is not None
                        and float(holdings[("bar", nm)]) < amt
                    }
                    miss_cv = {
                        nm: amt - float(holdings[("vein", nm)])
                        for nm, amt in cum_veins.items()
                        if holdings.get(("vein", nm)) is not None
                        and float(holdings[("vein", nm)]) < amt
                    }
                    if not miss_cb and not miss_cv:
                        continue
                    look_step = steps[k]
                    if max_hours > 0:
                        est_h, _ = estimate_missing_hours(
                            stats, miss_cb, miss_cv,
                            show_w4=show_w4, morph_chance=morph_c, golden_chance=gold_c,
                        )
                        if est_h > max_hours:
                            self._log("Construct 预刷 %s 预计耗时 %.1fh 超过上限 %.1fh，停止继续向后预刷（仍保留蹲钻石建 %s）"
                                      % (look_step.label, est_h, max_hours, step0.label))
                            break
                    tag = "预刷 %s(累计)" % look_step.label
                    acted = "skipped"
                    for nm, delta in miss_cb.items():
                        acted = self._construct_farm_one_mineral(
                            "bar", nm, delta, holdings, stats, af_item, json_fetched_at, tag)
                        if acted != "skipped":
                            break
                    if acted == "skipped":
                        for nm, delta in miss_cv.items():
                            acted = self._construct_farm_one_mineral(
                                "vein", nm, delta, holdings, stats, af_item, json_fetched_at, tag)
                            if acted != "skipped":
                                break
                    if acted == "crafted_enough":
                        prefarm_started = True
                        break
                    if acted == "farming":
                        state["active_mode"] = "wait_gems_prefarm"
                        state["default_applied"] = False
                        _save_construct_state(state)
                        prefarm_started = True
                        break

            if not prefarm_started:
                # 全部目标步的累计矿物都已预刷完毕，仍在等钻石/星星 → 释放刷矿权
                if getattr(self, "_farm_owner_this_round", "") == CONSTRUCT_ITEM:
                    self._farm_owner_this_round = ""
                state["active_mode"] = "wait_gems_idle"
                if not self._autofarm_has_manual_queue(af_item) and not state.get("default_applied"):
                    self._autofarm_apply_finish_default(
                        af_item, stats, log_prefix="Construct")
                    state["default_applied"] = True
                _save_construct_state(state)
                stage_cn = STATUE_STAGE_LABELS.get(target_stage, target_stage).split()[0]
                self._log("Construct 目标（%s %d/9，剩余 %d 步）全部累计矿物已备齐，继续每轮监听钻石/星星以建造 %s"
                          % (stage_cn, target_count, len(steps), step0.label))
            return self._finish_action(name, done)

        return self._finish_action(name, done)
