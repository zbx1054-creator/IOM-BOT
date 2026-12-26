# -*- coding: utf-8 -*-
"""Bomb 脚本流程：确保炸弹面板打开，按队列逐个选中炸弹并点 Fire All。"""
from __future__ import annotations

import time

from ...config import BOMB_CELLS
from ...vision import match_one


BOMB_PANEL_RETRIES = 2  # Fire All 后复查发现面板被误关时，同一轮最多重开重来的次数
BOMB_POS = dict(BOMB_CELLS)


class BombScriptMixin:
    """Bomb 脚本流程：确保炸弹面板打开，按队列逐个选中炸弹并点 Fire All。"""

    def _run_bomb(self, name, item, templates, frame=None):
        """炸弹面板：确保面板打开，按设定顺序逐个选中炸弹再点一次 Fire All。"""
        toggle = list(item.get("panel_toggle") or self._scale_point([945, 1605]))
        if "queue" in item:
            names = [n for n in (item.get("queue") or []) if n in BOMB_POS]
            cells = []
            for n in names:
                px, py = BOMB_POS[n]
                cells.append((int(round(px * self._viewport.kx)),
                              int(round(py * self._viewport.ky)), n))
            if not cells:
                self._log("%s 本轮跳过：炸弹列表为空" % name)
                return 0
        else:
            cells = [(int(c[0]), int(c[1]), "") for c in (item.get("cells") or [])]
        fire = list(item.get("fire_all") or self._scale_point([762, 1690]))
        select_wait = float(item.get("select_wait", 0.25))
        fire_wait = float(item.get("fire_wait", 0.35))
        threshold = float(item.get("panel_threshold", 0.80))
        panel_template = item.get("panel_template") or "FireAll"
        tpl = self._template_for_match(panel_template)
        if tpl is None:
            tpl = templates.get(panel_template)

        def panel_open(shot=None):
            if tpl is None:
                return True
            if shot is None:
                shot = self._grab_checked(0)
            if shot is None:
                return False
            return match_one(shot, tpl, threshold, self._viewport.scales) is not None

        if not panel_open(frame):
            if frame is None:
                frame = self._grab_checked(0.2)
            before_fp = self._device.fingerprint(frame)
            self._click(toggle[0], toggle[1])
            self._sleep(0.7)
            after_frame = self._grab_checked(0)
            if not panel_open(after_frame):
                # 点了开关面板也没出来，画面还一动不动，就是卡死的信号
                self._recovery.note_frozen(before_fp, self._device.fingerprint(after_frame),
                                  "点炸弹面板开关")
                self._log("%s 本轮跳过：打不开炸弹面板" % name)
                return 0

        fired = 0
        total = len(cells)
        restarts = 0
        i = 0
        while i < total:
            if self._stop_flag.is_set():
                break
            cx, cy, label = cells[i]
            i += 1
            # 每枚炸弹动手前确认还在游戏里，中途闪退就停手，本轮会重来
            if not self._recovery.guard_foreground(name):
                self._log("%s 中断：游戏不在前台，本轮重来" % name)
                return 0
            self._click(cx, cy)                 # 选中这个炸弹
            self._sleep(select_wait)
            self._click(fire[0], fire[1])       # Fire All 一次
            fired += 1
            self._log("%s %d/%d %s 已发射"
                         % (name, i, total, label or "炸弹"))
            # 等待的同时复查面板：截屏+匹配顶替 fire_wait，不够再补睡
            t0 = time.monotonic()
            open_now = panel_open()
            left = fire_wait - (time.monotonic() - t0)
            if left > 0 and not self._sleep(left):
                break
            if open_now:
                continue
            restarts += 1
            if restarts > BOMB_PANEL_RETRIES:
                self._log("%s 中断：炸弹面板反复被关闭，本轮跳过" % name)
                return fired
            self._log("%s 发射后炸弹面板不在，重新打开并从第 1 枚重新开始" % name)
            self._click(toggle[0], toggle[1])
            if not self._sleep(0.7):
                break
            if not panel_open():
                self._log("%s 中断：发射后打不开炸弹面板，本轮跳过" % name)
                return fired
            i = 0
            fired = 0

        if item.get("close_after", True):
            self._click(toggle[0], toggle[1])
            self._sleep(0.5)
        self._log("%s 本轮完成（共发射 %d 枚炸弹）" % (name, fired))
        return fired

    def _run_bomb_action(self, name, item, templates, last_run, done, frame=None):
        # 炸弹面板：逐个选中炸弹并点一次 Fire All
        last_run[name] = time.monotonic()
        self._record_hits(name, self._run_bomb(name, item, templates, frame=frame))
        return self._finish_action(name, done)
