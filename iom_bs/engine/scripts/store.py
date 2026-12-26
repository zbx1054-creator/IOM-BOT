# -*- coding: utf-8 -*-
"""Store 脚本流程：通用序列流程 + 图标绿色填充度门控（ready_if_fill）。"""
from __future__ import annotations

import numpy as np


class StoreScriptMixin:
    """Store 脚本流程：通用序列流程 + 图标绿色填充度门控（ready_if_fill）。"""

    def _check_ready_fill(self, name, item, frame, done, in_gap):
        """图标绿色填充不够时跳过；够或未配置返回 None。"""
        ready_fill = item.get("ready_if_fill")
        if not ready_fill:
            return None
        frac = self._green_fill_ratio(ready_fill, frame)
        if frac is None:
            return None
        need = float(ready_fill.get("min_fill", 0.5))
        prev = self._fill_state.get(name)
        if frac < need:
            if prev is None or abs(frac - prev) >= 0.05:
                self._fill_state[name] = frac
                self._log("%s 图标绿色填充度 %.2f，还没到 %.2f，继续等"
                          % (name, frac, need))
            # 没攒够就本轮直接出队，别占着 item_timeout 干等 30 秒
            done.add(name)
            if not in_gap:
                self._set_current(None, None)
            return {"status": "skipped", "attempted": False}
        self._log("%s 图标绿色填充度 %.2f，已够 %.2f，去领取"
                  % (name, frac, need))
        self._fill_state[name] = frac
        return None

    def _green_fill_ratio(self, spec, frame=None):
        """按窄带里绿色爬到的高度算填充度（0~1），给图标进度条用。

        spec: {"bands": [[x,y,w,h], ...], "row_min": 0.35}
        每条带从底往上扫，行内绿色占比达到 row_min 算这一行是绿的，允许断 2 行。
        左右几条带取最高值；礼盒图案挡在中间，窄带避开它。
        """
        if frame is None:
            frame = self._grab_checked(0.1)
            if frame is None:
                return None
        bands = spec.get("bands") or []
        row_min = float(spec.get("row_min", 0.35))
        fh, fw = frame.shape[:2]
        best = 0.0
        max_miss = max(2, int(round(2 * fh / 1920.0)))
        for band in bands:
            x, y, w, h = [int(v) for v in band[:4]]
            x = max(0, min(x, fw - 1))
            y = max(0, min(y, fh - 1))
            w = max(1, min(w, fw - x))
            h = max(1, min(h, fh - y))
            sub = frame[y:y + h, x:x + w]
            bb = sub[:, :, 0].astype(np.int16)
            gg = sub[:, :, 1].astype(np.int16)
            rr = sub[:, :, 2].astype(np.int16)
            green = (gg > 130) & (rr < 100) & (bb < 120)
            rows = green.mean(axis=1)
            filled = 0
            miss = 0
            for i in range(h - 1, -1, -1):
                if rows[i] >= row_min:
                    filled = h - i
                    miss = 0
                else:
                    miss += 1
                    if miss > max_miss:
                        break
            best = max(best, filled / float(h))
        return best