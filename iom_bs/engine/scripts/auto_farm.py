# -*- coding: utf-8 -*-
"""AutoFarm 自动刷矿脚本：按队列目标自动读矿车库存、用 V3.4.6 算最佳配置、差量切换并收尾归位。"""

from __future__ import annotations

import json
import os
import time

from ...best_floor import FarmRecommendation, load_best_floor_data, recommend_for_target
from ...config import AUTOFARM_STATE_PATH, GAME_JSON_PATH
from ...game_json import (
    VOID_SUIT_NAME, drone_slot_cap_from_stats, equipped_drones_from_stats,
    format_game_number, load_game_json_cache, owned_drones_from_stats,
    parse_game_number,
)
from ...statues import STAR_INDEX
from ...vision import MINECART_STAR_ROW_START, MINECART_STAR_TAB_IDX, MINECART_VEIN_ROW_START

_WORLD_ORE_START_INDEX = {1: 1, 2: 27, 3: 47, 4: 67}


def _load_autofarm_state(path: str | None = None) -> dict:
    path = AUTOFARM_STATE_PATH if path is None else path
    empty = {
        "active_key": "",
        "started_at": 0.0,
        "completed_keys": [],
        "applied_floor": 0,
        "applied_drones": [],
        "applied_bomb": "",
        "last_applied_at": 0.0,
    }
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
        "active_key": str(raw.get("active_key") or ""),
        "started_at": float(raw.get("started_at", 0.0) or 0.0),
        "completed_keys": [str(x) for x in (raw.get("completed_keys") or []) if isinstance(x, str)],
        "applied_floor": int(raw.get("applied_floor", 0) or 0),
        "applied_drones": [str(x) for x in (raw.get("applied_drones") or []) if isinstance(x, str)],
        "applied_bomb": str(raw.get("applied_bomb") or ""),
        "last_applied_at": float(raw.get("last_applied_at", 0.0) or 0.0),
    }


def _save_autofarm_state(state: dict, path: str | None = None):
    path = AUTOFARM_STATE_PATH if path is None else path
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _entry_key(idx: int, entry: dict) -> str:
    return "%d:%s:%s:%s:%d" % (
        idx, entry.get("kind", ""), entry.get("name", ""),
        entry.get("target", ""), int(entry.get("max_minutes", 0) or 0),
    )


def _minecart_location(kind: str, name: str) -> tuple[int, int] | None:
    """把 Ore / Bar / Vein / Star / Super Star 名称映射到矿车 (tab_idx, row_idx)。"""
    k = str(kind or "ore").lower()
    if k == "super_star" or str(name or "").strip().lower() in ("super star", "super stars"):
        return MINECART_STAR_TAB_IDX, 0
    if k == "star":
        idx = STAR_INDEX.get(name)
        if idx is None:
            return None
        return MINECART_STAR_TAB_IDX, MINECART_STAR_ROW_START + int(idx)
    data = load_best_floor_data()
    if k == "vein":
        vein = data["veins_by_name"].get(name)
        if vein is None:
            return None
        return 0, MINECART_VEIN_ROW_START + int(vein["index"]) - 1
    ore = data["ores_by_name"].get(name)
    if ore is None:
        return None
    world = int(ore["world"])
    start_idx = _WORLD_ORE_START_INDEX.get(world, 1)
    return world, int(ore["index"]) - start_idx


def _resolve_target_drones(preset_drones: list[str], stats: dict) -> list[str]:
    """过滤未拥有套装并按账号实际 drone_count 槽位上限截断。"""
    owned = owned_drones_from_stats(stats)
    cap = drone_slot_cap_from_stats(stats)
    out = []
    for suit in preset_drones or []:
        if suit in owned and suit not in out:
            out.append(suit)
        if len(out) >= cap:
            break
    return out


