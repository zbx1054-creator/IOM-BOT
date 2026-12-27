# -*- coding: utf-8 -*-
"""Stargazing 观星识别器：Wish 按钮检测、Stars 卡片定位与楼层读取、Upgrades/Super Stars 卡片定位与亮红判定。"""

from __future__ import annotations

import re

import cv2
import numpy as np

from ...stargazing import REGULAR_UPGRADE_NAMES, SUPER_STAR_UPGRADE_NAMES
from ...statues import STAR_INDEX, STAR_NAMES
from ...vision import (
    STAR_BUY_GREEN_MIN, STAR_BUY_RED_MIN,
    STAR_CARD_BUY_DY, STAR_CARD_BUY_HALF_H, STAR_CARD_BUY_HALF_W, STAR_CARD_BUY_X,
    STAR_CARD_FOLLOW_DY, STAR_CARD_FOLLOW_X,
    STAR_CARD_GOTO_DY, STAR_CARD_GOTO_X,
    STAR_FIRST_SIGHTING_BOX,
    STAR_SUPER_BUY_DY, STAR_SUPER_BUY_HALF_H, STAR_SUPER_BUY_HALF_W, STAR_SUPER_BUY_X,
    STAR_UPG_BUY_DY, STAR_UPG_BUY_HALF_H, STAR_UPG_BUY_HALF_W, STAR_UPG_BUY_X,
    STARGAZING_BLACK_HOLE_FEED_BOX,
    STARGAZING_WISH_BOX, STARGAZING_WISH_RED_MIN,
)
from .base import RecognizerBase

_STAR_KEY_TO_NAME = {re.sub(r"[^a-z]", "", s.lower()): s for s in STAR_NAMES}


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


