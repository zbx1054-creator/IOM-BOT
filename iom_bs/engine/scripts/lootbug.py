# -*- coding: utf-8 -*-
"""Lootbug 脚本流程：通用序列流程 + 触发后漂移检测/礼包点击前校验。"""
from __future__ import annotations


class LootbugScriptMixin:
    """Lootbug 脚本流程：通用序列流程 + 触发后漂移检测/礼包点击前校验。"""

    def _lootbug_prepare(self, name, item, frame):
        """Lootbug 触发后先做漂移检测与礼包点击前校验，再进入通用序列流程。"""
        if name == "Lootbug":
            self._recognizer.lootbug_drift_gate(frame, item)
