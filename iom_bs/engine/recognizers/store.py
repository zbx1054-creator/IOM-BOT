# -*- coding: utf-8 -*-
"""Store 识别器：Lootbug 购买面板的 Buy Checked 按钮识别。"""
from __future__ import annotations

from ...vision import match_one
from .base import RecognizerBase


class StoreRecognizer(RecognizerBase):
    def find_buy_checked(self, frame):
        """在当前帧找 Lootbug 购买面板的 Buy Checked 按钮，返回 (x, y) 或 None。

        这个面板是模态的：盖住主界面后所有背景点击都会打空，底部那个红叉
        又正好占着菜单按钮的位置，页面识别会把它误判成主界面。面板里默认
        勾着 Close on Buy Checked，点一次 Buy Checked 面板就会关。
        """
        tpl = self._io.template_for_match("BuyChecked")
        if tpl is None or frame is None:
            return None
        hit = match_one(frame, tpl, 0.85, self._viewport.scales)
        if hit is None:
            return None
        return int(hit[1][0]), int(hit[1][1])