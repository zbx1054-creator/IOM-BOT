# -*- coding: utf-8 -*-
"""Founder&Lootfrog 脚本流程：rect 均分网格后批量点击。"""
from __future__ import annotations

import time


class FounderLootfrogScriptMixin:
    """Founder&Lootfrog 脚本流程：rect 均分网格后批量点击。"""

    def _run_grid(self, name, item):
        """把 rect 横 cols、竖 rows 均分，取每格中心依次点击。
        点击合并成一条 adb shell 批量下发，不再每点启动一次 adb。"""
        rect = list(item.get("rect") or [0, 0, self._viewport.dev_w, self._viewport.dev_h])
        cols = max(1, int(item.get("cols", 8)))
        rows = max(1, int(item.get("rows", 5)))
        gap = float(item.get("tap_gap", 0.10))
        press = int(item.get("press_ms", 100))
        batch = max(1, int(item.get("batch", 10)))
        order = str(item.get("order", "row")).lower()
        x, y, w, h = [float(v) for v in rect[:4]]
        cw, ch = w / cols, h / rows
        total = cols * rows

        cells = [(r, c) for r in range(rows) for c in range(cols)]
        if order == "column":
            cells = [(r, c) for c in range(cols) for r in range(rows)]

        points = [(int(round(x + cw * (c + 0.5))), int(round(y + ch * (r + 0.5))))
                  for r, c in cells]

        if batch >= total:
            self._log("%s 开始网格扫描：%d 列 x %d 行 = %d 点，区域 %s，一次性下发"
                         % (name, cols, rows, total, rect))
        else:
            self._log("%s 开始网格扫描：%d 列 x %d 行 = %d 点，区域 %s（分 %d 批，每批 %d 点）"
                         % (name, cols, rows, total, rect,
                            (total + batch - 1) // batch, batch))
        started = time.monotonic()
        count = 0
        for i in range(0, len(points), batch):
            if self._stop_flag.is_set():
                break
            # 中途可能被误点跳到 Google Play / 桌面，每批前确认还在游戏里
            # guard 返回 False 说明它动过手（游戏被拉回），这批点位的上下文已经没了，
            # 立刻中断本项，主循环会把这轮作废、从第一个勾选的脚本重来
            if not self._recovery.guard_foreground(name):
                self._log("%s 本次中断：游戏被拉回过，本轮重来" % name)
                break
            part = points[i:i + batch]
            self._wait_resume()
            self._device.tap_batch(part, press_ms=press, gap=gap)
            count += len(part)
            self.hits[name] += len(part)
            self._hit(name, self.hits[name])
            if total > batch:
                self._log("%s %d-%d/%d 已点（%d, %d）→（%d, %d）"
                             % (name, i + 1, i + len(part), total,
                                part[0][0], part[0][1], part[-1][0], part[-1][1]))
        self._log("%s 本轮完成（网格扫描 %d 点，用时 %.1f 秒）"
                     % (name, count, time.monotonic() - started))
        return count

    def _run_grid_action(self, name, item, last_run, done):
        # 网格扫描：不需要模板，按 rect 均分 cols x rows 逐点点击
        last_run[name] = time.monotonic()
        self._run_grid(name, item)
        self._maybe_stop_after(name, item, "已扫完一轮，自动停止")
        return self._finish_action(name, done)