class AutoFarmScriptMixin:
    """自动刷矿脚本流程（挂机分支）。"""

    def _run_autofarm_action(self, name, item, last_run, done):
        last_run[name] = time.monotonic()
        owner = getattr(self, "_farm_owner_this_round", "")
        if owner and owner != name:
            self._log("AutoFarm 本轮由 %s 托管刷取，跳过手动队列" % owner)
            return self._finish_action(name, done)
        queue = list(item.get("queue") or [])
        if not queue:
            self._log("AutoFarm 队列为空，本轮跳过")
            return self._finish_action(name, done)

        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok or not isinstance((rec.get("data") or {}).get("stats"), dict):
            self._log("AutoFarm 尚无可用游戏 JSON 缓存，本轮跳过")
            return self._finish_action(name, done)
        stats = rec["data"]["stats"]

        state = _load_autofarm_state()
        # 若队列改过导致 completed_keys 与当前队列无关，保留有效项即可
        valid_keys = {_entry_key(i, e) for i, e in enumerate(queue)}
        completed = [k for k in state["completed_keys"] if k in valid_keys]
        state["completed_keys"] = completed
        completed_set = set(completed)

        show_w4 = bool(item.get("show_w4_for_w1_w3", False))
        morph_c = float(item.get("vein_morph_chance", 0.0) or 0.0)
        gold_c = float(item.get("vein_golden_chance", 0.0) or 0.0)
        presets = item.get("drone_presets") or {}

        chosen_idx = None
        chosen_entry = None
        chosen_calc = None

        for idx, entry in enumerate(queue):
            if self._stop_flag.is_set() or self._round_invalid:
                return self._finish_action(name, done)
            key = _entry_key(idx, entry)
            if key in completed_set:
                continue

            kind = str(entry.get("kind") or "ore").lower()
            t_name = str(entry.get("name") or "")
            target_val = parse_game_number(entry.get("target"))
            max_min = max(0, int(entry.get("max_minutes", 0) or 0))

            calc = recommend_for_target(
                stats, kind, t_name, show_w4=show_w4,
                morph_chance=morph_c, golden_chance=gold_c,
            )
            if not calc.unlocked or calc.best_floor is None:
                self._log("AutoFarm 跳过未解锁项 %s：%s" % (t_name, calc.warning or "未解锁"))
                completed_set.add(key)
                state["completed_keys"].append(key)
                _save_autofarm_state(state)
                continue

            # 1) 检查单矿最长挂矿时间（仅针对正在刷的当前项）
            if state["active_key"] == key and max_min > 0 and state["started_at"] > 0:
                elapsed_min = (time.time() - state["started_at"]) / 60.0
                if elapsed_min >= max_min:
                    self._log("AutoFarm %s 已挂满 %.0f/%d 分钟，切换下一项"
                              % (t_name, elapsed_min, max_min))
                    completed_set.add(key)
                    state["completed_keys"].append(key)
                    state["active_key"] = ""
                    state["started_at"] = 0.0
                    _save_autofarm_state(state)
                    continue

            # 2) 若设了目标数量，打开右上角矿车查精确持有量
            if target_val is not None and target_val > 0:
                loc = _minecart_location(kind, t_name)
                if loc is not None:
                    cur_val, err = self._read_minecart_holding(kind, t_name, loc[0], loc[1])
                    if err:
                        self._log("AutoFarm %s %s，本轮保持当前配置继续挂机" % (t_name, err))
                        # 读不到不误判达标，保留为当前项继续刷
                    elif cur_val is not None:
                        if cur_val >= target_val:
                            self._log("AutoFarm %s 已达标（%s ≥ %s），切换下一项"
                                      % (t_name, format_game_number(cur_val),
                                         format_game_number(target_val)))
                            completed_set.add(key)
                            state["completed_keys"].append(key)
                            if state["active_key"] == key:
                                state["active_key"] = ""
                                state["started_at"] = 0.0
                            _save_autofarm_state(state)
                            continue
                        self._log("AutoFarm %s 进度：%s / %s"
                                  % (t_name, format_game_number(cur_val),
                                     format_game_number(target_val)))

            chosen_idx = idx
            chosen_entry = entry
            chosen_calc = calc
            break

        # 全部队列项都达标 / 超时 / 跳过 → 执行收尾归位并自动关闭 AutoFarm
        if chosen_entry is None:
            self._autofarm_finish_queue(item, stats, state)
            self._record_hits(name, 1)
            return self._finish_action(name, done)

        key = _entry_key(chosen_idx, chosen_entry)
        if state["active_key"] != key:
            state["active_key"] = key
            state["started_at"] = time.time()
            _save_autofarm_state(state)

        kind = str(chosen_entry.get("kind") or "ore").lower()
        t_name = str(chosen_entry.get("name") or "")
        preset_key = ("%s_%s" % (kind, "void" if chosen_calc.use_void else "no_void"))
        raw_preset = list(presets.get(preset_key) or [])
        if chosen_calc.use_void and VOID_SUIT_NAME not in raw_preset and raw_preset:
            raw_preset.append(VOID_SUIT_NAME)
        target_drones = _resolve_target_drones(raw_preset, stats)
        target_floor = int(chosen_calc.best_floor)
        target_bomb = str(chosen_calc.recommended_bomb)

        if hasattr(self, "_maybe_switch_contract"):
            self._maybe_switch_contract(
                "mining",
                bool(item.get("switch_contract_before_farm", False)),
                log_prefix="AutoFarm",
            )
        changed = self._autofarm_apply_setup(
            target_floor=target_floor,
            target_drones=target_drones,
            target_bomb=target_bomb,
            stats=stats,
            json_fetched_at=float(rec.get("fetched_at", 0.0) or 0.0),
            state=state,
        )
        self._farm_owner_this_round = name
        if changed:
            self._record_hits(name, 1)
            self._log("AutoFarm 本轮完成：已切换为 %s（第 %d 层 / %s）"
                      % (t_name, target_floor, target_bomb))
        else:
            self._log("AutoFarm 本轮完成：%s 配置已就位（第 %d 层），继续挂机"
                      % (t_name, target_floor))
        return self._finish_action(name, done)

    def _autofarm_apply_setup(self, *, target_floor: int, target_drones: list[str],
                              target_bomb: str, stats: dict,
                              json_fetched_at: float, state: dict) -> bool:
        """按需差量应用 (楼层, 无人机 Suits, Auto-Bomb)，返回是否有实际切换。"""
        changed = False
        fresh_json = json_fetched_at > float(state.get("last_applied_at", 0.0) or 0.0)
        json_floor = int(float(stats.get("current_floor", 0) or 0))
        cur_floor = (json_floor if (fresh_json and json_floor > 0)
                     else (state["applied_floor"] or json_floor))

        if target_floor > 0 and cur_floor != target_floor:
            if self._switch_floor(target_floor):
                state["applied_floor"] = target_floor
                changed = True

        if target_drones:
            json_drones = equipped_drones_from_stats(stats)
            cur_drones = (json_drones if (fresh_json and json_drones)
                          else (state["applied_drones"] or json_drones))
            if set(cur_drones) != set(target_drones):
                if self._switch_drone_suits(target_drones):
                    state["applied_drones"] = list(target_drones)
                    changed = True

        if target_bomb and state["applied_bomb"] != target_bomb:
            if self._switch_auto_bomb(target_bomb):
                state["applied_bomb"] = target_bomb
                changed = True

        if changed:
            state["last_applied_at"] = time.time()
            _save_autofarm_state(state)
        return changed

    def _autofarm_apply_target(self, kind: str, target_name: str, stats: dict,
                               af_item: dict, json_fetched_at: float, *,
                               calc: FarmRecommendation | None = None) -> tuple[FarmRecommendation, bool]:
        """按 AutoFarm 的 V3.4.6 选项与 4 档无人机预设，为任意目标应用最佳刷矿配置。"""
        k = str(kind or "ore").lower()
        if calc is None:
            calc = recommend_for_target(
                stats, k, target_name,
                show_w4=bool((af_item or {}).get("show_w4_for_w1_w3", False)),
                morph_chance=float((af_item or {}).get("vein_morph_chance", 0.0) or 0.0),
                golden_chance=float((af_item or {}).get("vein_golden_chance", 0.0) or 0.0),
            )
        if not calc.unlocked or calc.best_floor is None:
            return calc, False
        presets = (af_item or {}).get("drone_presets") or {}
        preset_key = "%s_%s" % (k, "void" if calc.use_void else "no_void")
        raw_preset = list(presets.get(preset_key) or [])
        if calc.use_void and VOID_SUIT_NAME not in raw_preset and raw_preset:
            raw_preset.append(VOID_SUIT_NAME)
        target_drones = _resolve_target_drones(raw_preset, stats)
        state = _load_autofarm_state()
        changed = self._autofarm_apply_setup(
            target_floor=int(calc.best_floor),
            target_drones=target_drones,
            target_bomb=str(calc.recommended_bomb),
            stats=stats,
            json_fetched_at=json_fetched_at,
            state=state,
        )
        return calc, changed

    def _autofarm_apply_finish_default(self, af_item: dict, stats: dict, *,
                                       log_prefix: str = "AutoFarm") -> bool:
        """按 AutoFarm 的 finish_default 归位日常默认配置（供 AutoFarm / Construct 共用）。"""
        fin = (af_item or {}).get("finish_default") or {}
        if not bool(fin.get("enabled", True)):
            return False
        def_floor = int(fin.get("floor", 1) or 1)
        def_drones = _resolve_target_drones(list(fin.get("drones") or []), stats)
        def_bomb = str(fin.get("auto_bomb") or "")
        self._log("%s 正在归位日常默认配置（第 %d 层 / %s）"
                  % (log_prefix, def_floor, def_bomb or "保持原炸弹"))
        state = _load_autofarm_state()
        return self._autofarm_apply_setup(
            target_floor=def_floor,
            target_drones=def_drones,
            target_bomb=def_bomb,
            stats=stats,
            json_fetched_at=0.0,
            state=state,
        )

    def _autofarm_finish_queue(self, item: dict, stats: dict, state: dict):
        """队列全部完成：按 finish_default 归位默认配置，清空完成记录并关闭 AutoFarm 开关。"""
        self._log("AutoFarm 全部刷矿队列目标已达成！")
        self._autofarm_apply_finish_default(item, stats, log_prefix="AutoFarm")
        # 清空完成标记，方便用户下次手动重新开启时从头跑新队列
        state["active_key"] = ""
        state["started_at"] = 0.0
        state["completed_keys"] = []
        _save_autofarm_state(state)
        self._disable_item("AutoFarm")
        self._log("AutoFarm 本轮完成：已自动关闭 AutoFarm 开关")
