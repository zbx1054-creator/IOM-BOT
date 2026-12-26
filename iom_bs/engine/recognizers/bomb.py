# -*- coding: utf-8 -*-
"""Bomb 识别器：炸弹面板是否打开的模板判定。"""
from __future__ import annotations

from ...vision import match_one
from .base import RecognizerBase


class BombRecognizer(RecognizerBase):
    def panel_open(self, shot, tpl, threshold):
        """画面里能匹配到 FireAll 模板即面板已打开；模板缺失时视为已打开。"""
        if tpl is None:
            return True
        if shot is None:
            return False
        return match_one(shot, tpl, threshold, self._viewport.scales) is not None