# -*- coding: utf-8 -*-
"""Card 脚本流程：调用识别器清理左侧卡牌/碎片提示框并累计命中数。"""
from __future__ import annotations

import time


class CardScriptMixin:
    """Card 脚本流程：调用识别器清理左侧卡牌/碎片提示框并累计命中数。"""

    def _run_card_action(self, name, item, last_run, done):
        # Card 子脚本：识别并点掉左侧提示框，命中数按消掉的提示框数量累计
        last_run[name] = time.monotonic()
        self._record_hits(name, self._recognizer.clear_card_popups())
        return self._finish_action(name, done)
