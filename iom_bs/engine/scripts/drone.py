# -*- coding: utf-8 -*-
"""Drone 脚本流程：Coal Upgrades 滚屏连续自动升级 + drone_fuel 步骤（燃料时间识别与补油）。"""
from __future__ import annotations


class DroneScriptMixin:
    """Drone 脚本流程：Coal Upgrades 滚屏连续自动升级 + drone_fuel 步骤。"""

    def _drone_step(self, name, index, step):
        """drone_fuel 步骤：识别燃料时间并按需补油。"""
        self._recognizer.drone_fuel_step(name, index, step)

    def _coal_list_fingerprint(self, frame):
        """截取 Coal Upgrades 列表主体区域做指纹，用来判断是否已经滚到底。"""
        if frame is None or getattr(frame, "size", 0) == 0:
            return None
        fh, fw = frame.shape[:2]
        sx, sy = self._viewport.frame_scale((fh, fw))
        x1 = max(0, int(round(100 * sx)))
        y1 = max(0, int(round(330 * sy)))
        x2 = min(fw, int(round(980 * sx)))
        y2 = min(fh, int(round(1500 * sy)))
        if x2 <= x1 or y2 <= y1:
            return self._device.fingerprint(frame)
        return self._device.fingerprint(frame[y1:y2, x1:x2])

    def _drone_coal_upgrades_step(self, name, index, step):
        """在 Coal Upgrades 页当前屏连续购买亮红升级，买完后向下滚屏继续扫描直到滚底或达上限。"""
        max_buys = max(1, int(step.get("max_buys", 15) or 15))
        max_scrolls = max(0, int(step.get("max_scrolls", 6) or 0))
        scroll = step.get("scroll") or {}
        scroll_from = scroll.get("from") or self._scale_point((540, 1320))
        scroll_to = scroll.get("to") or self._scale_point((540, 620))
        scroll_dur = float(scroll.get("duration", 0.38) or 0.38)
        scroll_wait = float(scroll.get("wait", 0.5) or 0.5)
        buy_wait = float(step.get("buy_wait", 0.45) or 0.45)

        buys = 0
        scrolls = 0
        frame = self._grab_checked(0.15)
        if frame is None:
            self._log("%s 第 %d 步：截不到 Coal Upgrades 画面，跳过" % (name, index))
            return

        for scroll_idx in range(max_scrolls + 1):
            if self._stop_flag.is_set() or self._round_invalid:
                return
            last_hit = None
            same_pos_stall = 0
            while buys < max_buys:
                if self._stop_flag.is_set() or self._round_invalid:
                    return
                hit = self._detect_red_button(step, frame=frame)
                if hit is None:
                    break
                before_fp = self._device.fingerprint(frame)
                self._do_tap(step, int(hit[0]), int(hit[1]))
                buys += 1
                self._log("%s 第 %d 步：发现亮红升级 (%d, %d) → 第 %d 次购买%s"
                          % (name, index, int(hit[0]), int(hit[1]), buys,
                             self._tap_suffix(step)))
                if not self._sleep(buy_wait):
                    return
                fresh = self._grab_checked(0.15)
                if fresh is None:
                    return
                after_fp = self._device.fingerprint(fresh)
                frame = fresh
                if (last_hit is not None
                        and abs(int(hit[0]) - last_hit[0]) <= 20
                        and abs(int(hit[1]) - last_hit[1]) <= 20
                        and not self._device.frames_differ(before_fp, after_fp)):
                    same_pos_stall += 1
                    if same_pos_stall >= 1:
                        self._log("%s 第 %d 步：同位置 (%d, %d) 连续点击画面无变化，停止该屏重试"
                                  % (name, index, int(hit[0]), int(hit[1])))
                        break
                else:
                    same_pos_stall = 0
                last_hit = (int(hit[0]), int(hit[1]))

            if buys >= max_buys or scroll_idx >= max_scrolls:
                break

            before_list = self._coal_list_fingerprint(frame)
            self._device.drag(scroll_from, scroll_to, duration=scroll_dur)
            if not self._sleep(scroll_wait):
                return
            fresh = self._grab_checked(0.15)
            if fresh is None:
                return
            after_list = self._coal_list_fingerprint(fresh)
            frame = fresh
            scrolls += 1
            if not self._device.frames_differ(before_list, after_list):
                break

        if buys > 0:
            self._log("%s 第 %d 步：自动升级完成，共购买 %d 次（滚动 %d 次）"
                      % (name, index, buys, scrolls))
        else:
            self._log("%s 第 %d 步：整页（含滚动 %d 次）未发现可购买亮红升级"
                      % (name, index, scrolls))
