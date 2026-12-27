# -*- coding: utf-8 -*-
"""Lootbug 识别器：漂移检测与礼包点击前校验。"""

from __future__ import annotations

import time

import cv2

from ...vision import BOMB_PANEL_TOGGLE_POS, find_all, match_one
from .card import CardRecognizer
from .drone import DroneRecognizer
from .base import LOOTBUG_BAG_CONFIRM_TIMEOUT, LOOTBUG_BAG_MAX_CANDIDATES, LOOTBUG_BAG_MIN_SCORE, LOOTBUG_BAG_REGION, LOOTBUG_DEFAULT_DRIFT_THRESHOLD


class LootbugRecognizer(CardRecognizer, DroneRecognizer):
    def _lootbug_bag_click(self, frame):
        """在用户框选的礼包区域找礼包脸，点开购买面板；成功返回 True。"""
        tpl = (self._templates or {}).get("LootbugBagFace")
        if tpl is None:
            if not getattr(self, "_lootbug_bag_warned", False):
                self._io.log("缺少 LootbugBagFace.png，Lootbug 漂移时无法找礼包")
                self._lootbug_bag_warned = True
            return False
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        edge_tpl = cv2.Canny(cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY), 50, 150)
        edge_frame = cv2.Canny(gray, 50, 150)
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        bag_region = [
            int(round(LOOTBUG_BAG_REGION[0] * sx)),
            int(round(LOOTBUG_BAG_REGION[1] * sy)),
            int(round(LOOTBUG_BAG_REGION[2] * sx)),
            int(round(LOOTBUG_BAG_REGION[3] * sy)),
        ]
        kv = (sx + sy) / 2.0
        cands = find_all(edge_frame, edge_tpl, LOOTBUG_BAG_MIN_SCORE,
                         LOOTBUG_BAG_MAX_CANDIDATES,
                         max(1, int(round(60 * kv))),
                         region=bag_region,
                         scales=[max(0.01, sy)])
        if not cands:
            self._io.log("Lootbug 漂移：蓝框内没找到礼包，按原位点击")
            return False
        for index, (score, cx, cy) in enumerate(cands, 1):
            if self._io.is_stopped():
                return False
            started = time.monotonic()
            self._io.click(int(cx), int(cy))
            self._io.log("Lootbug 漂移：点第 %d 个礼包（%.2f）(%d, %d)"
                      % (index, score, cx, cy))
            # 面板是渐入动画，1 秒内常常还没显形；这里一直等到确认或超时，
            # 确认到了就不再点下一个礼包（面板开着时再点等于乱点）。
            if self._io.wait_buy_checked(LOOTBUG_BAG_CONFIRM_TIMEOUT, started):
                self._io.log("礼包已打开购买面板，Buy Checked 已确认（点击后 %.1f 秒）"
                          % (time.monotonic() - started))
                return True
            self._io.log("第 %d 个礼包点了 %.1f 秒没出现购买面板"
                      % (index, time.monotonic() - started))
        self._io.log("礼包点了 %d 个都没出现购买面板，按原位点击" % len(cands))
        return False

    def lootbug_drift_gate(self, frame, item):
        """Lootbug 第一步之前：计数 > drift_threshold 才先找礼包。"""
        try:
            threshold = int(item.get("drift_threshold",
                                     LOOTBUG_DEFAULT_DRIFT_THRESHOLD))
        except Exception:
            threshold = LOOTBUG_DEFAULT_DRIFT_THRESHOLD
        anchor = item.get("trigger_pos")
        if not anchor:
            anchor = self._viewport.point([575, 983])
        value, reason = self._lootbug_counter_detail(frame)
        if reason == "no_icon":
            # 若 Bomb 面板开着会遮挡左栏底部（y≈1196）的 Lootbug 图标：先顺手关闭再重读
            fire_tpl = self._io.template_for_match("FireAll")
            if fire_tpl is not None and match_one(frame, fire_tpl, 0.78, self._viewport.scales) is not None:
                self._io.log("Lootbug 左栏被 Bomb 面板遮挡，先关闭面板再重读计数")
                self._io.click(*self._viewport.point(BOMB_PANEL_TOGGLE_POS))
                if not self._io.sleep(0.55):
                    return False
                fresh = self._io.grab_checked(0.5)
                if fresh is not None:
                    frame = fresh
                    value, reason = self._lootbug_counter_detail(frame)
        if (value is None and reason != "no_template"
                and self._io.template_for_match("LootbugDriftIcon") is not None):
            # 计数读不出可能被左侧卡牌提示框挡住：联动清一次 Card 再重读
            self._io.log("Lootbug 计数读取失败，联动执行一次 Card 清理提示框")
            cleared = self.clear_card_popups()
            self._io.record_hits("Card", cleared)
            if self._io.is_stopped():
                return False
            fresh = self._io.grab_checked(0.5)
            if fresh is not None:
                frame = fresh
            self._io.log("Lootbug 联动 Card 清理结束（消除 %d 个），重新读取计数"
                      % cleared)
            value, reason = self._lootbug_counter_detail(frame)
        if value is None:
            if reason == "no_icon":
                # 场上/囤积为 0 只时左栏本来就不显示 Lootbug 图标，不算识别失败
                self._io.log("Lootbug 左栏未见计数图标（当前可能为 0 只），按原位 (%d, %d) 点击"
                          % (int(anchor[0]), int(anchor[1])))
                return False
            shot = self.save_shot(
                frame, "Lootbug counter fail", force=True)
            self._io.log("Lootbug 计数识别失败，按原位 (%d, %d) 点击 ｜ 截图：%s"
                      % (int(anchor[0]), int(anchor[1]), shot or "（未保存）"))
            return False
        if value <= threshold:
            self._io.log("Lootbug 计数 %d ≤ 阈值 %d，按原位 (%d, %d) 点击"
                      % (value, threshold, int(anchor[0]), int(anchor[1])))
            return False
        self._io.log("Lootbug 计数 %d > 阈值 %d，判定漂移，先找礼包"
                  % (value, threshold))
        return self._lootbug_bag_click(frame)
