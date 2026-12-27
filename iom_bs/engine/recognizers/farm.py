# -*- coding: utf-8 -*-
"""自动刷矿与游戏 JSON 导出识别器：Stats 按钮、矿车 OCR、Auto 推层、Drone Suits、Bomb Auto-Bomb。"""

from __future__ import annotations

import re

import cv2
import numpy as np

from ...game_json import DRONE_SUIT_NAMES, parse_game_number
from ...vision import (
    BOMB_AUTO_BOX, BOMB_AUTO_GREEN_MIN, BOMB_AUTO_RED_MIN,
    CRAFT_ALL_BOX, CRAFT_ALL_COLOR_MIN, CRAFT_MAX_BOX, CRAFT_MAX_GREEN_MIN,
    DRONE_SUIT_DX, DRONE_SUIT_DY, DRONE_SUIT_EQUIPPED_WHITE_MIN,
    DRONE_SUIT_W, DRONE_SUIT_X0, DRONE_SUIT_Y0,
    FLOOR_GREEN_MIN, FLOOR_WORLD_BOX,
    MAIN_AUTO_BOX, MAIN_AUTO_GREEN_MIN,
    MINECART_BAR_VAL_X, MINECART_ORE_NAME_X, MINECART_ORE_VAL_X,
    MINECART_ROW_H, MINECART_ROW_Y0,
    MINECART_STAR_NAME_X, MINECART_STAR_VAL_X,
    MINECART_VEIN_NAME_X, MINECART_VEIN_VAL_X,
    STATS_EXPORT_BOX, STATS_EXPORT_COLOR_MIN,
    STATUE_ACTION_SEARCH_BOX,
    TOP_GEMS_BOX,
)
from .base import RecognizerBase


