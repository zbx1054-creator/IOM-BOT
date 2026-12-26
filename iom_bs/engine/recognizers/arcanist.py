# -*- coding: utf-8 -*-
"""Arcanist 识别器：Satchel / 当前 Essence / 战斗状态读取。"""

from __future__ import annotations

import re

import cv2

from ...vision import crop_region, template_at_scale
from .base import RecognizerBase, ESSENCE_BATTLE_REGION, ESSENCE_BATTLE_SCALES, ESSENCE_COUNT_SUFFIX, ESSENCE_ICON_MARGIN, ESSENCE_ICON_MIN_SCORE, ESSENCE_ICON_ORDER, ESSENCE_ICON_REGION, ESSENCE_NUMBER_Y, ESSENCE_OCR_SCALES, ESSENCE_PAD, ESSENCE_SATCHEL_CELLS


class ArcanistRecognizer(RecognizerBase):
    @staticmethod
    def _parse_essence_count(text):
        """把 `1049` / `15.5k` 这类计数转成可比较的数值；解析失败返回 None。"""
        raw = "".join(str(text or "").lower().split())
        m = re.search(r"(\d+(?:[.,]\d+)?)([a-z]*)", raw)
        if not m:
            return None
        number = float(m.group(1).replace(",", "."))
        suffix = m.group(2)
        if not suffix:
            return number
        scale = ESSENCE_COUNT_SUFFIX.get(suffix)
        return None if scale is None else number * scale

    def read_essence_satchel(self, frame):
        """读取 Satchel 第一排 5 格 Essence 数量。

        返回 [(格位, 原始读数, 数值或 None)]；剪影/空位不返回，
        本格有白字但三档倍率都解析失败的保留 None 交给调用方中止调整。
        """
        if frame is None:
            return []
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        out = []
        for idx, (bx, by, bw, bh) in enumerate(ESSENCE_SATCHEL_CELLS):
            box = [int(round(bx * sx)), int(round(by * sy)),
                   max(1, int(round(bw * sx))), max(1, int(round(bh * sy)))]
            cell, _, _ = crop_region(frame, box)
            if cell is None:
                continue
            y0 = max(0, min(cell.shape[0] - 1, int(round(ESSENCE_NUMBER_Y[0] * sy))))
            y1 = max(y0 + 1, min(cell.shape[0], int(round(ESSENCE_NUMBER_Y[1] * sy))))
            strip = cell[y0:y1, :]
            if strip.size == 0:
                continue
            white = ((strip[:, :, 0] > 200) & (strip[:, :, 1] > 200)
                     & (strip[:, :, 2] > 200))
            if not white.any():
                continue
            padded = cv2.copyMakeBorder(
                strip, ESSENCE_PAD, ESSENCE_PAD, ESSENCE_PAD, ESSENCE_PAD,
                cv2.BORDER_CONSTANT, value=(0, 0, 0))
            gray = cv2.cvtColor(padded, cv2.COLOR_BGR2GRAY)
            votes = {}
            raw_last = ""
            for scale in ESSENCE_OCR_SCALES:
                big = cv2.resize(gray, None, fx=scale, fy=scale,
                                 interpolation=cv2.INTER_CUBIC)
                raw = self._rapid_ocr_rec(big)
                if raw and not raw_last:
                    raw_last = raw
                value = self._parse_essence_count(raw)
                if value is None:
                    continue
                if value not in votes:
                    votes[value] = [0, raw]
                votes[value][0] += 1
            if not votes:
                out.append((idx, raw_last, None))
                continue
            best = max(votes, key=lambda v: votes[v][0])
            out.append((idx, votes[best][1], best))
        return out

    def _match_essence_icon(self, frame):
        """Essence 子页左上角当前种类图标匹配。

        返回 (格位或 None, 最高分种类名, 最高分, 第二名分)；最高分 ≥
        ESSENCE_ICON_MIN_SCORE 且领先第二名 ≥ ESSENCE_ICON_MARGIN 才算命中。
        """
        if frame is None or not self._essence_icons:
            return None, "", 0.0, 0.0
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        box = [int(round(ESSENCE_ICON_REGION[0] * sx)),
               int(round(ESSENCE_ICON_REGION[1] * sy)),
               max(1, int(round(ESSENCE_ICON_REGION[2] * sx))),
               max(1, int(round(ESSENCE_ICON_REGION[3] * sy)))]
        crop, _, _ = crop_region(frame, box)
        if crop is None:
            return None, "", 0.0, 0.0
        scores = []
        for idx, key in enumerate(ESSENCE_ICON_ORDER):
            tpl = self._essence_icons.get(key)
            if tpl is None:
                continue
            img = template_at_scale(tpl, sx)
            th, tw = img.shape[:2]
            if th > crop.shape[0] or tw > crop.shape[1]:
                continue
            result = cv2.matchTemplate(crop, img, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, _ = cv2.minMaxLoc(result)
            scores.append((float(max_val), idx, key))
        if not scores:
            return None, "", 0.0, 0.0
        scores.sort(reverse=True)
        top_score, top_idx, top_key = scores[0]
        second = scores[1][0] if len(scores) > 1 else 0.0
        if (top_score >= ESSENCE_ICON_MIN_SCORE
                and top_score - second >= ESSENCE_ICON_MARGIN):
            return top_idx, top_key, top_score, second
        return None, top_key, top_score, second

    def read_essence_current(self, frame):
        """读 Essence 子页当前采集种类，返回 (格位或 None, 说明文字)。

        按左上角当前种类图标判定；认不出返回 None，说明文字里带图标最高分与第二名分。
        """
        icon_idx, top_key, top_score, second = self._match_essence_icon(frame)
        if icon_idx is not None:
            return icon_idx, "%s（%.2f）" % (top_key, top_score)
        detail = "图标最高 %s %.2f，第二名 %.2f" % (top_key or "无", top_score, second)
        return None, detail

    def read_essence_battle(self, frame):
        """识别 Essence 子页战斗状态，返回 (状态, 剩余血量比例或 None, OCR 原文)。

        状态："respawn"=战斗结束等刷新；"battle"=战斗中（比例可解析）；
        None=认不出。区域同时覆盖血条框与 Respawn 框，按 OCR 文字区分。
        """
        if frame is None:
            return None, None, ""
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        box = [int(round(ESSENCE_BATTLE_REGION[0] * sx)),
               int(round(ESSENCE_BATTLE_REGION[1] * sy)),
               max(1, int(round(ESSENCE_BATTLE_REGION[2] * sx))),
               max(1, int(round(ESSENCE_BATTLE_REGION[3] * sy)))]
        crop, _, _ = crop_region(frame, box)
        if crop is None:
            return None, None, ""
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        last = ""
        for scale in ESSENCE_BATTLE_SCALES:
            big = cv2.resize(gray, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)
            raw = self._rapid_ocr_rec(big)
            if raw:
                last = raw
            if "respawn" in raw.lower():
                return "respawn", None, raw
            m = re.search(r"(\d+)\s*/\s*(\d+)", raw)
            if m and int(m.group(2)) > 0:
                return "battle", int(m.group(1)) / int(m.group(2)), raw
        return None, None, last
