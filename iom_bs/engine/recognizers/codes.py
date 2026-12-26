# -*- coding: utf-8 -*-
"""Codes 识别器：兑换面板 / Options 入口 / 输入回显 / 提示文案 / Submit 状态。"""

from __future__ import annotations

import re

import cv2
import numpy as np

from ...vision import (
    CODES_ECHO_WHITE_MIN, CODES_ECHO_Y, CODES_ENTRY_BOX, CODES_ENTRY_RED_MIN,
    CODES_MSG_ZONE, CODES_PANEL_BOX, CODES_PANEL_GRAY_MIN, CODES_SUBMIT_BOX,
    CODES_SUBMIT_COOLDOWN_MAX, CODES_SUBMIT_READY_MIN,
    CODES_YELLOW_MIN_PIXELS,
)
from .base import RecognizerBase


class CodesRecognizer(RecognizerBase):
    """Codes 兑换面板的像素判定与 OCR 读取（阈值取自 docs/UI元素表/20-其他菜单页.md）。"""

    def _codes_crop(self, frame, box):
        """按基准 1080×1920 的 x1,y1,x2,y2 裁出当前帧像素块。"""
        x1, y1, x2, y2 = self._viewport.xyxy(box, frame.shape[:2])
        return frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]

    def _codes_channels(self, patch):
        b = patch[:, :, 0].astype(np.int16)
        g = patch[:, :, 1].astype(np.int16)
        r = patch[:, :, 2].astype(np.int16)
        return b, g, r

    def codes_panel_open(self, frame) -> bool:
        """Codes 兑换面板是否打开：主面板灰底像素占比 ≥0.50。"""
        if frame is None:
            return False
        patch = self._codes_crop(frame, CODES_PANEL_BOX)
        if patch.size == 0:
            return False
        b, g, r = self._codes_channels(patch)
        gray = ((np.abs(r - g) < 12) & (np.abs(g - b) < 16)
                & (r > 70) & (r < 130))
        return float(gray.mean()) >= CODES_PANEL_GRAY_MIN

    def codes_entry_ready(self, frame) -> bool:
        """Options 页底部 Codes 入口是否在（常态红 / 面板打开橙都算）。"""
        if frame is None:
            return False
        patch = self._codes_crop(frame, CODES_ENTRY_BOX)
        if patch.size == 0:
            return False
        b, g, r = self._codes_channels(patch)
        redlike = (r > 120) & (g < 150) & (b < 90)
        return float(redlike.mean()) >= CODES_ENTRY_RED_MIN

    def codes_submit_state(self, frame):
        """Submit 按钮状态："ready" 常态红 / "cooldown" 冷却暗红 / None。"""
        if frame is None:
            return None
        patch = self._codes_crop(frame, CODES_SUBMIT_BOX)
        if patch.size == 0:
            return None
        b, g, r = self._codes_channels(patch)
        ratio = float(((r > 120) & (g < 90) & (b < 90)).mean())
        if ratio >= CODES_SUBMIT_READY_MIN:
            return "ready"
        if ratio <= CODES_SUBMIT_COOLDOWN_MAX:
            return "cooldown"
        return None

    def read_codes_echo(self, frame, length: int):
        """读输入回显，返回 (清洗后的 A–Z 文本, 状态)。

        状态：empty=回显区没有白字；unreadable=有白字但 OCR 读不出；
        text=读到文字（清洗后可能为空串）。回显盒宽按 96+18×字数 居中估算。
        """
        if frame is None or length <= 0:
            return "", "empty"
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        width = (96 + 18 * length + 40) * sx
        x1 = int(round(540 * sx - width / 2.0))
        x2 = int(round(540 * sx + width / 2.0))
        y1 = int(round(CODES_ECHO_Y[0] * sy))
        y2 = int(round(CODES_ECHO_Y[1] * sy))
        fh, fw = frame.shape[:2]
        x1, x2 = max(0, x1), min(fw, x2)
        y1, y2 = max(0, y1), min(fh, y2)
        patch = frame[y1:y2, x1:x2]
        if patch.size == 0:
            return "", "empty"
        b, g, r = self._codes_channels(patch)
        white = (r > 200) & (g > 200) & (b > 200)
        if int(white.sum()) < CODES_ECHO_WHITE_MIN:
            return "", "empty"
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
        for scale in (3, 4):
            big = cv2.resize(gray, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)
            lines = self._rapid_ocr_lines(big)
            text = " ".join(str(line[4]) for line in lines)
            cleaned = re.sub(r"[^A-Z]", "", text.upper())
            if cleaned:
                return cleaned, "text"
        return "", "unreadable"

    def read_codes_message(self, frame):
        """读提交后的提示行，返回 (文案, 是否检测到黄字)。

        先按黄字掩码定位再裁切放大 OCR，避开面板背景与键帽噪声。
        """
        if frame is None:
            return "", False
        zone = self._codes_crop(frame, CODES_MSG_ZONE)
        if zone.size == 0:
            return "", False
        b, g, r = self._codes_channels(zone)
        yellow = (r > 180) & (g > 160) & (b < 90)
        if int(yellow.sum()) < CODES_YELLOW_MIN_PIXELS:
            return "", False
        ys, xs = np.where(yellow)
        x0 = max(0, int(xs.min()) - 18)
        x1 = min(zone.shape[1], int(xs.max()) + 19)
        y0 = max(0, int(ys.min()) - 14)
        y1 = min(zone.shape[0], int(ys.max()) + 15)
        crop = zone[y0:y1, x0:x1]
        if crop.size == 0:
            return "", True
        text = ""
        for scale, use_gray in ((3, False), (4, True)):
            img = (cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if use_gray else crop)
            big = cv2.resize(img, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)
            lines = self._rapid_ocr_lines(big)
            text = " ".join(str(line[4]).strip() for line in lines
                            if str(line[4]).strip())
            if text:
                break
        text = re.sub(r"^[>\s]+|[<\s]+$", "", text)
        return " ".join(text.split()), True