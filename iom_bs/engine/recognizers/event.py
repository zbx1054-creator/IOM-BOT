# -*- coding: utf-8 -*-
"""Event 识别器：页面状态判定（event / main / other）。"""
from __future__ import annotations

import cv2
import numpy as np

from ...vision import (
    BACK_BTN_BOX, BACK_BTN_MAX, EVENT_UI_DIFF, EVENT_UI_HITS, MENU_BTN_BOX,
    MENU_BTN_RED, load_event_ui,
)
from .base import RecognizerBase


class EventRecognizer(RecognizerBase):
    def _crop_scaled(self, frame, box):
        """按 1080×1920 记的坐标裁块，遇到别的分辨率自动缩放。"""
        x1, y1, x2, y2 = self._viewport.xyxy(box, frame.shape[:2])
        x1, y1 = max(0, x1), max(0, y1)
        patch = frame[y1:y2, x1:x2]
        return patch if patch.size else None

    def page_state_of(self, frame):
        """当前在哪个页面：event / main / other。

        event：底部第一排五个按钮（Fight/Refinery/Training/Snowflakes/Rewards）
               里有 2 个以上对上模板（实测活动页像素差 0.0、主界面 60~90）。
        main ：菜单按钮(0.47)在，并且菜单按钮右边那块没有返回按钮
               （主界面 0.00，活动页/宠物面板 0.64）。
               商店按钮不参与：部分页面会把它挡住或换掉，加进来只会误判。
        other：都不是（商店页、Obelisk 战斗页、浏览器、桌面、全屏面板等）。
        """
        hit = 0
        for _name, box, tpl in load_event_ui():
            patch = self._crop_scaled(frame, box)
            if patch is None:
                continue
            if patch.shape[:2] != tpl.shape[:2]:
                patch = cv2.resize(patch, (tpl.shape[1], tpl.shape[0]),
                                   interpolation=cv2.INTER_AREA)
            diff = float(np.abs(patch.astype(np.int16) - tpl.astype(np.int16)).mean())
            if diff <= EVENT_UI_DIFF:
                hit += 1
        if hit >= EVENT_UI_HITS:
            return "event"
        if (self.red_ratio(frame, MENU_BTN_BOX) >= MENU_BTN_RED
                and self.red_ratio(frame, BACK_BTN_BOX) <= BACK_BTN_MAX):
            # Lootbug 购买面板开着时，底部红叉正好压在菜单按钮位置上，红色比例
            # 比真菜单按钮还高（实测 0.626 ≥ 0.30），会被误判成主界面。
            # 这里再查一次 BuyChecked，面板挡着就不算主界面，交给 _back_to_main 清掉。
            if self.find_buy_checked(frame) is not None:
                return "other"
            return "main"
        return "other"

    def page_state(self):
        """截一张图判页面，取不到画面返回 None。"""
        frame = self._io.grab_checked(0.6)
        if frame is None:
            return None
        return self.page_state_of(frame)

    def in_event_page(self):
        """当前是否在活动页：True=活动页，False=不在活动页，None=截不到图。"""
        state = self.page_state()
        return None if state is None else state == "event"