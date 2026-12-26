# -*- coding: utf-8 -*-
"""Obelisk 识别器：战斗页右上角 Exit 按钮判定。"""
from __future__ import annotations

import numpy as np

from ...vision import OB_EXIT_BOX, OB_EXIT_RED
from .base import RecognizerBase


class ObeliskRecognizer(RecognizerBase):
    def is_ob_exit(self, frame):
        """判断右上角那个是不是 Obelisk 战斗页的 Exit：红底 + 居中白叉。

        只看红色会和商店里的红色购买按钮撞脸，所以必须看见白叉才算。
        """
        if frame is None:
            return False
        if self.red_ratio(frame, OB_EXIT_BOX) < OB_EXIT_RED:
            return False
        x1, y1, x2, y2 = self._viewport.xyxy(OB_EXIT_BOX, frame.shape[:2])
        sub = frame[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
        if sub.size == 0:
            return False
        h, w = sub.shape[:2]
        core = sub[int(h * 0.30):int(h * 0.70), int(w * 0.30):int(w * 0.70)]
        if core.size == 0:
            return False
        bb = core[:, :, 0].astype(np.int16)
        gg = core[:, :, 1].astype(np.int16)
        rr = core[:, :, 2].astype(np.int16)
        white = (rr > 190) & (gg > 190) & (bb > 190)
        return float(white.mean()) >= 0.06