# -*- coding: utf-8 -*-
"""Drone 脚本流程：通用序列流程 + drone_fuel 步骤（燃料时间识别与补油）。"""
from __future__ import annotations


class DroneScriptMixin:
    """Drone 脚本流程：通用序列流程 + drone_fuel 步骤（燃料时间识别与补油）。"""

    def _drone_step(self, name, index, step):
        """drone_fuel 步骤：识别燃料时间并按需补油。"""
        self._recognizer.drone_fuel_step(name, index, step)