class FarmRecognizer(RecognizerBase):
    """AutoFarm 与共享游戏 JSON 底座的图像/OCR 识别能力。"""

    def _color_ratios(self, frame, box):
        """计算基准 box 内的绿/红/橙像素占比。"""
        if frame is None or frame.size == 0:
            return 0.0, 0.0, 0.0
        x1, y1, x2, y2 = self._viewport.xyxy(box, frame.shape[:2])
        patch = frame[y1:y2, x1:x2]
        if patch.size == 0:
            return 0.0, 0.0, 0.0
        b = patch[:, :, 0].astype(np.int16)
        g = patch[:, :, 1].astype(np.int16)
        r = patch[:, :, 2].astype(np.int16)
        green = float(((g > 130) & (r < 90) & (b < 110)).mean())
        red = float(((r > 130) & (g < 70) & (b < 70)).mean())
        orange = float(((r > 190) & (g > 85) & (g < 155) & (b < 70)).mean())
        return green, red, orange

    def stats_export_state(self, frame) -> str:
        """判定 Stats 底部 Export Stats To JSON 按钮态：red / orange / none。"""
        _g, red, orange = self._color_ratios(frame, STATS_EXPORT_BOX)
        if orange >= STATS_EXPORT_COLOR_MIN:
            return "orange"
        if red >= STATS_EXPORT_COLOR_MIN:
            return "red"
        return "none"

    def main_auto_floor_on(self, frame) -> bool:
        """判定主界面右侧 Auto 自动推层按钮是否处于亮绿开启态。"""
        green, _r, _o = self._color_ratios(frame, MAIN_AUTO_BOX)
        return green >= MAIN_AUTO_GREEN_MIN

    def floor_popup_world(self, frame) -> int | None:
        """读取 Floor Select 弹窗顶部亮绿的世界编号（1..4），不在弹窗返回 None。"""
        for world, box in FLOOR_WORLD_BOX.items():
            green, _r, _o = self._color_ratios(frame, box)
            if green >= FLOOR_GREEN_MIN:
                return world
        return None

    def bomb_auto_state(self, frame) -> str:
        """判定 Bomb 面板左上 Auto-Bomb 按钮态：on(绿 Stop) / off(红 Auto) / unknown。"""
        green, red, _o = self._color_ratios(frame, BOMB_AUTO_BOX)
        if green >= BOMB_AUTO_GREEN_MIN:
            return "on"
        if red >= BOMB_AUTO_RED_MIN:
            return "off"
        return "unknown"

    def read_drone_suits_equipped(self, frame) -> list[str]:
        """按 Suits 页 11 格顶边内侧白描边识别当前已装备的无人机套装。"""
        if frame is None or frame.size == 0:
            return []
        equipped = []
        for idx, name in enumerate(DRONE_SUIT_NAMES):
            gx = DRONE_SUIT_X0 + DRONE_SUIT_DX * (idx % 5)
            gy = DRONE_SUIT_Y0 + DRONE_SUIT_DY * (idx // 5)
            # 见 docs/UI元素表/02-Drone.md：顶边内侧 y+1..y+5、x+20..x+172 白像素占比 >= 0.30
            box = (gx + 20, gy + 1, gx + DRONE_SUIT_W - 20, gy + 6)
            x1, y1, x2, y2 = self._viewport.xyxy(box, frame.shape[:2])
            patch = frame[y1:y2, x1:x2]
            if patch.size == 0:
                continue
            white = ((patch[:, :, 0] > 195)
                     & (patch[:, :, 1] > 195)
                     & (patch[:, :, 2] > 195))
            if float(white.mean()) >= DRONE_SUIT_EQUIPPED_WHITE_MIN:
                equipped.append(name)
        return equipped

    def _ocr_minecart_cell(self, frame, x_range, row_idx) -> str:
        y1 = MINECART_ROW_Y0 + row_idx * MINECART_ROW_H
        y2 = y1 + MINECART_ROW_H
        box = (x_range[0], y1, x_range[1], y2)
        cx1, cy1, cx2, cy2 = self._viewport.xyxy(box, frame.shape[:2])
        crop = frame[cy1:cy2, cx1:cx2]
        if crop.size == 0:
            return ""
        big = cv2.resize(crop, (0, 0), fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        text = self._rapid_ocr_rec(big)
        if not text:
            lines = self._rapid_ocr_lines(big)
            text = " ".join(item[4] for item in lines).strip()
        return text

    @staticmethod
    def _name_roughly_matches(ocr_name: str, expected: str) -> bool:
        """宽松校验矿车行名称，避免未打开矿车或切错页签时误读数字。"""
        a = re.sub(r"[^a-z0-9]", "", str(ocr_name or "").lower())
        b = re.sub(r"[^a-z0-9]", "", str(expected or "").lower())
        if not a or not b:
            return False
        # 矿车 Tab 1 显示复数 Veins（且 Deep Sea Vein -> Deepsea Veins）
        b_core = b[:-4] if b.endswith("vein") else b
        return (b in a) or (a in b) or (len(b_core) >= 3 and b_core in a)

    def read_minecart_holding(self, frame, kind: str, name: str,
                              row_idx: int) -> tuple[float | None, str, str]:
        """读取矿车指定行的持有量，支持 kind='ore'|'bar'|'vein'|'star'。"""
        if frame is None or frame.size == 0:
            return None, "", ""
        k = str(kind or "ore").lower()
        if k == "vein":
            name_x, val_x = MINECART_VEIN_NAME_X, MINECART_VEIN_VAL_X
        elif k == "bar":
            name_x, val_x = MINECART_ORE_NAME_X, MINECART_BAR_VAL_X
        elif k == "star":
            name_x, val_x = MINECART_STAR_NAME_X, MINECART_STAR_VAL_X
        else:
            name_x, val_x = MINECART_ORE_NAME_X, MINECART_ORE_VAL_X
        raw_name = self._ocr_minecart_cell(frame, name_x, row_idx)
        raw_val = self._ocr_minecart_cell(frame, val_x, row_idx)
        if not self._name_roughly_matches(raw_name, name):
            return None, raw_name, raw_val
        val = parse_game_number(raw_val)
        return val, raw_name, raw_val

    def read_top_gems(self, frame) -> tuple[float | None, str]:
        """读取主界面顶栏钻石数字（零切页），返回 (数值或None, OCR原始串)。"""
        if frame is None or frame.size == 0:
            return None, ""
        x1, y1, x2, y2 = self._viewport.xyxy(TOP_GEMS_BOX, frame.shape[:2])
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return None, ""
        big = cv2.resize(crop, (0, 0), fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        text = self._rapid_ocr_rec(big)
        if not text:
            lines = self._rapid_ocr_lines(big)
            text = " ".join(item[4] for item in lines).strip()
        val = parse_game_number(text)
        return val, text

    def craft_max_selected(self, frame) -> bool:
        """判定 Craft 页底栏 Max 倍率按钮是否处于亮绿选中态。"""
        green, _r, _o = self._color_ratios(frame, CRAFT_MAX_BOX)
        return green >= CRAFT_MAX_GREEN_MIN

    def craft_all_state(self, frame) -> str:
        """判定 Craft 页底栏 Craft All 按钮态：orange(待二击) / red(常态) / none。"""
        _g, red, orange = self._color_ratios(frame, CRAFT_ALL_BOX)
        if orange >= CRAFT_ALL_COLOR_MIN:
            return "orange"
        if red >= CRAFT_ALL_COLOR_MIN:
            return "red"
        return "none"

    def find_statue_button(self, frame) -> tuple[str, tuple[int, int] | None]:
        """在 Statues 页右侧按钮列动态定位行动按钮（抗页面上下滚动偏移）。

        返回 (state, (cx, cy) 或 None)：
        - state: 'orange'（待二击确认）/ 'red'（亮红可点）/ 'none'（暗红或未露出）
        - (cx, cy): 按钮实际像素中心（直接可用于 device.click）。
        """
        if frame is None or frame.size == 0:
            return "none", None
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        x1, y1, x2, y2 = self._viewport.xyxy(STATUE_ACTION_SEARCH_BOX, frame.shape[:2])
        patch = frame[y1:y2, x1:x2]
        if patch.size == 0:
            return "none", None
        b = patch[:, :, 0].astype(np.int16)
        g = patch[:, :, 1].astype(np.int16)
        r = patch[:, :, 2].astype(np.int16)

        min_w = max(40, int(round(145 * sx)))
        max_w = max(min_w + 10, int(round(255 * sx)))
        min_h = max(25, int(round(75 * sy)))
        max_h = max(min_h + 10, int(round(175 * sy)))

        masks = (
            ("orange", ((r > 190) & (g > 85) & (g < 155) & (b < 70)).astype(np.uint8)),
            ("red", ((r > 135) & (g < 70) & (b < 70)).astype(np.uint8)),
        )
        for state, mask in masks:
            num, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
            best = None
            for i in range(1, num):
                bw = int(stats[i, cv2.CC_STAT_WIDTH])
                bh = int(stats[i, cv2.CC_STAT_HEIGHT])
                area = int(stats[i, cv2.CC_STAT_AREA])
                if not (min_w <= bw <= max_w and min_h <= bh <= max_h):
                    continue
                if area / float(max(1, bw * bh)) < 0.58:
                    continue
                if best is None or area > best[0]:
                    bx = int(stats[i, cv2.CC_STAT_LEFT])
                    by = int(stats[i, cv2.CC_STAT_TOP])
                    best = (area, x1 + bx + bw // 2, y1 + by + bh // 2)
            if best is not None:
                return state, (best[1], best[2])
        return "none", None
