# -*- coding: utf-8 -*-
"""可复用的游戏动作原语：轮前导出游戏 JSON、矿车读量、切楼层、切无人机 Suits、切 Auto-Bomb。

设计成独立 Mixin，供 AutoFarm 及后续观星等策略模块共用，不绑定具体业务策略。
"""

from __future__ import annotations

import time

from ...codes import format_clock
from ...config import BOMB_CELLS, GAME_JSON_PATH
from ...game_json import (
    DRONE_SUIT_INDEX, GAME_JSON_RETRY_SECONDS,
    clamp_json_interval, load_game_json_cache,
    read_windows_clipboard, save_game_json_cache,
    validate_game_stats_payload, write_windows_clipboard,
)
from ...vision import (
    BOMB_AUTO_POS, BOMB_PANEL_TOGGLE_POS,
    CONSTRUCT_ENTRY_POS, CONSTRUCT_MENU_POS, CONSTRUCT_STATUES_POS,
    CRAFT_ALL_POS, CRAFT_ENTRY_POS, CRAFT_MAX_POS, CRAFT_MENU_POS,
    DRONE_ENTRY_POS, DRONE_MENU_POS,
    DRONE_SUIT_DX, DRONE_SUIT_DY, DRONE_SUIT_H, DRONE_SUIT_W,
    DRONE_SUIT_X0, DRONE_SUIT_Y0, DRONE_SUITS_TAB_POS,
    EVENT_EXIT_POS, FLOOR_BTN_POS, FLOOR_CLOSE_POS,
    FLOOR_GRID_DY, FLOOR_GRID_X, FLOOR_GRID_Y0, FLOOR_WORLD_POS,
    MAIN_AUTO_POS, MINECART_CLOSE_POS, MINECART_ENTRY_POS,
    MINECART_TAB_DX, MINECART_TAB_X0, MINECART_TAB_Y,
    STATS_ENTRY_POS, STATS_EXPORT_POS, STATS_MENU_POS,
    STATS_SCROLL_END, STATS_SCROLL_START, STATS_SCROLL_TIMES,
    STATUE_ACTION_POS,
)

_BOMB_POS_MAP = dict(BOMB_CELLS)
_WORLD_FLOOR_START = {1: 1, 2: 43, 3: 73, 4: 103}


