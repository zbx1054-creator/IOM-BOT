# -*- coding: utf-8 -*-
"""Stargazing 自动观星脚本：刷星星（无技能/Ctrl+F/Ctrl+S 边刷边升）、普通/超新星双模式升级、黑洞互斥与空档分段长按。"""

from __future__ import annotations

import json
import os
import time

from ...config import (
    AUTOFARM_ITEM, GAME_JSON_PATH, STARGAZING_ITEM, STARGAZING_STATE_PATH,
)
from ...game_json import (
    format_game_number, load_game_json_cache, parse_game_number,
)
from ...stargazing import (
    current_rotation_slot, eval_cost_table_level, load_stargazing_data,
    pick_best_rotation_for_ctrl_s, pick_star_for_ctrl_f, plan_upgrades_to_buy,
    read_stargazing_progress, refresh_wiki_stargazing_data,
    regular_upgrade_cap, should_refresh_stargazing_wiki, star_entry_by_name,
    star_upgrade_cost, super_star_upgrade_unlocked,
)
from ...vision import STARGAZING_HOLD_SEGMENT_SECONDS
from .auto_farm import _load_autofarm_state, _minecart_location, _resolve_target_drones

STARGAZING_WIKI_RETRY_SECONDS = 30 * 60


def _empty_stargazing_state() -> dict:
    return {
        "completed_amount_keys": [],
        "active_star": "",
        "active_rotation": "",
        "last_rotation_slot": "",
        "ctrl_s_confirmed": False,
        "ctrl_s_wish_locked_rot": "",
        "bh_cached_level": -1,
        "bh_cached_reqs": [],
        "last_wiki_attempt_at": 0.0,
    }


def _load_stargazing_state(path: str | None = None) -> dict:
    path = STARGAZING_STATE_PATH if path is None else path
    empty = _empty_stargazing_state()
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
        "completed_amount_keys": [str(x) for x in (raw.get("completed_amount_keys") or []) if isinstance(x, str)],
        "active_star": str(raw.get("active_star") or ""),
        "active_rotation": str(raw.get("active_rotation") or ""),
        "last_rotation_slot": str(raw.get("last_rotation_slot") or ""),
        "ctrl_s_confirmed": bool(raw.get("ctrl_s_confirmed", False)),
        "ctrl_s_wish_locked_rot": str(raw.get("ctrl_s_wish_locked_rot") or ""),
        "bh_cached_level": int(raw.get("bh_cached_level", -1) if raw.get("bh_cached_level") is not None else -1),
        "bh_cached_reqs": list(raw.get("bh_cached_reqs") or []),
        "last_wiki_attempt_at": float(raw.get("last_wiki_attempt_at", 0.0) or 0.0),
    }


def _save_stargazing_state(state: dict, path: str | None = None):
    path = STARGAZING_STATE_PATH if path is None else path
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


def _star_entry_key(idx: int, entry: dict) -> str:
    return "%d:%s:%s:%s:%d" % (
        idx, entry.get("name", ""), entry.get("mode", "amount"),
        entry.get("target_amount", ""), int(entry.get("target_level", 1) or 1),
    )


def _affordable_star_clicks(star_name: str, cur_lv: int, goal_lv: int,
                            cur_holding: float, sg_data: dict) -> int:
    """计算当前星星持有量在 [cur_lv+1 .. goal_lv] 范围内可连续购买的级数。"""
    rem = float(cur_holding or 0.0)
    clicks = 0
    lv = int(cur_lv)
    while lv < int(goal_lv) and clicks < 30:
        cost = star_upgrade_cost(star_name, lv + 1, sg_data)
        if cost is None or rem < cost:
            break
        rem -= cost
        lv += 1
        clicks += 1
    return clicks


