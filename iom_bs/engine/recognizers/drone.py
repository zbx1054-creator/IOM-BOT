# -*- coding: utf-8 -*-
"""Drone 识别器：燃料时间 OCR 与油量计数读取。"""

from __future__ import annotations

import re

import cv2
import numpy as np

from ...vision import match_one, crop_region, load_lootbug_counter_digits
from .base import RecognizerBase, LOOTBUG_COUNTER_MIN_SCORE, LOOTBUG_COUNTER_NUM_H, LOOTBUG_COUNTER_NUM_W, LOOTBUG_COUNTER_REGION, LOOTBUG_DIGIT_MIN_SCORE


class DroneRecognizer(RecognizerBase):
    def drone_coal_full_hit(self, frame, region=None, threshold=0.80):
        """判定主界面右上角是否出现「煤炭 Full」：纯煤炭图标模板匹配 + 同行左侧黄色 Full 字样双校验。

        抗图标排列变化（旁边不管有没有钓鱼/考古/漩涡图标）与纵坐标偏移（覆盖 y=125..255）。
        """
        if frame is None or getattr(frame, "size", 0) == 0:
            return None
        tpl = self._io.template_for_match("Drone")
        if tpl is None:
            return None
        fh, fw = frame.shape[:2]
        sx, sy = self._viewport.frame_scale((fh, fw))
        if not region or len(region) != 4:
            region = [
                int(round(700 * sx)),
                int(round(125 * sy)),
                int(round(380 * sx)),
                int(round(130 * sy)),
            ]
        hit = match_one(frame, tpl, float(threshold or 0.80),
                        self._viewport.scales, region)
        if hit is None:
            return None
        score, (cx, cy) = hit
        y1 = max(0, int(round(cy - 22 * sy)))
        y2 = min(fh, int(round(cy + 22 * sy)))
        x1 = max(0, int(round(620 * sx)))
        x2 = max(x1, int(round(cx - 16 * sx)))
        if x2 <= x1 or y2 <= y1:
            return None
        bar = frame[y1:y2, x1:x2]
        b = bar[:, :, 0].astype(np.int16)
        g = bar[:, :, 1].astype(np.int16)
        r = bar[:, :, 2].astype(np.int16)
        yellow_px = int(((r > 200) & (g > 200) & (b < 60)).sum())
        min_yellow = max(30, int(round(80 * sx * sy)))
        if yellow_px < min_yellow:
            return None
        return score, (int(cx), int(cy))

    def _lootbug_counter_detail(self, frame) -> tuple[int | None, str]:
        """读左侧虫图标旁的计数，返回 (数值或None, 状态码: ok/no_template/no_icon/no_digits)。"""
        tpl = self._io.template_for_match("LootbugDriftIcon")
        if tpl is None:
            if not getattr(self, "_lootbug_icon_warned", False):
                self._io.log("缺少 LootbugDriftIcon.png，Lootbug 计数识别不可用，按原位点击")
                self._lootbug_icon_warned = True
            return None, "no_template"
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        counter_region = [
            int(round(LOOTBUG_COUNTER_REGION[0] * sx)),
            int(round(LOOTBUG_COUNTER_REGION[1] * sy)),
            int(round(LOOTBUG_COUNTER_REGION[2] * sx)),
            int(round(LOOTBUG_COUNTER_REGION[3] * sy)),
        ]
        hit = match_one(frame, tpl, LOOTBUG_COUNTER_MIN_SCORE,
                        [max(0.01, sy)], counter_region)
        if hit is None:
            return None, "no_icon"
        _, (cx, cy) = hit
        ih = max(1, int(round(tpl.shape[0] * sy)))
        iw = max(1, int(round(tpl.shape[1] * sx)))
        ix, iy = cx - iw // 2, cy - ih // 2
        fh, fw = frame.shape[:2]
        x0 = max(0, min(ix + iw + 2, fw - 1))
        y0 = max(0, min(iy - 4, fh - 1))
        x1 = min(fw, x0 + max(1, int(round(LOOTBUG_COUNTER_NUM_W * sx))))
        y1 = min(fh, y0 + max(1, int(round(LOOTBUG_COUNTER_NUM_H * sy))))
        crop = frame[y0:y1, x0:x1]
        if crop.size == 0:
            return None, "no_digits"
        b, g, r = cv2.split(crop)
        # 兼容白色常态数字与亮绿色（满囤积态）数字
        mask = (
            ((b > 170) & (g > 170) & (r > 170))
            | ((g > 170) & (r < 200) & (b < 160))
        ).astype(np.uint8) * 255
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                  cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        min_h = max(1, int(round(12 * sy)))
        max_h = max(min_h, int(round(28 * sy)))
        min_w = max(1, int(round(2 * sx)))
        max_w = max(min_w, int(round(16 * sx)))
        min_contour = max(1.0, 8.0 * sx * sy)
        for c in cnts:
            bx, by, bw, bh = cv2.boundingRect(c)
            if (min_h <= bh <= max_h and min_w <= bw <= max_w
                    and cv2.contourArea(c) >= min_contour):
                boxes.append((bx, by, bw, bh, c))
        if not boxes:
            if not getattr(self, "_lootbug_digit_miss_warned", False):
                self._io.log("Lootbug 计数数字区域未识别到白/绿色数字")
                self._lootbug_digit_miss_warned = True
            return None, "no_digits"
        boxes.sort(key=lambda box: box[0])
        left = min(b[0] for b in boxes)
        right = max(b[0] + b[2] for b in boxes)
        top = min(b[1] for b in boxes)
        bottom = max(b[1] + b[3] for b in boxes)
        tight = crop[max(0, top - 2):bottom + 2,
                     max(0, left - 2):right + 2]
        if tight.size == 0:
            return None, "no_digits"

        # 左栏数字和事件计时器用的不是同一套字体，通用 OCR 对单个数字
        # （比如计数只有 2）容易读空。优先用左栏自己的 0~9 二值字模，
        # 每个前景连通块裁出来逐个比对；这块字体实测 IoU 0.94~1.0，白/绿均稳。
        glyphs = getattr(self, "_lootbug_counter_digits", None)
        if glyphs is None:
            glyphs = load_lootbug_counter_digits()
            self._lootbug_counter_digits = glyphs
        if glyphs:
            chars = []
            for bx, by, bw, bh, _ in boxes:
                glyph = mask[by:by + bh, bx:bx + bw].copy()
                if abs(sx - 1) > 0.01 or abs(sy - 1) > 0.01:
                    gw = max(1, int(round(bw / sx)))
                    gh = max(1, int(round(bh / sy)))
                    glyph = cv2.resize(glyph, (gw, gh),
                                       interpolation=cv2.INTER_NEAREST)
                best, best_score = "?", 0.0
                for char, tpl_glyph in glyphs.items():
                    score = self._glyph_iou(glyph, tpl_glyph)
                    if score > best_score:
                        best, best_score = char, score
                if best_score >= LOOTBUG_DIGIT_MIN_SCORE:
                    chars.append(best)
            if chars and len(chars) <= 5:
                return int("".join(chars)), "ok"

        # 字模缺失/不匹配时再退回 RapidOCR（2~4 位数字能读，但单位数可能读空）
        if self._rapid_ocr_engine() is None:
            return None, "no_digits"
        for scale, interp in ((4, cv2.INTER_NEAREST),
                              (4, cv2.INTER_CUBIC),
                              (5, cv2.INTER_NEAREST)):
            big = cv2.resize(tight, None, fx=scale, fy=scale,
                             interpolation=interp)
            text = "".join(line[4] for line in self._rapid_ocr_lines(big))
            text_digits = "".join(ch for ch in text if ch.isdigit())
            if text_digits and len(text_digits) <= 5:
                return int(text_digits), "ok"
        return None, "no_digits"

    @staticmethod
    def _glyph_pad(glyph, canvas_h=26, canvas_w=18):
        out = np.zeros((canvas_h, canvas_w), np.uint8)
        gh, gw = glyph.shape[:2]
        gh = min(gh, canvas_h)
        gw = min(gw, canvas_w)
        y0 = (canvas_h - gh) // 2
        x0 = (canvas_w - gw) // 2
        out[y0:y0 + gh, x0:x0 + gw] = glyph[:gh, :gw]
        return out

    def _glyph_iou(self, a, b):
        pa = self._glyph_pad(a) > 0
        pb = self._glyph_pad(b) > 0
        union = int((pa | pb).sum())
        return float((pa & pb).sum()) / union if union else 0.0

    @staticmethod
    def _time_crop(frame, region):
        crop, _, _ = crop_region(frame, region)
        return crop

    @staticmethod
    def _time_text_valid(text):
        if not text or "?" in text:
            return False
        return bool(re.fullmatch(
            r"(?:\d+d(?:\d+h(?:\d+m)?)?|\d+h(?:\d+m)?|\d+m)",
            text.strip().lower()))

    def _read_time_ocr(self, crop):
        """用 RapidOCR 读 Drone 时间标签，返回归一化后的合法时间（如 2d01h），失败返回空串。"""
        if crop is None or crop.size == 0:
            return ""
        try:
            big = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
            raw = " ".join(line[4] for line in self._rapid_ocr_lines(big))
        except Exception:
            return ""
        text = raw.lower()
        text = text.translate(str.maketrans({"o": "0", "l": "1", "i": "1", "|": "1"}))
        text = re.sub(r"[^0-9dhm]", "", text)
        return text if self._time_text_valid(text) else ""

    def _read_drone_time(self, frame, region, shot_tag=""):
        """Drone 燃料时间：RapidOCR 主用、字模备用。

        OCR 格式不合法时回退字模；OCR 与字模都合法但不一致时按字模为准并记日志。
        """
        crop = self._time_crop(frame, region)
        if crop is None:
            return ""
        glyph = self._read_time_text(frame, region)
        ocr = self._read_time_ocr(crop)
        glyph_ok = self._time_text_valid(glyph)
        if ocr:
            if glyph_ok and ocr != glyph:
                text = glyph
                self._io.log("Drone %s OCR=%s 与字模=%s 不一致，采用字模"
                          % (shot_tag, ocr, glyph))
            else:
                text = ocr
        elif glyph:
            text = glyph
        else:
            text = ""
        return text

    def _read_time_text(self, frame, region):
        """字模方式读 Drone 时间标签（备选），返回识别出的字符串（认不出的记 ?）。"""
        crop = self._time_crop(frame, region)
        if crop is None:
            return ""
        blue = crop[:, :, 0].astype(np.int16)
        green = crop[:, :, 1].astype(np.int16)
        red = crop[:, :, 2].astype(np.int16)
        mask = (((red > 120) & (green > 90) & (blue < 140)).astype(np.uint8)) * 255
        count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        items = []
        for i in range(1, count):
            x, y, ww, hh, area = stats[i]
            if area >= 20 and 12 <= hh <= 30:
                items.append((int(x), int(y), int(ww), int(hh)))
        items.sort(key=lambda it: it[0])
        text = ""
        for (x, y, ww, hh) in items:
            glyph = mask[y:y + hh, x:x + ww]
            best, score = "?", 0.0
            for key, tpl in self._digits.items():
                s = self._glyph_iou(glyph, tpl)
                if s > score:
                    best, score = key, s
            text += best if score >= 0.60 else "?"
        return text

    @staticmethod
    def _time_need_refill(text, max_hours):
        """判断剩余时间是否低于阈值。换算成分钟再比，读不准就按读到的最小值算。

        11h20m → 680 分钟，补；2d00h → 2880 分钟，不补（默认阈值 48 小时）；
        23h → 1380 分钟，补。只有天数读得准、小时位是 ? 的，按小时 0 算。
        """
        if not text:
            return False
        s = text.strip().lower()
        total = 0
        m = re.search(r"(\d+)d", s)
        if m:
            total += int(m.group(1)) * 1440
        m = re.search(r"(\d+)h", s)
        if m:
            total += int(m.group(1)) * 60
        m = re.search(r"(\d+)m", s)
        if m:
            total += int(m.group(1))
        if not re.search(r"\d+[dhm]", s):
            return False
        return total < max_hours * 60

    def drone_fuel_step(self, name, index, step):
        """逐架无人机读燃料剩余时间（OCR 主用、字模备用），低于阈值的点它那一行的 100 燃料按钮。

        点一次会重新截图复查，还是不够就继续点，直到够了或达到 max_clicks。
        5 架处理完后保存一次全屏截图，无论本次有没有补燃料。
        """
        frame = self._io.grab_checked(0.15)
        if frame is None:
            self._io.log("%s 第 %d 步：截不到画面，跳过" % (name, index))
            return
        max_hours = float(step.get("max_hours", 48))
        max_clicks = int(step.get("max_clicks", 30))
        click_wait = float(step.get("click_wait", 0.5))
        slots = step.get("slots") or []
        refilled = 0
        for i, slot in enumerate(slots, 1):
            text = self._read_drone_time(frame, slot.get("label"), "s%d" % i)
            pos = slot.get("pos")
            if not self._time_need_refill(text, max_hours):
                self._io.log("%s 第 %d 步：第 %d 架剩余 %s，不用补"
                          % (name, index, i, text or "?"))
                continue
            if not pos:
                continue
            for attempt in range(1, max_clicks + 1):
                self._io.click(int(pos[0]), int(pos[1]))
                refilled += 1
                self._io.log("%s 第 %d 步：第 %d 架剩余 %s → 点 100 燃料 (%d, %d) 第 %d 次"
                          % (name, index, i, text, int(pos[0]), int(pos[1]), attempt))
                if not self._io.sleep(click_wait):
                    return
                frame = self._io.grab_checked(0.15)
                text = self._read_drone_time(
                    frame, slot.get("label"), "s%dr%d" % (i, attempt))
                if not self._time_need_refill(text, max_hours):
                    self._io.log("%s 第 %d 步：第 %d 架已补到 %s，够了"
                              % (name, index, i, text or "?"))
                    break
                if attempt >= max_clicks:
                    self._io.log("%s 第 %d 步：第 %d 架补了 %d 次还是 %s，先放过"
                              % (name, index, i, attempt, text or "?"))
        if refilled == 0:
            self._io.log("%s 第 %d 步：燃料都够，本次没点" % (name, index))
        shot = self._io.grab_checked(0.15)
        if shot is not None:
            frame = shot
        self.save_shot(frame, "Drone fuel done")