class StargazingRecognizer(RecognizerBase):
    """观星子页（Stars / Wish / Upgrades / Super Stars / Black Hole）的图像与 OCR 识别。"""

    def _sg_btn_ratios(self, frame, base_box) -> tuple[float, float]:
        """返回基准 box 内的 (bright_red_ratio, green_ratio)。"""
        if frame is None or frame.size == 0:
            return 0.0, 0.0
        x1, y1, x2, y2 = self._viewport.xyxy(base_box, frame.shape[:2])
        if x2 <= x1 or y2 <= y1:
            return 0.0, 0.0
        patch = frame[y1:y2, x1:x2]
        if patch.size == 0:
            return 0.0, 0.0
        b = patch[:, :, 0].astype(np.int16)
        g = patch[:, :, 1].astype(np.int16)
        r = patch[:, :, 2].astype(np.int16)
        bright_red = float(((r > 135) & (g < 70) & (b < 70)).mean())
        green = float(((g > 130) & (r < 90) & (b < 110)).mean())
        return bright_red, green

    def stargazing_wish_visible(self, frame) -> bool:
        """判定 Stars 页左上角 Wish 按钮是否可见（用于实机确认 Ctrl+S 已解锁）。"""
        red, _g = self._sg_btn_ratios(frame, STARGAZING_WISH_BOX)
        return red >= STARGAZING_WISH_RED_MIN

    def black_hole_feed_ready(self, frame) -> bool:
        """预留：判定 Black Hole 页右下 Feed 按钮是否亮红可点。"""
        red, _g = self._sg_btn_ratios(frame, STARGAZING_BLACK_HOLE_FEED_BOX)
        return red >= STAR_BUY_RED_MIN

    def read_first_star_sighting_floor(self, frame) -> int | None:
        """读取 Stars 子页首卡（Aries）的 Sighting: Floor N，用于零滚动反推 Set A~E。"""
        if frame is None or frame.size == 0:
            return None
        x1, y1, x2, y2 = self._viewport.xyxy(STAR_FIRST_SIGHTING_BOX, frame.shape[:2])
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return None
        big = cv2.resize(crop, (0, 0), fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        lines = self._rapid_ocr_lines(big)
        joined = " ".join(item[4] for item in lines)
        m = re.search(r"floor\s*(\d{1,3})", joined, re.I)
        if not m:
            m = re.search(r"\b(\d{1,3})\b", joined)
        return int(m.group(1)) if m else None

    def _ocr_band_base_lines(self, frame, base_box) -> list[tuple[float, float, float, float, str]]:
        """裁剪基准框做 OCR，并把识别框坐标还原为 1080×1920 基准坐标系。"""
        if frame is None or frame.size == 0:
            return []
        bx1, by1, _bx2, _by2 = base_box
        x1, y1, x2, y2 = self._viewport.xyxy(base_box, frame.shape[:2])
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return []
        kx = max(1e-6, float(self._viewport.kx))
        ky = max(1e-6, float(self._viewport.ky))
        out = []
        for lx0, ly0, lx1, ly1, txt in self._rapid_ocr_lines(crop):
            out.append((
                bx1 + lx0 / kx,
                by1 + ly0 / ky,
                bx1 + lx1 / kx,
                by1 + ly1 / ky,
                str(txt or "").strip(),
            ))
        return out

    def read_visible_star_cards(self, frame) -> list[dict]:
        """扫描当前 Stars 屏幕可见的星星卡片，返回 [{name, index, y_title, sighting_floor, goto_pos, follow_pos, buy_pos, buy_state, fully_visible}]。"""
        lines = self._ocr_band_base_lines(frame, (100, 420, 960, 1620))
        floor_lines: list[tuple[float, int]] = []
        cards: list[dict] = []
        seen: set[str] = set()

        for x0, y0, x1, y1, txt in lines:
            cx = (x0 + x1) * 0.5
            cy = (y0 + y1) * 0.5
            fm = re.search(r"floor\s*(\d{1,3})", txt, re.I)
            if fm and x0 < 450:
                floor_lines.append((cy, int(fm.group(1))))
            # 星星卡片黄字标题位于 x ∈ [380, 680]
            if 380 <= cx <= 680:
                k = re.sub(r"[^a-z]", "", txt.lower())
                star_name = _STAR_KEY_TO_NAME.get(k)
                if star_name and star_name not in seen:
                    seen.add(star_name)
                    buy_y = int(round(cy + STAR_CARD_BUY_DY))
                    goto_y = int(round(cy + STAR_CARD_GOTO_DY))
                    follow_y = int(round(cy + STAR_CARD_FOLLOW_DY))
                    fully_vis = (460 <= cy <= 1180)
                    buy_state = "offscreen"
                    if buy_y + STAR_CARD_BUY_HALF_H <= 1600 and buy_y - STAR_CARD_BUY_HALF_H >= 420:
                        box = (
                            STAR_CARD_BUY_X - STAR_CARD_BUY_HALF_W,
                            buy_y - STAR_CARD_BUY_HALF_H,
                            STAR_CARD_BUY_X + STAR_CARD_BUY_HALF_W,
                            buy_y + STAR_CARD_BUY_HALF_H,
                        )
                        red, green = self._sg_btn_ratios(frame, box)
                        if green >= STAR_BUY_GREEN_MIN:
                            buy_state = "green"
                        elif red >= STAR_BUY_RED_MIN:
                            buy_state = "red"
                        else:
                            buy_state = "dark"
                    cards.append({
                        "name": star_name,
                        "index": STAR_INDEX[star_name],
                        "y_title": cy,
                        "sighting_floor": None,
                        "goto_pos": (STAR_CARD_GOTO_X, goto_y),
                        "follow_pos": (STAR_CARD_FOLLOW_X, follow_y),
                        "buy_pos": (STAR_CARD_BUY_X, buy_y),
                        "buy_state": buy_state,
                        "fully_visible": fully_vis,
                    })

        cards.sort(key=lambda c: c["y_title"])
        for c in cards:
            yt = c["y_title"]
            for fy, fnum in floor_lines:
                if yt + 35 <= fy <= yt + 190:
                    c["sighting_floor"] = fnum
                    break
        return cards

    def read_visible_upgrade_cards(self, frame, *, is_super: bool = False) -> list[dict]:
        """扫描 Upgrades 或 Super Stars 当前屏可见卡片，跳过未解锁占位卡。

        返回 [{name, y_title, buy_pos, buy_ready, clickable}]。
        """
        names = SUPER_STAR_UPGRADE_NAMES if is_super else REGULAR_UPGRADE_NAMES
        norm_targets = [(nm, _norm_key(nm)) for nm in names]
        lines = self._ocr_band_base_lines(frame, (170, 360, 760, 1600))

        buy_x = STAR_SUPER_BUY_X if is_super else STAR_UPG_BUY_X
        buy_dy = STAR_SUPER_BUY_DY if is_super else STAR_UPG_BUY_DY
        half_w = STAR_SUPER_BUY_HALF_W if is_super else STAR_UPG_BUY_HALF_W
        half_h = STAR_SUPER_BUY_HALF_H if is_super else STAR_UPG_BUY_HALF_H

        cards: list[dict] = []
        seen: set[str] = set()
        for _x0, y0, _x1, y1, txt in lines:
            low = txt.lower()
            if "to unlock" in low or "telescope level" in low or "level " in low and "unlock" in low:
                continue
            k = _norm_key(txt)
            if len(k) < 5:
                continue
            matched_name = None
            for nm, tk in norm_targets:
                if k == tk or (len(k) >= 8 and (k in tk or tk in k)):
                    matched_name = nm
                    break
            if not matched_name or matched_name in seen:
                continue
            seen.add(matched_name)
            cy = (y0 + y1) * 0.5
            by = int(round(cy + buy_dy))
            clickable = (420 <= by - half_h and by + half_h <= 1600)
            ready = False
            if clickable:
                box = (buy_x - half_w, by - half_h, buy_x + half_w, by + half_h)
                red, _g = self._sg_btn_ratios(frame, box)
                ready = (red >= STAR_BUY_RED_MIN)
            cards.append({
                "name": matched_name,
                "y_title": cy,
                "buy_pos": (buy_x, by),
                "buy_ready": ready,
                "clickable": clickable,
            })

        cards.sort(key=lambda c: c["y_title"])
        return cards
