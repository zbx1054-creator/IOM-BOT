# -*- coding: utf-8 -*-
"""Obelisk 脚本流程：通用序列流程 + 统一固定冷却时间戳。"""
from __future__ import annotations

import time


class ObeliskScriptMixin:
    """Obelisk 脚本流程：通用序列流程 + 统一固定冷却时间戳。"""

    def _mark_obelisk_ran(self, name):
        if name != "Obelisk":
            return
        item = self._item_cfg(name)
        try:
            cd = max(0.0, float(item.get("fixed_cooldown_seconds", 35)))
        except (TypeError, ValueError):
            cd = 35.0
        self._obelisk_ready_at = time.monotonic() + cd
        self._state_update(obelisk_ready_at=self._obelisk_ready_at)