class StargazingScriptMixin:
    """自动观星脚本流程（刷星星 / 无人机与炸弹 / 普通升级 / 超新星升级 / 黑洞预留）。"""

    def _is_black_hole_active(self) -> bool:
        """检查 Stargazing 是否已开启且启用了黑洞模式（用于与 Construct 互斥）。"""
        sg = self._item_cfg(STARGAZING_ITEM)
        return bool(sg.get("enabled", False) and (sg.get("black_hole") or {}).get("enabled", False))

    def _maybe_refresh_stargazing_wiki(self, refresh_hours: int, state: dict):
        now = time.time()
        if now - float(state.get("last_wiki_attempt_at", 0.0) or 0.0) < STARGAZING_WIKI_RETRY_SECONDS:
            return
        if not should_refresh_stargazing_wiki(refresh_hours):
            return
        state["last_wiki_attempt_at"] = now
        _save_stargazing_state(state)
        try:
            refresh_wiki_stargazing_data()
            self._log("Stargazing 已从 Wiki 刷新最新观星数据表")
        except Exception as exc:
            self._log("Stargazing Wiki 刷新失败（已使用本地基线）：%s" % exc)

    def _stargazing_apply_drones_and_bomb(self, sg_item: dict, stats: dict,
                                          json_fetched_at: float) -> bool:
        """按观星专用配置差量切换无人机 Suits 与 Auto-Bomb（不改当前楼层）。"""
        drones = _resolve_target_drones(list((sg_item or {}).get("drones") or []), stats)
        bomb = str((sg_item or {}).get("auto_bomb") or "")
        if not drones and not bomb:
            return False
        af_state = _load_autofarm_state()
        return self._autofarm_apply_setup(
            target_floor=0,
            target_drones=drones,
            target_bomb=bomb,
            stats=stats,
            json_fetched_at=json_fetched_at,
            state=af_state,
        )

    def _stargazing_farm_candidates(self, candidate_names: list[str], stats: dict,
                                    sg_item: dict, json_fetched_at: float,
                                    state: dict, sg_data: dict, *,
                                    owner_name: str = STARGAZING_ITEM,
                                    log_prefix: str = "Stargazing") -> str | None:
        """按账号 Ctrl+S / Ctrl+F / 无技能状态选星、切层/跟随、并切换观星无人机与 Auto-Bomb。

        供 Stargazing 自身与 Construct（W4 雕像缺星）共同调用；返回本轮实际选中的星名。
        """
        if not candidate_names:
            return None
        prog = read_stargazing_progress(stats)
        skip_gs = bool((sg_item or {}).get("skip_game_speed_debuff", True))
        skip_bs = bool((sg_item or {}).get("skip_bomb_slow_debuff", True))
        slot, slot_min = current_rotation_slot()

        # 预留合约切换钩子
        self._maybe_switch_contract(
            "stargazing",
            bool((sg_item or {}).get("switch_contract_before_star", False)),
            log_prefix=log_prefix,
        )

        # 检查是否需要进 Stars 首屏刷新 Rotation / 核验 Ctrl+S Wish 按钮
        ctrl_s = bool(prog.may_have_ctrl_s and state.get("ctrl_s_confirmed", False))
        need_rot_probe = (
            (prog.has_ctrl_f and (state.get("last_rotation_slot") != slot or not state.get("active_rotation")))
            or (prog.may_have_ctrl_s and not state.get("ctrl_s_confirmed", False))
        )
        if need_rot_probe:
            rot, wish_vis = self._stargazing_detect_rotation_and_wish(sg_data)
            if rot:
                state["active_rotation"] = rot
            if prog.may_have_ctrl_s and wish_vis:
                state["ctrl_s_confirmed"] = True
                ctrl_s = True
            _save_stargazing_state(state)

        chosen = candidate_names[0]
        use_follow = prog.has_ctrl_f
        wish_rot = ""
        target_floor = None
        need_nav = False

        if ctrl_s:
            # Ctrl+S（Wish）：自动挑选目标星无减益的最优 Set A~E 锁定
            best_rot, best_fl, is_clean = pick_best_rotation_for_ctrl_s(
                chosen, skip_gs, skip_bs, sg_data)
            target_floor = best_fl
            if best_rot and (state.get("active_star") != chosen
                             or state.get("ctrl_s_wish_locked_rot") != best_rot):
                wish_rot = best_rot
                need_nav = True
                self._log("%s Ctrl+S 为 %s 选择轮换 Set %s（第 %s 层%s）"
                          % (log_prefix, chosen, best_rot, best_fl or "?",
                             "" if is_clean else "，均含减益"))
        elif prog.has_ctrl_f:
            # Ctrl+F：按本轮 Rotation 跳过减益星（挂起），全中则回退队首
            rot = state.get("active_rotation") or ""
            picked, suspended, fell_back, note = pick_star_for_ctrl_f(
                candidate_names, rot, skip_gs, skip_bs, sg_data)
            if picked:
                chosen = picked
            if suspended:
                self._log("%s 本轮 Set %s 挂起减益星：%s → 改刷 %s（%s）"
                          % (log_prefix, rot, "、".join(suspended), chosen, note))
            elif fell_back and note:
                self._log("%s %s" % (log_prefix, note))
            # 选星变化或进入新半小时槽位（用于换层后尝试切回高优先级星）时导航并启用跟随
            if state.get("active_star") != chosen or state.get("last_rotation_slot") != slot:
                need_nav = True
        else:
            # 无技能：首进或每到 xx:01 / xx:31 换层后必须重走一次去往星星流程
            if (state.get("active_star") != chosen
                    or (state.get("last_rotation_slot") != slot and (slot_min >= 1 or not state.get("last_rotation_slot")))):
                need_nav = True

        # 应用观星专用无人机与 Auto-Bomb
        self._stargazing_apply_drones_and_bomb(sg_item, stats, json_fetched_at)

        if need_nav:
            ok = self._stargazing_goto_or_follow_star(
                chosen, use_follow=use_follow, wish_rotation=wish_rot,
                target_floor=target_floor, log_prefix=log_prefix,
            )
            if ok:
                state["active_star"] = chosen
                state["last_rotation_slot"] = slot
                if wish_rot:
                    state["ctrl_s_wish_locked_rot"] = wish_rot
                _save_stargazing_state(state)
        else:
            self._log("%s %s 配置已就位，继续刷星" % (log_prefix, chosen))

        self._farm_owner_this_round = owner_name
        self._stargazing_active_star = chosen
        self._stargazing_hold_center_active = bool((sg_item or {}).get("hold_center", False))
        self._stargazing_needs_rotation_follow = (not prog.has_ctrl_f and not ctrl_s)
        self._stargazing_last_followed_slot = state.get("last_rotation_slot") or slot
        return chosen

    def _stargazing_farm_single_star(self, star_name: str, stats: dict,
                                     json_fetched_at: float, *,
                                     owner_name: str = "Construct",
                                     log_prefix: str = "Construct") -> bool:
        """供 Construct（W4 雕像缺星）直接调用的单星刷取入口，复用 Stargazing 无人机/炸弹/技能策略。"""
        sg_data, _ = load_stargazing_data()
        if not (sg_data.get("stars") or []):
            return False
        sg_item = self._item_cfg(STARGAZING_ITEM)
        state = _load_stargazing_state()
        picked = self._stargazing_farm_candidates(
            [star_name], stats, sg_item, json_fetched_at, state, sg_data,
            owner_name=owner_name, log_prefix=log_prefix,
        )
        return picked is not None

    def _stargazing_prune_completed_upgrade_queues(self, sg_item: dict, prog, sg_data: dict):
        """把普通升级 / 超新星升级队列中已达到目标等级的条目自动移除并落盘。"""
        reg_cfg = (sg_item or {}).get("regular_upgrades") or {}
        if bool(reg_cfg.get("enabled", False)) and str(reg_cfg.get("mode") or "queue") == "queue":
            by_name = {e["name"]: e for e in (sg_data.get("regular_upgrades") or [])}
            for entry in list(reg_cfg.get("queue") or []):
                nm = str(entry.get("name") or "")
                e = by_name.get(nm)
                if e is None:
                    continue
                idx = int(e["index"])
                cap = regular_upgrade_cap(idx, prog, e)
                if cap <= 0:
                    continue
                goal = min(cap, max(1, int(entry.get("target_level", cap) or cap)))
                if prog.regular_levels[idx] >= goal:
                    if self._pop_queue_entry(STARGAZING_ITEM, ("regular_upgrades", "queue"), entry):
                        self._log("Stargazing 普通升级 %s 已达目标 Lv %d，已从队列移除" % (nm, goal))

        ss_cfg = (sg_item or {}).get("super_star_upgrades") or {}
        if bool(ss_cfg.get("enabled", False)) and str(ss_cfg.get("mode") or "queue") == "queue":
            by_name = {e["name"]: e for e in (sg_data.get("super_star_upgrades") or [])}
            for entry in list(ss_cfg.get("queue") or []):
                nm = str(entry.get("name") or "")
                e = by_name.get(nm)
                if e is None:
                    continue
                idx = int(e["index"])
                cap = int(e.get("max_level", 1) or 1) if super_star_upgrade_unlocked(idx, prog, e) else 0
                if cap <= 0:
                    continue
                goal = min(cap, max(1, int(entry.get("target_level", cap) or cap)))
                if prog.super_star_levels[idx] >= goal:
                    if self._pop_queue_entry(STARGAZING_ITEM, ("super_star_upgrades", "queue"), entry):
                        self._log("Stargazing 超新星升级 %s 已达目标 Lv %d，已从队列移除" % (nm, goal))

    def _stargazing_run_upgrades(self, sg_item: dict, stats: dict, sg_data: dict,
                                 af_item: dict, json_fetched_at: float) -> tuple[bool, bool]:
        """执行普通升级（Upgrades）与超新星升级（Super Stars）检查与购买。

        返回 (是否发生过购买需要刷新JSON, 是否由普通升级联动刷矿占用了本轮楼层控制权)。
        """
        reg_cfg = sg_item.get("regular_upgrades") or {}
        ss_cfg = sg_item.get("super_star_upgrades") or {}
        reg_on = bool(reg_cfg.get("enabled", False))
        ss_on = bool(ss_cfg.get("enabled", False))
        if not reg_on and not ss_on:
            return False, False

        prog = read_stargazing_progress(stats)
        reg_entries = sg_data.get("regular_upgrades") or []
        ss_entries = sg_data.get("super_star_upgrades") or []

        # 收集本次所有需要查询矿车的 Vein / Super Star（一次打开矿车全部读完）
        needed_types: set[str] = set()
        if ss_on:
            needed_types.add("Super Star")
        if reg_on:
            by_name = {e["name"]: e for e in reg_entries}
            names_to_check = (
                [x.get("name") for x in (reg_cfg.get("queue") or [])]
                if reg_cfg.get("mode") == "queue"
                else list(reg_cfg.get("cheapest_list") or [])
            )
            for nm in names_to_check:
                e = by_name.get(nm)
                if e is None:
                    continue
                idx = int(e["index"])
                cap = regular_upgrade_cap(idx, prog, e)
                if prog.regular_levels[idx] < cap:
                    res = eval_cost_table_level(e, prog.regular_levels[idx] + 1)
                    if res is not None:
                        needed_types.add(res[0])

        if not needed_types:
            return False, False

        reqs = []
        for ctype in sorted(needed_types):
            kind = "super_star" if ctype == "Super Star" else "vein"
            loc = _minecart_location(kind, ctype)
            if loc is not None:
                reqs.append((kind, ctype, loc[0], loc[1]))

        mc_raw, mc_err = self._read_minecart_batch(reqs, log_prefix="Stargazing")
        if mc_err:
            self._log("Stargazing 升级读矿车失败（%s），本轮跳过升级" % mc_err)
            return False, False

        holdings: dict[str, float] = {}
        for (_k, nm), val in mc_raw.items():
            if val is not None:
                holdings[nm] = float(val)

        bought_any = False
        took_vein_farm = False

        # 1) 普通升级（Upgrades）
        if reg_on:
            buys_r, miss_r = plan_upgrades_to_buy(
                str(reg_cfg.get("mode") or "queue"),
                list(reg_cfg.get("queue") or []),
                list(reg_cfg.get("cheapest_list") or []),
                reg_entries,
                prog.regular_levels,
                lambda idx, entry: regular_upgrade_cap(idx, prog, entry),
                holdings,
            )
            if buys_r:
                cnt = self._stargazing_buy_upgrades(buys_r, is_super=False, log_prefix="Stargazing")
                if cnt > 0:
                    bought_any = True
                    self._record_hits(STARGAZING_ITEM, cnt)
            elif (miss_r is not None
                  and bool(reg_cfg.get("farm_missing_vein", False))
                  and miss_r[1].endswith(" Vein")
                  and not getattr(self, "_farm_owner_this_round", "")):
                upg_nm, vein_nm, delta = miss_r
                self._log("Stargazing 普通升级 %s 缺 %s %s，已开启缺矿脉联动，切层刷取矿脉"
                          % (upg_nm, vein_nm, format_game_number(delta)))
                self._maybe_switch_contract(
                    "mining",
                    bool((af_item or {}).get("switch_contract_before_farm", False)),
                    log_prefix="Stargazing",
                )
                calc, _chg = self._autofarm_apply_target(
                    "vein", vein_nm, stats, af_item, json_fetched_at)
                if calc.unlocked and calc.best_floor is not None:
                    self._farm_owner_this_round = STARGAZING_ITEM
                    self._stargazing_hold_center_active = False
                    self._stargazing_needs_rotation_follow = False
                    took_vein_farm = True

        # 2) 超新星升级（Super Stars）
        if ss_on and not self._stop_flag.is_set() and not self._round_invalid:
            buys_s, _miss_s = plan_upgrades_to_buy(
                str(ss_cfg.get("mode") or "queue"),
                list(ss_cfg.get("queue") or []),
                list(ss_cfg.get("cheapest_list") or []),
                ss_entries,
                prog.super_star_levels,
                lambda idx, entry: (
                    int(entry.get("max_level", 1) or 1)
                    if super_star_upgrade_unlocked(idx, prog, entry) else 0
                ),
                holdings,
            )
            if buys_s:
                cnt = self._stargazing_buy_upgrades(buys_s, is_super=True, log_prefix="Stargazing")
                if cnt > 0:
                    bought_any = True
                    self._record_hits(STARGAZING_ITEM, cnt)

        return bought_any, took_vein_farm

    def _stargazing_run_black_hole(self, item: dict, stats: dict, prog, af_item: dict,
                                   json_fetched_at: float, state: dict, sg_data: dict):
        """黑洞全自动闭环（不切换合约）：识别 3 项随机需求 → 缺矿脉联动刷矿 / 缺星联动刷星 → 全齐 Feed 复核 +1。"""
        bh_cfg = item.get("black_hole") or {}
        bh_goal = max(1, min(30, int(bh_cfg.get("target_level", 1) or 1)))
        cur_bh = int(prog.black_hole_level)

        if cur_bh >= bh_goal:
            self._log("Stargazing 黑洞已达成目标等级（Lv %d/%d），归位并关闭 Stargazing"
                      % (cur_bh, bh_goal))
            self._autofarm_apply_finish_default(af_item, stats, log_prefix="Stargazing")
            state["bh_cached_level"] = -1
            state["bh_cached_reqs"] = []
            _save_stargazing_state(state)
            self._disable_item(STARGAZING_ITEM)
            return

        # 1) 同级优先复用缓存的 3 项需求名称与需求量（无需反复进 Black Hole 页）；换级或无缓存则进页识别
        reqs = None
        if int(state.get("bh_cached_level", -1)) == cur_bh and len(state.get("bh_cached_reqs") or []) == 3:
            reqs = state["bh_cached_reqs"]
        else:
            fresh, err = self._stargazing_read_black_hole("Stargazing")
            if fresh is None:
                self._log("Stargazing 黑洞 Lv %d 需求读取失败：%s" % (cur_bh, err))
                return
            reqs = [{"kind": r["kind"], "name": r["name"], "need": float(r["need"])} for r in fresh]
            state["bh_cached_level"] = cur_bh
            state["bh_cached_reqs"] = reqs
            _save_stargazing_state(state)
            summary = "、".join("%s %s" % (r["name"], format_game_number(r["need"])) for r in reqs)
            self._log("Stargazing 黑洞 Lv %d→%d 识别需求：%s" % (cur_bh, cur_bh + 1, summary))

        # 2) 一次打开矿车批量查这 3 项当前持有量
        mc_reqs = []
        for r in reqs:
            loc = _minecart_location(r["kind"], r["name"])
            if loc is not None:
                mc_reqs.append((r["kind"], r["name"], loc[0], loc[1]))
        holdings, mc_err = self._read_minecart_batch(mc_reqs, log_prefix="Stargazing")
        if mc_err:
            self._log("Stargazing 黑洞读矿车失败（%s），本轮跳过" % mc_err)
            return

        missing_veins = []
        missing_stars = []
        for r in reqs:
            cur_v = holdings.get((r["kind"], r["name"]))
            if cur_v is None:
                self._log("Stargazing 黑洞矿车读数缺失（%s），本轮跳过" % r["name"])
                return
            if float(cur_v) < float(r["need"]):
                delta = float(r["need"]) - float(cur_v)
                if r["kind"] == "vein":
                    missing_veins.append((r["name"], delta, float(cur_v), float(r["need"])))
                else:
                    missing_stars.append((r["name"], delta, float(cur_v), float(r["need"])))

        # 3) 三项全齐 → 进 Black Hole 页复核并 Feed → 刷新 Game JSON 确认 black_hole_level +1
        if not missing_veins and not missing_stars:
            self._log("Stargazing 黑洞 Lv %d→%d 三项材料已全部满足，前往 Feed" % (cur_bh, cur_bh + 1))
            if not self._stargazing_feed_black_hole("Stargazing"):
                return
            _, interval_min = self._game_json_cfg()
            self._sync_game_json(interval_min)
            rec2, ok2 = load_game_json_cache(GAME_JSON_PATH)
            if ok2 and isinstance((rec2.get("data") or {}).get("stats"), dict):
                prog2 = read_stargazing_progress(rec2["data"]["stats"])
                if prog2.black_hole_level > cur_bh:
                    self._record_hits(STARGAZING_ITEM, 1)
                    state["bh_cached_level"] = -1
                    state["bh_cached_reqs"] = []
                    _save_stargazing_state(state)
                    self._log("Stargazing 黑洞升级确认成功（Lv %d → Lv %d）"
                              % (cur_bh, prog2.black_hole_level))
                    if prog2.black_hole_level >= bh_goal:
                        self._autofarm_apply_finish_default(
                            af_item, rec2["data"]["stats"], log_prefix="Stargazing")
                        self._disable_item(STARGAZING_ITEM)
                        self._log("Stargazing 黑洞已达成目标 %d 级，已归位并自动关闭" % bh_goal)
                else:
                    self._log("Stargazing 黑洞点击 Feed 后等级未变化，下轮复核")
            return

        # 4) 缺矿脉 → 优先联动 AutoFarm（黑洞阶段合约已满，不触发合约切换）
        if missing_veins:
            v_name, _delta, cur_v, need_v = missing_veins[0]
            self._log("Stargazing 黑洞缺矿脉 %s（%s / %s），联动刷取矿脉"
                      % (v_name, format_game_number(cur_v), format_game_number(need_v)))
            calc, _chg = self._autofarm_apply_target(
                "vein", v_name, stats, af_item, json_fetched_at)
            if calc.unlocked and calc.best_floor is not None:
                self._farm_owner_this_round = STARGAZING_ITEM
                self._stargazing_hold_center_active = False
                self._stargazing_needs_rotation_follow = False
            return

        # 5) 矿脉已齐、缺星星 → 联动观星刷星（不触发合约切换）
        star_names = [s[0] for s in missing_stars]
        s0_name, _sd, s0_cur, s0_need = missing_stars[0]
        self._log("Stargazing 黑洞矿脉已齐，缺星星 %s（%s / %s），联动刷星"
                  % (s0_name, format_game_number(s0_cur), format_game_number(s0_need)))
        bh_sg_item = dict(item)
        bh_sg_item["switch_contract_before_star"] = False
        self._stargazing_farm_candidates(
            star_names, stats, bh_sg_item, json_fetched_at, state, sg_data,
            owner_name=STARGAZING_ITEM, log_prefix="Stargazing",
        )

    def _run_stargazing_action(self, name, item, last_run, done):
        last_run[name] = time.monotonic()

        state = _load_stargazing_state()
        refresh_hours = int(item.get("wiki_refresh_hours", 24) or 24)
        self._maybe_refresh_stargazing_wiki(refresh_hours, state)

        sg_data, _src = load_stargazing_data()
        if not (sg_data.get("stars") or []):
            self._log("Stargazing 缺少观星数据表，本轮跳过")
            return self._finish_action(name, done)

        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok or not isinstance((rec.get("data") or {}).get("stats"), dict):
            self._log("Stargazing 尚无可用游戏 JSON 缓存，本轮跳过")
            return self._finish_action(name, done)

        stats = rec["data"]["stats"]
        json_fetched_at = float(rec.get("fetched_at", 0.0) or 0.0)
        prog = read_stargazing_progress(stats)
        af_item = self._item_cfg(AUTOFARM_ITEM)

        # ---- 1) 黑洞优先模式（完整闭环，互斥暂停雕像与普通/超新星升级，不碰合约）
        bh_cfg = item.get("black_hole") or {}
        if bool(bh_cfg.get("enabled", False)):
            self._stargazing_run_black_hole(
                item, stats, prog, af_item, json_fetched_at, state, sg_data)
            return self._finish_action(name, done)

        # ---- 2) 普通升级 & 超新星升级
        self._stargazing_prune_completed_upgrade_queues(item, prog, sg_data)
        item = self._item_cfg(name)
        bought_upg, took_vein_farm = self._stargazing_run_upgrades(
            item, stats, sg_data, af_item, json_fetched_at)
        if bought_upg:
            _, interval_min = self._game_json_cfg()
            self._sync_game_json(interval_min)
            rec2, ok2 = load_game_json_cache(GAME_JSON_PATH)
            if ok2 and isinstance((rec2.get("data") or {}).get("stats"), dict):
                rec = rec2
                stats = rec["data"]["stats"]
                json_fetched_at = float(rec.get("fetched_at", 0.0) or 0.0)
                prog = read_stargazing_progress(stats)
                self._stargazing_prune_completed_upgrade_queues(
                    self._item_cfg(name), prog, sg_data)
        if took_vein_farm:
            return self._finish_action(name, done)

        # ---- 3) 刷星星队列
        star_queue = list(item.get("star_queue") or [])
        if not star_queue:
            if not bought_upg:
                self._log("Stargazing 刷星队列为空，本轮完成")
            return self._finish_action(name, done)

        # 一次性批量读取队列内全部星星的矿车 Tab 6 库存
        reqs = []
        seen_nm = set()
        for entry in star_queue:
            nm = str(entry.get("name") or "")
            if nm and nm not in seen_nm:
                loc = _minecart_location("star", nm)
                if loc is not None:
                    seen_nm.add(nm)
                    reqs.append(("star", nm, loc[0], loc[1]))
        star_hold_raw, mc_err = self._read_minecart_batch(reqs, log_prefix="Stargazing")
        if mc_err:
            self._log("Stargazing 读矿车星星库存失败（%s），本轮跳过刷星" % mc_err)
            return self._finish_action(name, done)

        valid_amt_keys = {
            _star_entry_key(i, e) for i, e in enumerate(star_queue)
            if str(e.get("mode") or "amount") == "amount"
        }
        completed_amt = [k for k in state["completed_amount_keys"] if k in valid_amt_keys]
        state["completed_amount_keys"] = completed_amt
        completed_amt_set = set(completed_amt)

        remaining_stars: list[str] = []
        bought_star_lv = False

        for idx, entry in enumerate(star_queue):
            if self._stop_flag.is_set() or self._round_invalid:
                return self._finish_action(name, done)
            nm = str(entry.get("name") or "")
            mode = str(entry.get("mode") or "amount").lower()
            cur_val = star_hold_raw.get(("star", nm))

            if mode == "level":
                star_meta = star_entry_by_name(nm, sg_data) or {}
                max_lv = int(star_meta.get("max_level", 1) or 1)
                goal_lv = max(1, min(max_lv, int(entry.get("target_level", 1) or 1)))
                cur_lv = int(prog.star_levels.get(nm, 0))
                if cur_lv <= 0:
                    self._log("Stargazing 跳过未解锁星星 %s（当前 0 级）" % nm)
                    continue
                if cur_lv >= goal_lv:
                    if self._pop_queue_entry(STARGAZING_ITEM, ("star_queue",), entry):
                        self._log("Stargazing %s 已达目标 %d 级，已从队列移除" % (nm, goal_lv))
                    continue
                # 边刷边升：够升 ≥1 级立刻顺手进 Stars 页连点升到当前可升上限（≤ goal_lv）
                if cur_val is not None:
                    clicks = _affordable_star_clicks(nm, cur_lv, goal_lv, cur_val, sg_data)
                    if clicks > 0:
                        actual = self._stargazing_buy_star_levels(nm, clicks, log_prefix="Stargazing")
                        if actual > 0:
                            bought_star_lv = True
                            self._record_hits(name, actual)
                            cur_lv += actual
                            if cur_lv >= goal_lv:
                                self._pop_queue_entry(STARGAZING_ITEM, ("star_queue",), entry)
                                self._log("Stargazing %s 已升至目标 %d 级，已从队列移除" % (nm, goal_lv))
                                continue
                remaining_stars.append(nm)
            else:
                key = _star_entry_key(idx, entry)
                if key in completed_amt_set:
                    continue
                target_amt = parse_game_number(entry.get("target_amount"))
                if target_amt is not None and target_amt > 0 and cur_val is not None:
                    if cur_val >= target_amt:
                        self._log("Stargazing %s 已达标（%s ≥ %s），已从队列移除"
                                  % (nm, format_game_number(cur_val), format_game_number(target_amt)))
                        self._pop_queue_entry(STARGAZING_ITEM, ("star_queue",), entry)
                        continue
                remaining_stars.append(nm)

        if bought_star_lv:
            _, interval_min = self._game_json_cfg()
            self._sync_game_json(interval_min)
            rec2, ok2 = load_game_json_cache(GAME_JSON_PATH)
            if ok2 and isinstance((rec2.get("data") or {}).get("stats"), dict):
                stats = rec2["data"]["stats"]
                json_fetched_at = float(rec2.get("fetched_at", 0.0) or 0.0)

        # 全部刷星目标达成 → 归位 finish_default；若也没开自动升级则自动关掉 Stargazing 开关
        if not remaining_stars:
            self._log("Stargazing 全部刷星队列目标已达成！")
            if not getattr(self, "_farm_owner_this_round", ""):
                self._autofarm_apply_finish_default(af_item, stats, log_prefix="Stargazing")
            state["completed_amount_keys"] = []
            state["active_star"] = ""
            _save_stargazing_state(state)
            reg_on = bool((item.get("regular_upgrades") or {}).get("enabled", False))
            ss_on = bool((item.get("super_star_upgrades") or {}).get("enabled", False))
            if not reg_on and not ss_on:
                self._disable_item(STARGAZING_ITEM)
                self._log("Stargazing 本轮完成：已自动关闭 Stargazing 开关")
            return self._finish_action(name, done)

        # 检查楼层控制权是否已被拖动排在前面的脚本占用
        owner = getattr(self, "_farm_owner_this_round", "")
        if owner and owner != STARGAZING_ITEM:
            self._log("Stargazing 本轮楼层控制权已由 %s 占用，跳过刷星切换" % owner)
            return self._finish_action(name, done)

        picked = self._stargazing_farm_candidates(
            remaining_stars, stats, item, json_fetched_at, state, sg_data,
            owner_name=STARGAZING_ITEM, log_prefix="Stargazing",
        )
        if picked:
            self._record_hits(name, 1)
        return self._finish_action(name, done)

    # ------------------------------------------------------------ 空档辅助：01/31 分重跟 + 分段长按屏幕中心

    def _stargazing_gap_tick(self, remain: float) -> bool:
        """空档主界面空闲时的观星钩子：
        1) 无 Ctrl+F/Ctrl+S 时，每逢设备时间 xx:01 / xx:31 自动重进 Stars 去往目标星；
        2) 勾选了按住屏幕中心且由观星托管刷星时，按 10 秒分段长按 (540, 960)。
        返回 True 表示本 tick 已执行观星动作。
        """
        if self._stop_flag.is_set() or self._round_invalid or self.paused:
            return False

        # 1) 无 Ctrl+F 场景：01 分 / 31 分换层重跟
        active_star = getattr(self, "_stargazing_active_star", "")
        if getattr(self, "_stargazing_needs_rotation_follow", False) and active_star:
            slot, slot_min = current_rotation_slot()
            if slot_min >= 1 and slot != getattr(self, "_stargazing_last_followed_slot", ""):
                self._log("Stargazing 检测到 %s 星星已换层，正在重新前往 %s" % (slot, active_star))
                ok = self._stargazing_goto_or_follow_star(
                    active_star, use_follow=False, log_prefix="Stargazing")
                if ok:
                    self._stargazing_last_followed_slot = slot
                    st = _load_stargazing_state()
                    st["last_rotation_slot"] = slot
                    _save_stargazing_state(st)
                return True

        # 2) 按住屏幕中心（+25% 效率），仅在空档主界面空闲时分段长按
        if (getattr(self, "_stargazing_hold_center_active", False)
                and getattr(self, "_farm_owner_this_round", "") in (STARGAZING_ITEM, "Construct")
                and remain >= 2.0):
            if self._page_state() != "main":
                return False
            seg = min(STARGAZING_HOLD_SEGMENT_SECONDS, max(1.0, float(remain) - 0.5))
            return self._hold_screen_center_segment(seg)
        return False