def floor_to_world_and_pos(floor: int) -> tuple[int, tuple[int, int]]:
    """把 1..132 层号映射为 (world 1..4, 弹窗内按钮基准坐标)。"""
    f = max(1, min(132, int(floor)))
    world = 1 if f <= 42 else (2 if f <= 72 else (3 if f <= 102 else 4))
    start = _WORLD_FLOOR_START[world]
    offset = f - start
    x = FLOOR_GRID_X[offset % 2]
    y = FLOOR_GRID_Y0 + FLOOR_GRID_DY * (offset // 2)
    return world, (x, y)


def drone_suit_center(suit_name: str) -> tuple[int, int] | None:
    """返回 Suits 网格中某套装的点击中心（基准 1080×1920）。"""
    idx = DRONE_SUIT_INDEX.get(suit_name)
    if idx is None:
        return None
    x = DRONE_SUIT_X0 + DRONE_SUIT_DX * (idx % 5) + DRONE_SUIT_W // 2
    y = DRONE_SUIT_Y0 + DRONE_SUIT_DY * (idx // 5) + DRONE_SUIT_H // 2
    return (x, y)


class GameActionsMixin:
    """底层游戏交互原语（均遵循：动作前保前台、失败强制截图、绝不阻塞主循环）。"""

    def _restore_game_json_gate(self):
        """启动时从 logs\\game-stats.json 恢复下次更新时间（重启续期）。"""
        self._game_json_ready_at = 0.0
        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok:
            return
        remain = float(rec.get("next_update_at") or 0.0) - time.time()
        remain = min(remain, 1440 * 60.0)
        if remain > 0:
            self._game_json_ready_at = time.monotonic() + remain
            self._log("游戏JSON 距离下次更新还有 %.0f 分钟（%s）"
                      % (remain / 60.0, format_clock(rec["next_update_at"])))

    def _game_json_cfg(self) -> tuple[bool, int]:
        with self._lock:
            gj = dict(self._cfg.get("game_json") or {})
        return bool(gj.get("enabled", False)), clamp_json_interval(gj.get("interval_minutes", 30))

    def _maybe_sync_game_json_before_round(self):
        """每轮主循环开始前检查是否需要刷新共享游戏 JSON；未到期直接跳过零开销。"""
        enabled, interval_min = self._game_json_cfg()
        with self._lock:
            scripts_items = ((self._cfg.get("scripts") or {}).get("items") or {})
            top_items = (self._cfg.get("items") or {})
            need_cache_enabled = any(
                bool(scripts_items.get(k, {}).get("enabled", False))
                or bool(top_items.get(k, {}).get("enabled", False))
                for k in ("AutoFarm", "Construct")
            )
        _, has_cache = load_game_json_cache(GAME_JSON_PATH)
        # 仅当用户开启了定时抓取，或者启用了 AutoFarm / Construct 且尚无任何缓存时触发
        if not enabled and not (need_cache_enabled and not has_cache):
            return
        if time.monotonic() < getattr(self, "_game_json_ready_at", 0.0):
            return
        self._sync_game_json(interval_min)

    def _sync_game_json(self, interval_minutes: int) -> bool:
        """进 Stats → 滚底 → 双击 Export → 双保险读剪贴板 → 落盘。失败 5 分钟后重试。"""
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main("游戏JSON"):
            self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
            return False
        if not self._recovery.guard_foreground("游戏JSON"):
            return False

        self._log("游戏JSON 开始导出最新存档数据")
        # 提前备份 Windows 剪贴板，若走降级通道则读完立即还原
        orig_clip, orig_clip_ok = read_windows_clipboard()
        exported_raw = ""
        try:
            self._click(*self._scale_point(STATS_MENU_POS))
            if not self._sleep(0.8):
                return False
            self._click(*self._scale_point(STATS_ENTRY_POS), press_ms=150)
            if not self._sleep(1.0):
                return False
            start_pt = self._scale_point(STATS_SCROLL_START)
            end_pt = self._scale_point(STATS_SCROLL_END)
            for _ in range(STATS_SCROLL_TIMES):
                if self._stop_flag.is_set() or self._round_invalid:
                    return False
                self._device.drag(start_pt, end_pt, duration=0.38)
                if not self._sleep(0.42):
                    return False

            frame = self._grab_checked(0.5)
            btn_state = self._recognizer.stats_export_state(frame) if frame is not None else "none"
            if btn_state == "none":
                # 再多滑一次兜底
                self._device.drag(start_pt, end_pt, duration=0.38)
                if not self._sleep(0.45):
                    return False
                frame = self._grab_checked(0.5)
                btn_state = self._recognizer.stats_export_state(frame) if frame is not None else "none"
            if btn_state == "none":
                shot = self._recognizer.save_shot(frame, "GameJSON export btn miss", force=True)
                self._log("游戏JSON 导出失败：未在 Stats 底部识别到 Export 按钮%s"
                          % ((" ｜ 截图：" + shot) if shot else ""))
                self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
                return False

            exp_pt = self._scale_point(STATS_EXPORT_POS)
            if btn_state == "red":
                self._click(*exp_pt, press_ms=140)
                if not self._sleep(0.5):
                    return False
            self._click(*exp_pt, press_ms=140)
            if not self._sleep(0.8):
                return False

            # 双保险读取：1) 优先纯 ADB 读安卓剪贴板；2) 降级读 Windows 同步剪贴板并立即还原
            adb_text = self._device.read_clipboard_adb()
            if adb_text:
                exported_raw = adb_text
            else:
                win_text, win_ok = read_windows_clipboard()
                if win_ok and win_text:
                    exported_raw = win_text
                if orig_clip_ok:
                    write_windows_clipboard(orig_clip)
        finally:
            if not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(EVENT_EXIT_POS))
                self._sleep(0.7)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)

        data, err = validate_game_stats_payload(exported_raw)
        if data is None:
            frame = self._grab_checked(0.3)
            shot = self._recognizer.save_shot(frame, "GameJSON clipboard invalid", force=True)
            self._log("游戏JSON 导出失败：%s（5 分钟后重试）%s"
                      % (err or "剪贴板为空", (" ｜ 截图：" + shot) if shot else ""))
            self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
            return False

        now = time.time()
        interval_sec = clamp_json_interval(interval_minutes) * 60.0
        next_at = now + interval_sec
        if not save_game_json_cache(GAME_JSON_PATH, data, fetched_at=now, next_update_at=next_at):
            self._log("游戏JSON 写入磁盘失败（5 分钟后重试）")
            self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
            return False

        self._game_json_ready_at = time.monotonic() + interval_sec
        st = data.get("stats") or {}
        self._log("游戏JSON 更新完成（%s，当前第 %d 层，下次更新 %s）"
                  % (data.get("version") or "?",
                     int(float(st.get("current_floor", 0) or 0)),
                     format_clock(next_at)))
        return True

    def _ensure_auto_floor_off(self) -> bool:
        """检测主界面右侧 Auto 自动推层开关，亮绿即点一次关闭。"""
        frame = self._grab_checked(0.4)
        if frame is None:
            return False
        if not self._recognizer.main_auto_floor_on(frame):
            return True
        self._click(*self._scale_point(MAIN_AUTO_POS))
        self._log("AutoFarm 检测到右侧 Auto 自动推层开启，已点击关闭")
        if not self._sleep(0.5):
            return False
        after = self._grab_checked(0.4)
        if after is not None and self._recognizer.main_auto_floor_on(after):
            self._click(*self._scale_point(MAIN_AUTO_POS))
            self._sleep(0.4)
        return True

    def _switch_floor(self, target_floor: int) -> bool:
        """从主界面切换到目标楼层（1..132）；切层前先关闭右侧 Auto。"""
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main("AutoFarm"):
            return False
        self._ensure_auto_floor_off()
        world, floor_pt = floor_to_world_and_pos(target_floor)
        self._click(*self._scale_point(FLOOR_BTN_POS))
        if not self._sleep(0.75):
            return False
        frame = self._grab_checked(0.4)
        cur_world = self._recognizer.floor_popup_world(frame) if frame is not None else None
        if cur_world is None:
            shot = self._recognizer.save_shot(frame, "AutoFarm floor popup fail", force=True)
            self._log("AutoFarm 切楼层失败：未打开楼层弹窗%s"
                      % ((" ｜ 截图：" + shot) if shot else ""))
            self._back_to_main(quiet=True)
            return False
        if cur_world != world:
            self._click(*self._scale_point(FLOOR_WORLD_POS[world]))
            if not self._sleep(0.6):
                return False
        self._click(*self._scale_point(floor_pt))
        if not self._sleep(0.7):
            return False
        # 单击楼层按钮会自动关弹窗；若弹窗仍在则手动点 X 退出
        after = self._grab_checked(0.3)
        if after is not None and self._recognizer.floor_popup_world(after) is not None:
            self._click(*self._scale_point(FLOOR_CLOSE_POS))
            self._sleep(0.5)
            shot = self._recognizer.save_shot(after, "AutoFarm floor tap fail", force=True)
            self._log("AutoFarm 切到第 %d 层未生效（可能未解锁）%s"
                      % (int(target_floor), (" ｜ 截图：" + shot) if shot else ""))
            return False
        self._log("AutoFarm 已切换至第 %d 层（World %d）" % (int(target_floor), world))
        return True

    def _switch_drone_suits(self, target_suits: list[str]) -> bool:
        """进 Drone → Suits 页，差量切换无人机配置（先卸多余，再装缺少，每步白框复核）。"""
        want = [s for s in target_suits if s in DRONE_SUIT_INDEX]
        if not want:
            return True
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main("AutoFarm"):
            return False

        try:
            self._click(*self._scale_point(DRONE_MENU_POS))
            if not self._sleep(0.8):
                return False
            self._click(*self._scale_point(DRONE_ENTRY_POS))
            if not self._sleep(0.8):
                return False
            self._click(*self._scale_point(DRONE_SUITS_TAB_POS))
            if not self._sleep(0.85):
                return False

            frame = self._grab_checked(0.5)
            if frame is None:
                return False
            current = self._recognizer.read_drone_suits_equipped(frame)
            want_set = set(want)
            cur_set = set(current)
            if cur_set == want_set:
                self._log("AutoFarm 无人机 Suits 已与目标一致，无需切换")
                return True

            # 先卸多余
            to_remove = [s for s in current if s not in want_set]
            for suit in to_remove:
                if self._stop_flag.is_set() or self._round_invalid:
                    return False
                pt = drone_suit_center(suit)
                if pt is None:
                    continue
                self._click(*self._scale_point(pt))
                if not self._sleep(0.45):
                    return False

            # 再装缺少
            to_add = [s for s in want if s not in cur_set]
            for suit in to_add:
                if self._stop_flag.is_set() or self._round_invalid:
                    return False
                pt = drone_suit_center(suit)
                if pt is None:
                    continue
                self._click(*self._scale_point(pt))
                if not self._sleep(0.45):
                    return False

            # 白框复核一次，未装上的补点一次
            check = self._grab_checked(0.4)
            after = self._recognizer.read_drone_suits_equipped(check) if check is not None else []
            after_set = set(after)
            if after_set != want_set:
                for suit in [s for s in after if s not in want_set]:
                    pt = drone_suit_center(suit)
                    if pt:
                        self._click(*self._scale_point(pt))
                        self._sleep(0.4)
                for suit in [s for s in want if s not in after_set]:
                    pt = drone_suit_center(suit)
                    if pt:
                        self._click(*self._scale_point(pt))
                        self._sleep(0.4)
                check = self._grab_checked(0.4)
                after = self._recognizer.read_drone_suits_equipped(check) if check is not None else []
                after_set = set(after)

            if after_set != want_set:
                shot = self._recognizer.save_shot(check, "AutoFarm drone suits mismatch", force=True)
                self._log("AutoFarm 无人机配置复核不一致（目标 %s / 实际 %s）%s"
                          % ("+".join(want), "+".join(after) or "空",
                             (" ｜ 截图：" + shot) if shot else ""))
                return False

            self._log("AutoFarm 无人机配置已切换：%s" % "、".join(want))
            return True
        finally:
            if not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(EVENT_EXIT_POS))
                self._sleep(0.7)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)

    def _switch_auto_bomb(self, bomb_name: str) -> bool:
        """打开 Bomb 面板，将游戏内置 Auto-Bomb 切换为指定炸弹并确认开启（绿 Stop）。"""
        cell_pt = _BOMB_POS_MAP.get(bomb_name)
        if cell_pt is None:
            self._log("AutoFarm 未知目标炸弹：%s" % bomb_name)
            return False
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main("AutoFarm"):
            return False

        opened = False
        try:
            self._click(*self._scale_point(BOMB_PANEL_TOGGLE_POS))
            if not self._sleep(0.75):
                return False
            opened = True
            self._click(*self._scale_point(cell_pt))
            if not self._sleep(0.5):
                return False

            frame = self._grab_checked(0.4)
            state = self._recognizer.bomb_auto_state(frame) if frame is not None else "unknown"
            if state == "unknown":
                shot = self._recognizer.save_shot(frame, "AutoFarm bomb auto unknown", force=True)
                self._log("AutoFarm 切换 Auto-Bomb 失败：未识别到左上 Auto/Stop 按钮%s"
                          % ((" ｜ 截图：" + shot) if shot else ""))
                return False

            auto_pt = self._scale_point(BOMB_AUTO_POS)
            if state == "on":
                # 先停掉当前 Auto-Bomb（绿 Stop -> 红 Auto），再在选中目标炸弹态下重新点开
                self._click(*auto_pt)
                if not self._sleep(0.45):
                    return False
                self._click(*auto_pt)
                if not self._sleep(0.5):
                    return False
            else:
                self._click(*auto_pt)
                if not self._sleep(0.5):
                    return False

            after = self._grab_checked(0.4)
            after_state = self._recognizer.bomb_auto_state(after) if after is not None else "unknown"
            if after_state != "on":
                shot = self._recognizer.save_shot(after, "AutoFarm bomb auto fail", force=True)
                self._log("AutoFarm 切换 Auto-Bomb 未生效（目标 %s，按钮态 %s）%s"
                          % (bomb_name, after_state, (" ｜ 截图：" + shot) if shot else ""))
                return False
            self._log("AutoFarm 游戏内 Auto-Bomb 已切换为 %s" % bomb_name)
            return True
        finally:
            if opened and not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(BOMB_PANEL_TOGGLE_POS))
                self._sleep(0.6)

    def _read_minecart_holding(self, kind: str, name: str,
                               tab_idx: int, row_idx: int) -> tuple[float | None, str]:
        """打开右上角矿车 → 切目标页签 → OCR 读指定行持有量 → 关闭矿车。"""
        if self._stop_flag.is_set() or self._round_invalid:
            return None, "已中止"
        if not self._ensure_main("AutoFarm"):
            return None, "不在主界面"

        opened = False
        try:
            self._click(*self._scale_point(MINECART_ENTRY_POS))
            if not self._sleep(0.8):
                return None, "已中止"
            opened = True
            tab_x = MINECART_TAB_X0 + MINECART_TAB_DX * int(tab_idx)
            self._click(*self._scale_point((tab_x, MINECART_TAB_Y)))
            if not self._sleep(0.65):
                return None, "已中止"
            frame = self._grab_checked(0.4)
            if frame is None:
                return None, "截不到图"
            val, raw_name, raw_val = self._recognizer.read_minecart_holding(
                frame, kind, name, row_idx)
            if val is None:
                # 隔一拍再试一次（防切换动画未落定）
                if self._sleep(0.45):
                    frame = self._grab_checked(0.4)
                    if frame is not None:
                        val, raw_name, raw_val = self._recognizer.read_minecart_holding(
                            frame, kind, name, row_idx)
            if val is None:
                shot = self._recognizer.save_shot(
                    frame, "AutoFarm minecart unread", force=True)
                return None, ("矿车读数失败（行名=%r 数值=%r）%s"
                              % (raw_name, raw_val, (" ｜ 截图：" + shot) if shot else ""))
            return val, ""
        finally:
            if opened and not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(MINECART_CLOSE_POS))
                self._sleep(0.6)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)

    def _read_top_gems(self, frame=None) -> tuple[float | None, str]:
        """读取主界面顶栏钻石数量（零切页），返回 (数值或None, OCR原始串)。"""
        if frame is None:
            frame = self._grab_checked(0.4)
        if frame is None:
            return None, ""
        val, raw = self._recognizer.read_top_gems(frame)
        if val is None and self._sleep(0.35):
            retry = self._grab_checked(0.4)
            if retry is not None:
                val, raw = self._recognizer.read_top_gems(retry)
        return val, raw

    def _read_minecart_batch(self, requests: list[tuple[str, str, int, int]], *,
                             log_prefix: str = "Construct") -> tuple[dict[tuple[str, str], float | None], str]:
        """一次打开矿车，按页签分组批量读取多项持有量后再关闭。

        requests: [(kind, name, tab_idx, row_idx), ...]，kind 为 ore / bar / vein / star。
        返回 ({(kind, name): 数值或None}, 错误摘要)。
        """
        if not requests:
            return {}, ""
        if self._stop_flag.is_set() or self._round_invalid:
            return {}, "已中止"
        if not self._ensure_main(log_prefix):
            return {}, "不在主界面"

        by_tab: dict[int, list[tuple[str, str, int]]] = {}
        for kind, name, tab_idx, row_idx in requests:
            by_tab.setdefault(int(tab_idx), []).append((str(kind).lower(), str(name), int(row_idx)))

        results: dict[tuple[str, str], float | None] = {}
        opened = False
        try:
            self._click(*self._scale_point(MINECART_ENTRY_POS))
            if not self._sleep(0.8):
                return results, "已中止"
            opened = True
            for tab_idx in sorted(by_tab.keys()):
                if self._stop_flag.is_set() or self._round_invalid:
                    return results, "已中止"
                tab_x = MINECART_TAB_X0 + MINECART_TAB_DX * int(tab_idx)
                self._click(*self._scale_point((tab_x, MINECART_TAB_Y)))
                if not self._sleep(0.65):
                    return results, "已中止"
                frame = self._grab_checked(0.4)
                if frame is None:
                    for k, nm, _r in by_tab[tab_idx]:
                        results[(k, nm)] = None
                    continue
                pending = []
                for k, nm, r_idx in by_tab[tab_idx]:
                    val, _rn, _rv = self._recognizer.read_minecart_holding(frame, k, nm, r_idx)
                    if val is None:
                        pending.append((k, nm, r_idx))
                    else:
                        results[(k, nm)] = val
                if pending and self._sleep(0.45):
                    retry = self._grab_checked(0.4)
                    if retry is not None:
                        for k, nm, r_idx in pending:
                            val, _rn, _rv = self._recognizer.read_minecart_holding(retry, k, nm, r_idx)
                            results[(k, nm)] = val
                    else:
                        for k, nm, _r in pending:
                            results[(k, nm)] = None
                elif pending:
                    for k, nm, _r in pending:
                        results[(k, nm)] = None
            return results, ""
        finally:
            if opened and not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(MINECART_CLOSE_POS))
                self._sleep(0.6)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)

    def _craft_all_bars(self, log_prefix: str = "Construct") -> bool:
        """进 Craft 页 → 确保 Max 选中 → 双击 Craft All 合成矿锭 → 退回主界面。"""
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main(log_prefix):
            return False
        if not self._recovery.guard_foreground(log_prefix):
            return False

        entered = False
        try:
            self._click(*self._scale_point(CRAFT_MENU_POS))
            if not self._sleep(0.8):
                return False
            self._click(*self._scale_point(CRAFT_ENTRY_POS), press_ms=150)
            if not self._sleep(0.9):
                return False
            entered = True

            frame = self._grab_checked(0.4)
            if frame is None:
                return False
            if not self._recognizer.craft_max_selected(frame):
                self._click(*self._scale_point(CRAFT_MAX_POS))
                if not self._sleep(0.45):
                    return False
                frame = self._grab_checked(0.4)
                if frame is None:
                    return False

            btn_state = self._recognizer.craft_all_state(frame)
            if btn_state == "none":
                shot = self._recognizer.save_shot(frame, "Construct craft all miss", force=True)
                self._log("%s 未识别到 Craft All 按钮%s"
                          % (log_prefix, (" ｜ 截图：" + shot) if shot else ""))
                return False

            craft_pt = self._scale_point(CRAFT_ALL_POS)
            if btn_state == "red":
                self._click(*craft_pt, press_ms=140)
                if not self._sleep(0.45):
                    return False
            self._click(*craft_pt, press_ms=140)
            if not self._sleep(0.8):
                return False
            self._log("%s 已执行 Craft All（Max）合成矿锭" % log_prefix)
            return True
        finally:
            if entered and not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(EVENT_EXIT_POS))
                self._sleep(0.7)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)

    def _build_next_statue(self, step_label: str = "") -> bool:
        """进 Construct → Statues → 核对行动按钮亮红 → 点击建造/镀金/白金化 → 退回主界面。"""
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main("Construct"):
            return False
        if not self._recovery.guard_foreground("Construct"):
            return False

        entered = False
        try:
            self._click(*self._scale_point(CONSTRUCT_MENU_POS))
            if not self._sleep(0.8):
                return False
            self._click(*self._scale_point(CONSTRUCT_ENTRY_POS), press_ms=150)
            if not self._sleep(0.9):
                return False
            entered = True
            self._click(*self._scale_point(CONSTRUCT_STATUES_POS), press_ms=140)
            if not self._sleep(0.9):
                return False

            frame = self._grab_checked(0.5)
            if frame is None:
                return False
            ready = self._recognizer.statue_button_ready(frame)
            if not ready and self._sleep(0.5):
                frame = self._grab_checked(0.4)
                ready = (self._recognizer.statue_button_ready(frame)
                         if frame is not None else False)
            if not ready:
                shot = self._recognizer.save_shot(
                    frame, "Construct statue button not ready", force=True)
                self._log("Construct %s 按钮非亮红可点态，取消点击%s"
                          % (step_label or "下一座雕像",
                             (" ｜ 截图：" + shot) if shot else ""))
                return False

            self._click(*self._scale_point(STATUE_ACTION_POS), press_ms=160)
            if not self._sleep(0.9):
                return False
            self._log("Construct 已点击建造 %s" % (step_label or "下一座雕像"))
            return True
        finally:
            if entered and not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(EVENT_EXIT_POS))
                self._sleep(0.75)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)
