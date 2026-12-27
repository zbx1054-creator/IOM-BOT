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
from ...stargazing import detect_rotation_from_floor
from ...statues import STAR_INDEX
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
    STARGAZING_BLACK_HOLE_FEED_POS, STARGAZING_ENTRY_POS,
    STARGAZING_HOLD_CENTER_POS, STARGAZING_MENU_POS, STARGAZING_SCROLL_DOWN,
    STARGAZING_SCROLL_UP, STARGAZING_TAB_POS, STARGAZING_WISH_POS,
    STARGAZING_WISH_ROTATION_POS,
    STATS_ENTRY_POS, STATS_EXPORT_POS, STATS_MENU_POS,
    STATS_SCROLL_END, STATS_SCROLL_START, STATS_SCROLL_TIMES,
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
        if getattr(self, "_force_game_json_sync", False):
            self._run_forced_game_json_sync()
            return
        enabled, interval_min = self._game_json_cfg()
        with self._lock:
            scripts_items = ((self._cfg.get("scripts") or {}).get("items") or {})
            top_items = (self._cfg.get("items") or {})
            need_cache_enabled = any(
                bool(scripts_items.get(k, {}).get("enabled", False))
                or bool(top_items.get(k, {}).get("enabled", False))
                for k in ("AutoFarm", "Construct", "Stargazing")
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
        self._last_game_json_error = ""
        self._last_game_json_summary = ""
        if self._stop_flag.is_set() or self._round_invalid:
            self._last_game_json_error = "已中止"
            return False
        if not self._ensure_main("游戏JSON"):
            self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
            self._last_game_json_error = "未能回到游戏主界面"
            return False
        if not self._recovery.guard_foreground("游戏JSON"):
            self._last_game_json_error = "游戏未处于前台"
            return False

        self._log("游戏JSON 开始导出最新存档数据")
        # 提前备份 Windows 剪贴板，若走降级通道则读完立即还原
        orig_clip, orig_clip_ok = read_windows_clipboard()
        orig_is_json = bool(orig_clip_ok and orig_clip
                            and validate_game_stats_payload(orig_clip)[0] is not None)
        exported_raw = ""
        try:
            self._click(*self._scale_point(STATS_MENU_POS))
            if not self._sleep(0.8):
                self._last_game_json_error = "已中止"
                return False
            self._click(*self._scale_point(STATS_ENTRY_POS), press_ms=150)
            if not self._sleep(1.0):
                self._last_game_json_error = "已中止"
                return False
            start_pt = self._scale_point(STATS_SCROLL_START)
            end_pt = self._scale_point(STATS_SCROLL_END)
            for _ in range(STATS_SCROLL_TIMES):
                if self._stop_flag.is_set() or self._round_invalid:
                    self._last_game_json_error = "已中止"
                    return False
                self._device.drag(start_pt, end_pt, duration=0.38)
                if not self._sleep(0.42):
                    self._last_game_json_error = "已中止"
                    return False

            frame = self._grab_checked(0.5)
            btn_state = self._recognizer.stats_export_state(frame) if frame is not None else "none"
            if btn_state == "none":
                # 再多滑一次兜底
                self._device.drag(start_pt, end_pt, duration=0.38)
                if not self._sleep(0.45):
                    self._last_game_json_error = "已中止"
                    return False
                frame = self._grab_checked(0.5)
                btn_state = self._recognizer.stats_export_state(frame) if frame is not None else "none"
            if btn_state == "none":
                shot = self._recognizer.save_shot(frame, "GameJSON export btn miss", force=True)
                self._log("游戏JSON 导出失败：未在 Stats 底部识别到 Export 按钮%s"
                          % ((" ｜ 截图：" + shot) if shot else ""))
                self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
                self._last_game_json_error = "未在 Stats 底部识别到 Export 按钮"
                return False

            exp_pt = self._scale_point(STATS_EXPORT_POS)
            if btn_state == "red":
                self._click(*exp_pt, press_ms=140)
                if not self._sleep(0.5):
                    self._last_game_json_error = "已中止"
                    return False
            self._click(*exp_pt, press_ms=140)
            if not self._sleep(0.8):
                self._last_game_json_error = "已中止"
                return False

            # 双保险读取：1) 优先纯 ADB 读安卓剪贴板；2) 降级轮询 Windows 同步剪贴板并立即还原
            adb_text = self._device.read_clipboard_adb()
            if adb_text:
                exported_raw = adb_text
            else:
                try:
                    for attempt in range(5):
                        win_text, win_ok = read_windows_clipboard()
                        if win_ok and win_text:
                            cand, _ = validate_game_stats_payload(win_text)
                            if cand is not None:
                                # 若原剪贴板本身也是旧 JSON，前 3 次等它变化后再采纳
                                if not orig_is_json or win_text != orig_clip or attempt >= 3:
                                    exported_raw = win_text
                                    break
                        if attempt < 4 and not self._sleep(0.4):
                            self._last_game_json_error = "已中止"
                            return False
                finally:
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
            self._last_game_json_error = err or "剪贴板为空或非有效存档 JSON"
            return False

        now = time.time()
        interval_sec = clamp_json_interval(interval_minutes) * 60.0
        next_at = now + interval_sec
        if not save_game_json_cache(GAME_JSON_PATH, data, fetched_at=now, next_update_at=next_at):
            self._log("游戏JSON 写入磁盘失败（5 分钟后重试）")
            self._game_json_ready_at = time.monotonic() + GAME_JSON_RETRY_SECONDS
            self._last_game_json_error = "写入 logs\\game-stats.json 失败"
            return False

        self._game_json_ready_at = time.monotonic() + interval_sec
        st = data.get("stats") or {}
        ver = data.get("version") or "?"
        floor = int(float(st.get("current_floor", 0) or 0))
        self._last_game_json_summary = "%s · 第 %d 层" % (ver, floor)
        self._log("游戏JSON 更新完成（%s，当前第 %d 层，下次更新 %s）"
                  % (ver, floor, format_clock(next_at)))
        notify = getattr(self, "_notify_json_synced", None)
        if callable(notify):
            notify(True, self._last_game_json_summary)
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
            btn_state, btn_pos = self._recognizer.find_statue_button(frame)
            if btn_state == "none" and self._sleep(0.5):
                frame = self._grab_checked(0.4)
                btn_state, btn_pos = (
                    self._recognizer.find_statue_button(frame)
                    if frame is not None else ("none", None)
                )
            if btn_state == "none":
                # Statues 页可能停在顶部导致底部建造栏未完全露出，向上滑一次再复检
                self._device.drag(
                    self._scale_point((540, 1250)),
                    self._scale_point((540, 780)),
                    duration=0.35,
                )
                if self._sleep(0.5):
                    frame = self._grab_checked(0.4)
                    btn_state, btn_pos = (
                        self._recognizer.find_statue_button(frame)
                        if frame is not None else ("none", None)
                    )
            if btn_state == "none" or btn_pos is None:
                shot = self._recognizer.save_shot(
                    frame, "Construct statue button not ready", force=True)
                self._log("Construct %s 按钮非亮红可点态，取消点击%s"
                          % (step_label or "下一座雕像",
                             (" ｜ 截图：" + shot) if shot else ""))
                return False

            action_pt = btn_pos
            if btn_state == "red":
                # 雕像建造/镀金/白金化需双击确认：首击进入待确认态，二击真正建造
                self._click(*action_pt, press_ms=150)
                if not self._sleep(0.45):
                    return False
            self._click(*action_pt, press_ms=150)
            if not self._sleep(0.9):
                return False
            self._log("Construct 已双击确认建造 %s（按钮 %d,%d）"
                      % (step_label or "下一座雕像", action_pt[0], action_pt[1]))
            return True
        finally:
            if entered and not self._stop_flag.is_set() and not self._round_invalid:
                self._click(*self._scale_point(EVENT_EXIT_POS))
                self._sleep(0.75)
                if self._page_state() != "main":
                    self._back_to_main(quiet=True)

    # ------------------------------------------------------------ 合约预留与观星原语

    def _maybe_switch_contract(self, mode: str, enabled: bool, *, log_prefix: str = ""):
        """预留：未来合约（Contracts）模块接入后的自动切换钩子。"""
        if not enabled:
            return
        last_mode = getattr(self, "_last_contract_mode_hint", "")
        if last_mode != mode:
            self._last_contract_mode_hint = mode
            self._log("%s 合约自动切换已预留（目标模式：%s，待合约模块接入后自动执行）"
                      % (log_prefix or "Contracts", mode))

    def _hold_screen_center_segment(self, seconds: float) -> bool:
        """在主界面分段长按屏幕中心（+25% 观星效率），段长受调用方控制以便及时响应暂停/停止。"""
        dur = max(0.5, float(seconds or 0.0))
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        pt = self._scale_point(STARGAZING_HOLD_CENTER_POS)
        try:
            self._device.drag(pt, pt, duration=dur)
            return True
        except Exception:
            return False

    def _stargazing_enter(self, tab: str = "stars", log_prefix: str = "Stargazing") -> bool:
        """从主界面进入 Stargazing 指定子页（stars / upgrades / super_stars / black_hole）。"""
        if self._stop_flag.is_set() or self._round_invalid:
            return False
        if not self._ensure_main(log_prefix):
            return False
        if not self._recovery.guard_foreground(log_prefix):
            return False
        self._click(*self._scale_point(STARGAZING_MENU_POS))
        if not self._sleep(0.8):
            return False
        self._click(*self._scale_point(STARGAZING_ENTRY_POS), press_ms=150)
        if not self._sleep(0.9):
            return False
        tab_pt = STARGAZING_TAB_POS.get(tab)
        if tab_pt is not None:
            self._click(*self._scale_point(tab_pt), press_ms=140)
            if not self._sleep(0.75):
                return False
        return True

    def _stargazing_exit(self):
        if not self._stop_flag.is_set() and not self._round_invalid:
            self._click(*self._scale_point(EVENT_EXIT_POS))
            self._sleep(0.75)
            if self._page_state() != "main":
                self._back_to_main(quiet=True)

    def _stargazing_locate_star_card(self, star_name: str, *, max_scrolls: int = 16) -> tuple[dict | None, object]:
        """在已打开的 Stars 子页滚动定位目标星星卡片，返回 (卡片字典或None, 最后一帧)。"""
        want_idx = STAR_INDEX.get(star_name)
        if want_idx is None:
            return None, None
        down_s, down_e = self._scale_point(STARGAZING_SCROLL_DOWN[0]), self._scale_point(STARGAZING_SCROLL_DOWN[1])
        up_s, up_e = self._scale_point(STARGAZING_SCROLL_UP[0]), self._scale_point(STARGAZING_SCROLL_UP[1])

        last_frame = None
        for _ in range(max_scrolls):
            if self._stop_flag.is_set() or self._round_invalid:
                return None, last_frame
            frame = self._grab_checked(0.45)
            if frame is None:
                return None, None
            last_frame = frame
            cards = self._recognizer.read_visible_star_cards(frame)
            for c in cards:
                if c["name"] == star_name:
                    if c["fully_visible"]:
                        return c, frame
                    # 半露在底部：轻轻向下再滚小半屏
                    self._device.drag(down_s, self._scale_point((540, 960)), duration=0.32)
                    if not self._sleep(0.45):
                        return None, frame
                    frame2 = self._grab_checked(0.4)
                    if frame2 is not None:
                        for c2 in self._recognizer.read_visible_star_cards(frame2):
                            if c2["name"] == star_name:
                                return c2, frame2
                    return c, frame
            if not cards:
                self._device.drag(down_s, down_e, duration=0.38)
            else:
                min_vis = min(c["index"] for c in cards)
                max_vis = max(c["index"] for c in cards)
                if want_idx < min_vis:
                    self._device.drag(up_s, up_e, duration=0.38)
                elif want_idx > max_vis:
                    self._device.drag(down_s, down_e, duration=0.38)
                else:
                    self._device.drag(down_s, self._scale_point((540, 1020)), duration=0.32)
            if not self._sleep(0.48):
                return None, last_frame
        return None, last_frame

    def _stargazing_detect_rotation_and_wish(self, sg_data: dict) -> tuple[str | None, bool]:
        """进 Stars 首屏读取 Aries Sighting 楼层反推 Set A~E，并顺带检测 Wish 按钮（Ctrl+S）。"""
        if not self._stargazing_enter("stars", "Stargazing"):
            return None, False
        try:
            frame = self._grab_checked(0.5)
            if frame is None:
                return None, False
            wish_vis = self._recognizer.stargazing_wish_visible(frame)
            fl = self._recognizer.read_first_star_sighting_floor(frame)
            rot = detect_rotation_from_floor("Aries", fl, sg_data) if fl is not None else None
            if rot is None:
                # 兜底：从首屏识别到的任意一张卡反推
                for c in self._recognizer.read_visible_star_cards(frame):
                    if c.get("sighting_floor") is not None:
                        rot = detect_rotation_from_floor(c["name"], c["sighting_floor"], sg_data)
                        if rot:
                            break
            return rot, wish_vis
        finally:
            self._stargazing_exit()

    def _stargazing_goto_or_follow_star(self, star_name: str, *,
                                        use_follow: bool = False,
                                        wish_rotation: str = "",
                                        target_floor: int | None = None,
                                        log_prefix: str = "Stargazing") -> bool:
        """进入 Stars 页：可选先用 Wish(Ctrl+S) 锁列 → 定位目标星 → 点跟随(Ctrl+F)或上箭头去该星楼层。"""
        if not self._stargazing_enter("stars", log_prefix):
            return False
        try:
            # 1) 若已解锁 Ctrl+S 且指定了目标轮换 Set A~E，先点 Wish 锁定
            if wish_rotation and wish_rotation in STARGAZING_WISH_ROTATION_POS:
                frame = self._grab_checked(0.4)
                if frame is not None and self._recognizer.stargazing_wish_visible(frame):
                    self._click(*self._scale_point(STARGAZING_WISH_POS), press_ms=140)
                    if not self._sleep(0.65):
                        return False
                    self._click(*self._scale_point(STARGAZING_WISH_ROTATION_POS[wish_rotation]), press_ms=140)
                    if not self._sleep(0.55):
                        return False
                    # 再次点击 Wish 按钮关闭弹窗
                    self._click(*self._scale_point(STARGAZING_WISH_POS), press_ms=140)
                    if not self._sleep(0.55):
                        return False
                    self._log("%s Ctrl+S 已锁定轮换 Set %s" % (log_prefix, wish_rotation))

            # 2) 滚动定位目标星卡片
            card, last_frame = self._stargazing_locate_star_card(star_name)
            if card is None:
                shot = self._recognizer.save_shot(
                    last_frame, "Stargazing star card miss", force=True)
                self._log("%s 未在 Stars 页定位到 %s 卡片%s"
                          % (log_prefix, star_name, (" ｜ 截图：" + shot) if shot else ""))
                return False

            # 3) 按技能模式点击跟随（Ctrl+F）或上箭头跳层
            if use_follow:
                self._click(*self._scale_point(card["follow_pos"]), press_ms=150)
                if not self._sleep(0.55):
                    return False
                # 同屏顺便点一次上箭头确保当前立即落到该星楼层
                self._click(*self._scale_point(card["goto_pos"]), press_ms=150)
                if not self._sleep(0.65):
                    return False
                self._log("%s 已开启跟随并前往 %s" % (log_prefix, star_name))
            else:
                self._click(*self._scale_point(card["goto_pos"]), press_ms=150)
                if not self._sleep(0.65):
                    return False
                self._log("%s 已通过上箭头前往 %s 当前楼层" % (log_prefix, star_name))
            return True
        finally:
            self._stargazing_exit()
            # 若通过 Wish 锁定了已知楼层但当前不在该层，顺手关闭主界面 Auto 推层防跑偏
            if not self._stop_flag.is_set() and not self._round_invalid:
                self._ensure_auto_floor_off()
                if target_floor and not use_follow:
                    # 上箭头一般已自动切层，这里不强行二次切层避免多余点击
                    pass

    def _stargazing_buy_star_levels(self, star_name: str, max_clicks: int, *,
                                    log_prefix: str = "Stargazing") -> int:
        """进入 Stars 页定位目标星卡片，右侧按钮亮红时连续升级（最多 max_clicks 次），返回实际点击次数。"""
        limit = max(1, int(max_clicks or 1))
        if not self._stargazing_enter("stars", log_prefix):
            return 0
        bought = 0
        try:
            card, last_frame = self._stargazing_locate_star_card(star_name)
            if card is None:
                shot = self._recognizer.save_shot(
                    last_frame, "Stargazing star upgrade miss", force=True)
                self._log("%s 升级 %s 失败：未定位到卡片%s"
                          % (log_prefix, star_name, (" ｜ 截图：" + shot) if shot else ""))
                return 0
            if card["buy_state"] == "green":
                self._log("%s %s 已满级（Maxed）" % (log_prefix, star_name))
                return 0
            if card["buy_state"] != "red":
                return 0

            buy_pt = self._scale_point(card["buy_pos"])
            for _ in range(limit):
                if self._stop_flag.is_set() or self._round_invalid:
                    break
                self._click(*buy_pt, press_ms=130)
                bought += 1
                if not self._sleep(0.38):
                    break
                frame = self._grab_checked(0.3)
                if frame is None:
                    break
                cards_now = self._recognizer.read_visible_star_cards(frame)
                cur = next((c for c in cards_now if c["name"] == star_name), None)
                if cur is None or cur["buy_state"] != "red":
                    break
            if bought:
                self._log("%s 已升级 %s 共 %d 级" % (log_prefix, star_name, bought))
            return bought
        finally:
            self._stargazing_exit()

    def _stargazing_buy_upgrades(self, targets: list[tuple[str, int]], *,
                                 is_super: bool = False,
                                 log_prefix: str = "Stargazing") -> int:
        """进入 Upgrades 或 Super Stars 子页，按目标列表滚动定位并点击亮红购买按钮。"""
        if not targets:
            return 0
        tab = "super_stars" if is_super else "upgrades"
        if not self._stargazing_enter(tab, log_prefix):
            return 0
        total_bought = 0
        down_s, down_e = self._scale_point(STARGAZING_SCROLL_DOWN[0]), self._scale_point(STARGAZING_SCROLL_DOWN[1])
        up_s, up_e = self._scale_point(STARGAZING_SCROLL_UP[0]), self._scale_point(STARGAZING_SCROLL_UP[1])
        try:
            remaining = {nm: max(1, int(cnt)) for nm, cnt in targets}
            for _scroll in range(14):
                if not remaining or self._stop_flag.is_set() or self._round_invalid:
                    break
                frame = self._grab_checked(0.45)
                if frame is None:
                    break
                cards = self._recognizer.read_visible_upgrade_cards(frame, is_super=is_super)
                acted_on_screen = False
                for card in cards:
                    nm = card["name"]
                    if nm not in remaining:
                        continue
                    if not card["clickable"]:
                        continue
                    if not card["buy_ready"]:
                        remaining.pop(nm, None)
                        continue
                    want_n = remaining[nm]
                    pt = self._scale_point(card["buy_pos"])
                    bought_here = 0
                    for _ in range(want_n):
                        if self._stop_flag.is_set() or self._round_invalid:
                            break
                        self._click(*pt, press_ms=130)
                        bought_here += 1
                        total_bought += 1
                        acted_on_screen = True
                        if not self._sleep(0.38):
                            break
                        chk = self._grab_checked(0.3)
                        if chk is None:
                            break
                        now_cards = self._recognizer.read_visible_upgrade_cards(chk, is_super=is_super)
                        cur = next((c for c in now_cards if c["name"] == nm), None)
                        if cur is None or not cur["buy_ready"]:
                            break
                    remaining.pop(nm, None)
                    if bought_here:
                        self._log("%s 已购买 %s 升级 %s ×%d"
                                  % (log_prefix, "超新星" if is_super else "普通", nm, bought_here))
                    break
                if acted_on_screen:
                    # 买满一项后卡片可能消失重排，重扫当前屏不急着滚
                    continue
                if remaining:
                    # 向下滚一屏继续找；若滑到第 9 屏仍未找到则回滚顶部一次
                    if _scroll == 8:
                        for _ in range(4):
                            self._device.drag(up_s, up_e, duration=0.32)
                            self._sleep(0.35)
                    else:
                        self._device.drag(down_s, down_e, duration=0.38)
                        if not self._sleep(0.48):
                            break
            return total_bought
        finally:
            self._stargazing_exit()

    def _stargazing_read_black_hole(self, log_prefix: str = "Stargazing") -> tuple[list[dict] | None, str]:
        """进入 Stargazing → Black Hole 子页识别当前等级的 3 项随机材料与持有/需求量。"""
        if not self._stargazing_enter("black_hole", log_prefix):
            return None, "无法进入 Black Hole 页面"
        try:
            frame = self._grab_checked(0.5)
            if frame is None:
                return None, "截不到图"
            reqs, err = self._recognizer.read_black_hole_requirements(frame)
            if reqs is None and self._sleep(0.45):
                frame2 = self._grab_checked(0.45)
                if frame2 is not None:
                    frame = frame2
                    reqs, err = self._recognizer.read_black_hole_requirements(frame2)
            if reqs is None:
                shot = self._recognizer.save_shot(
                    frame, "Stargazing blackhole unread", force=True)
                return None, ("%s%s" % (err or "识别失败", (" ｜ 截图：" + shot) if shot else ""))
            return reqs, ""
        finally:
            self._stargazing_exit()

    def _stargazing_feed_black_hole(self, log_prefix: str = "Stargazing") -> bool:
        """进入 Black Hole 子页复核 3 项材料全部达标后点击 Feed 按钮。"""
        if not self._stargazing_enter("black_hole", log_prefix):
            return False
        try:
            frame = self._grab_checked(0.5)
            if frame is None:
                return False
            reqs, err = self._recognizer.read_black_hole_requirements(frame)
            if reqs is None:
                shot = self._recognizer.save_shot(
                    frame, "Stargazing blackhole feed unread", force=True)
                self._log("%s 黑洞喂养前复核失败：%s%s"
                          % (log_prefix, err, (" ｜ 截图：" + shot) if shot else ""))
                return False
            if not all(r["cur"] >= r["need"] for r in reqs):
                self._log("%s 黑洞喂养前复核尚有材料未满，取消点击 Feed" % log_prefix)
                return False
            # 双保险：按钮亮色或三槽已明确 100% 达标才点
            if not self._recognizer.black_hole_feed_ready(frame):
                self._log("%s 黑洞三项材料已全部 100%% 达标，尝试点击 Feed" % log_prefix)
            self._click(*self._scale_point(STARGAZING_BLACK_HOLE_FEED_POS), press_ms=160)
            if not self._sleep(0.95):
                return False
            self._log("%s 已点击黑洞 Feed 喂养" % log_prefix)
            return True
        finally:
            self._stargazing_exit()
