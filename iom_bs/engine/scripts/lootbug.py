# -*- coding: utf-8 -*-
"""Lootbug 脚本流程：漂移检测 → 依次尝试中/左/右三点位 → 确认购买面板后点 Buy Checked。"""
from __future__ import annotations

import time

from ...vision import (
    LOOTBUG_BUY_CHECKED_POS, LOOTBUG_SLOT_CONFIRM_TIMEOUT, LOOTBUG_SLOTS,
)


class LootbugScriptMixin:
    """Lootbug 清理流程：中间无虫自动试左/右位，三点位均无虫静默跳过不截报错图。"""

    def _run_lootbug_action(self, name, item, last_run, done, frame=None):
        last_run[name] = time.monotonic()
        t0 = time.monotonic()
        if frame is None:
            frame = self._grab_checked(0.3)
        if frame is None:
            self._log("Lootbug 开始前截不到图，本轮跳过")
            return self._finish_action(name, done)

        opened = bool(self._recognizer.lootbug_drift_gate(frame, item))
        if self._stop_flag.is_set() or self._round_invalid:
            return self._finish_action(name, done)

        # 兜底：若缺少 BuyChecked 模板无法确认面板，退回旧版单点中位 + Buy Checked
        if not opened and self._template_for_match("BuyChecked") is None:
            mid = self._scale_point(LOOTBUG_SLOTS[0][1])
            buy = self._scale_point(LOOTBUG_BUY_CHECKED_POS)
            if not self._click(*mid) or not self._sleep(0.35):
                return self._finish_action(name, done)
            if not self._click(*buy) or not self._sleep(0.3):
                return self._finish_action(name, done)
            self._record_hits(name, 1)
            self._log("Lootbug 本轮完成（无 BuyChecked 模板，按中位点击，用时 %.1f 秒）"
                      % (time.monotonic() - t0))
            return self._finish_action(name, done)

        if not opened:
            check = self._grab_checked(0.2)
            if check is not None and self._find_buy_checked(check) is not None:
                opened = True

        if not opened:
            total = len(LOOTBUG_SLOTS)
            self._state_update(step_total=total, step_index=0, step_label="")
            try:
                for idx, (label, pos) in enumerate(LOOTBUG_SLOTS, 1):
                    if self._stop_flag.is_set() or self._round_invalid:
                        return self._finish_action(name, done)
                    if not self._recovery.guard_foreground(name):
                        return self._finish_action(name, done)
                    self._state_update(step_index=idx,
                                       step_label="点%s位 Lootbug" % label)
                    pt = self._scale_point(pos)
                    started = time.monotonic()
                    if not self._click(*pt):
                        continue
                    if self._wait_buy_checked(LOOTBUG_SLOT_CONFIRM_TIMEOUT, started):
                        opened = True
                        self._log("Lootbug 命中%s位 (%d, %d)，购买面板已确认"
                                  % (label, pt[0], pt[1]))
                        break
                    self._log("Lootbug %s位 (%d, %d) 未见购买面板"
                              % (label, pt[0], pt[1]))
            finally:
                self._state_update(step_index=0, step_total=0, step_label="")

        if self._stop_flag.is_set() or self._round_invalid:
            return self._finish_action(name, done)

        if not opened:
            # 三处均无虫属正常情况，不盲点购买、不截报错图
            self._log("Lootbug 中/左/右三个位置均未见购买面板，本轮跳过")
            return self._finish_action(name, done)

        if not self._sleep(0.25):
            return self._finish_action(name, done)
        cur = self._grab_checked(0.2)
        buy_pos = self._find_buy_checked(cur) if cur is not None else None
        if buy_pos is None:
            buy_pos = tuple(self._scale_point(LOOTBUG_BUY_CHECKED_POS))
        self._click(int(buy_pos[0]), int(buy_pos[1]))
        self._sleep(0.3)
        self._record_hits(name, 1)
        self._log("Lootbug 本轮完成：已点 Buy Checked (%d, %d)（用时 %.1f 秒）"
                  % (int(buy_pos[0]), int(buy_pos[1]), time.monotonic() - t0))
        return self._finish_action(name, done)
