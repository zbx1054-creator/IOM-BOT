# -*- coding: utf-8 -*-
"""Card 识别器：左侧卡牌/碎片提示框的区域 OCR、投票与点击清理。"""

from __future__ import annotations

import difflib
import re

import cv2
import numpy as np

from ...card_text import repair_card_drone_text, normalize_card_text, parse_card_text, card_structure_check
from .base import RecognizerBase, CARD_BLOCK_GAP, CARD_BLOCK_LEFT, CARD_BLOCK_MIN_H, CARD_BLOCK_MIN_W, CARD_BOX_DARK_MAX, CARD_BOX_EDGE_MIN_FRAC, CARD_BOX_MAX_H, CARD_BOX_MIN_H, CARD_BOX_RIGHT_FRAC, CARD_CLICK_PRESS_MS, CARD_CLICK_RETRIES, CARD_CLICK_WAIT, CARD_CLICK_X, CARD_CLICK_Y, CARD_OCR_REGION, CARD_READ_TRIES, CARD_READ_WAIT, CARD_TEXT_LEFT, CARD_TEXT_RIGHT, CARD_TOP_BAND


class CardRecognizer(RecognizerBase):
    def _card_ocr_region(self, frame):
        """整块左侧区域跑一遍 OCR，返回文本行 [(x0, y0, x1, y1, text)]（整帧坐标）。"""
        if frame is None or frame.size == 0:
            return []
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        ox, oy, rw, rh = CARD_OCR_REGION
        ox, oy = int(round(ox * sx)), int(round(oy * sy))
        rw, rh = int(round(rw * sx)), int(round(rh * sy))
        fh, fw = frame.shape[:2]
        ox = max(0, min(ox, fw - 1))
        oy = max(0, min(oy, fh - 1))
        rw = max(1, min(rw, fw - ox))
        rh = max(1, min(rh, fh - oy))
        roi = frame[oy:oy + rh, ox:ox + rw]
        if roi.size == 0:
            return []
        big = cv2.resize(roi, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        lines = []
        for x0, y0, x1, y1, text in self._rapid_ocr_lines(big):
            lines.append((x0 / 2.0 + ox, y0 / 2.0 + oy,
                          x1 / 2.0 + ox, y1 / 2.0 + oy, text))
        return lines

    @staticmethod
    def _card_noise_line(x0, x1, text):
        """滤掉左侧时间/数量小条和右侧图标里的零碎数字，别混进提示框文字。"""
        w = x1 - x0
        if text.startswith(("—", "-", "–", "·")):
            return True
        if x0 > 300 and w < 120:                  # 右侧图标块里的数字/符号
            return True
        if w < 150 and re.search(r"\d+\s*[dhm]\b", text.lower()):
            return True                            # 4d22h / 1d06h / 178d
        if re.search(r"\d+[dhm]", text.lower()):
            return True                            # 2dOOh / e 2d15• f, 这类识别花的左侧计时行
        if w < 150 and re.match(r"^\d+:\d+$", text.strip()):
            return True                            # 26:40
        if w < 100 and re.match(r"^[\d.,]+$", text.strip()):
            return True                            # 孤立的 1386 / 4.41
        return False

    def _card_blocks(self, frame):
        """把区域 OCR 的文本行按纵向间距聚成一个个提示框，返回 [(x0,y0,x1,y1,text)]。"""
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        gap_max = CARD_BLOCK_GAP * sy
        lines = [l for l in self._card_ocr_region(frame)
                 if not self._card_noise_line(l[0], l[2], l[4])]
        lines.sort(key=lambda l: l[1])
        raw = []
        for line in lines:
            if raw:
                b = raw[-1]
                gap = line[1] - b[3]
                overlap = min(line[2], b[2]) - max(line[0], b[0])
                # OCR 行框会上下重叠（08:33:57 就压了 7~14px），下界别卡死在 -5，
                # 允许重叠到半个行高，不然一个提示框会被拆成单行块
                line_h = max(1.0, line[3] - line[1])
                if -0.5 * line_h <= gap <= gap_max and overlap > 0:
                    b[0] = min(b[0], line[0])
                    b[1] = min(b[1], line[1])
                    b[2] = max(b[2], line[2])
                    b[3] = max(b[3], line[3])
                    b[4].append(line[4])
                    continue
            raw.append([line[0], line[1], line[2], line[3], [line[4]]])

        min_w = CARD_BLOCK_MIN_W * sx
        min_h = CARD_BLOCK_MIN_H * sy
        left_max = CARD_BLOCK_LEFT * sx
        blocks = []
        for b in raw:
            w = b[2] - b[0]
            h = b[3] - b[1]
            if w < min_w or h < min_h or b[0] > left_max:
                continue
            blocks.append((int(b[0]), int(b[1]), int(b[2]), int(b[3]),
                           " ".join(b[4])))
        blocks.sort(key=lambda b: b[1])
        return blocks

    @staticmethod
    def _card_white_variant(crop):
        """白底黑字版本：短行（比如单独一行的 50!）在原图上容易漏，换一张再认一遍。"""
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        mask = (gray > 140).astype(np.uint8) * 255
        out = 255 - mask
        out = cv2.copyMakeBorder(out, 24, 24, 24, 24,
                                 cv2.BORDER_CONSTANT, value=255)
        return cv2.cvtColor(out, cv2.COLOR_GRAY2BGR)

    def _card_ocr_rows(self, crop):
        """对一个裁剪用原图/白底黑字各读一遍，返回 [(y0, y1, text, variant_idx)]。"""
        if crop is None or crop.size == 0:
            return []
        variants = [crop]
        try:
            variants.append(self._card_white_variant(crop))
        except Exception:
            pass
        rows = []
        for vi, img in enumerate(variants):
            big = cv2.resize(img, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            pad = 24 * 3 if vi else 0
            for x0, y0, x1, y1, text in self._rapid_ocr_lines(big):
                if x0 > big.shape[1] * 0.68:
                    continue          # 整行在最右侧：图标/齿轮，不是提示文字
                rows.append((float(y0 - pad), float(y1 - pad), text, vi))
        return rows

    @staticmethod
    def _merge_card_rows(rows, with_variant=False):
        """按纵向重叠合并行；with_variant 时按变体优先级保留文本。"""
        if with_variant:
            rows = sorted(rows, key=lambda t: (t[0], t[3]))
        else:
            rows = sorted(rows, key=lambda t: t[0])
        merged = []
        for row in rows:
            if with_variant:
                y0, y1, text, vi = row
            else:
                y0, y1, text = row
                vi = 0
            if y1 <= y0:
                y1 = y0 + 10
            hit = None
            for m in merged:
                inter = min(y1, m[1]) - max(y0, m[0])
                if inter > 0 and inter / max(1.0, min(y1 - y0, m[1] - m[0])) > 0.5:
                    hit = m
                    break
            if hit is None:
                merged.append([y0, y1, text, vi] if with_variant else [y0, y1, text])
            elif with_variant:
                if vi < hit[3] and len(text) >= len(hit[2]):
                    hit[2] = text
                    hit[3] = vi
            elif len(text) > len(hit[2]):
                hit[2] = text
        return merged

    def _card_ocr_text(self, crop):
        """对一个提示框面板 OCR 两遍（原图 + 白底黑字），按行合并成一句。"""
        rows = self._card_ocr_rows(crop)
        merged = self._merge_card_rows(rows, with_variant=True)
        return " ".join(m[2] for m in merged).strip()

    def _card_ocr_texts(self, crop):
        """对一个提示框裁剪分别用原图 / 白底黑字各读一遍，返回每个变体的整句。

        不把两个变体拼成一句（以前撞上就会拼出重复句），各变体单独送句式解析，
        由上层按票数选一致的整句。
        """
        rows = self._card_ocr_rows(crop)
        if not rows:
            return []
        outs = []
        for vi in range(max(r[3] for r in rows) + 1):
            vrows = [(y0, y1, text) for y0, y1, text, v in rows if v == vi]
            merged = self._merge_card_rows(vrows)
            text = " ".join(m[2] for m in merged).strip()
            if text:
                outs.append(text)
        return outs

    def _card_edge_lines(self, frame):
        """找左侧提示框的横向描边行（贯穿框宽的亮色细线），返回 [(y0, y1)]。"""
        h, w = frame.shape[:2]
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        x0, x1 = int(10 * sx), min(w, int(430 * sx))
        if x1 <= x0 + 10:
            return []
        sub = gray[:, x0:x1]
        frac = ((sub > 45) & (sub < 230)).mean(axis=1)
        y_lo, y_hi = int(700 * sy), min(h, int(1600 * sy))
        lines = []
        cur = None
        for y in range(y_lo, y_hi):
            if frac[y] > CARD_BOX_EDGE_MIN_FRAC:
                if cur is not None and y - cur[1] <= 4:
                    cur[1] = y
                else:
                    if cur is not None:
                        lines.append(tuple(cur))
                    cur = [y, y]
            elif cur is not None:
                lines.append(tuple(cur))
                cur = None
        if cur is not None:
            lines.append(tuple(cur))
        return lines

    def _card_box_of_block(self, frame, block):
        """以 OCR 块 bbox 为锚定出所在提示框 (x0,y0,x1,y1)；定不出来返回 None。

        上下边取块上方/下方最近的描边行；右边取框内暗色列的右端；
        提示框大小随文字变，这四边每帧现算，不依赖固定尺寸。
        """
        h, w = frame.shape[:2]
        sx, sy = self._viewport.frame_scale(frame.shape[:2])
        x0, y0, x1, y1 = block[:4]
        lines = self._card_edge_lines(frame)
        above = [l for l in lines if l[1] <= y0 + 2 * sy]
        below = [l for l in lines if l[0] >= y1 - 2 * sy]
        if not above or not below:
            return None
        top, bot = above[-1][0], below[0][1]
        if not (CARD_BOX_MIN_H * sy <= bot - top <= CARD_BOX_MAX_H * sy):
            return None
        dark = frame.max(axis=2) < CARD_BOX_DARK_MAX
        right_lim = min(w, int(620 * sx))
        col = dark[top + 4:bot - 4, :right_lim].mean(axis=0)
        right = 0
        for x in range(len(col)):
            if col[x] > CARD_BOX_RIGHT_FRAC:
                right = x
            elif x - right > int(24 * sx):
                break
        if right < x1 - 5 or right < int(120 * sx):
            return None
        return 0, int(top), int(min(w - 1, right)), int(bot)

    def _card_read_frame(self, frame, block):
        """读一帧里最上面那块提示框：框内裁剪 OCR → 各变体过句式解析 → 结构校验。

        返回 (候选整句列表, 原始识别串, 结构拦截原因)。
        候选保留同帧内不同裁剪/变体的重复读法用于支持度；上层按帧去重计独立票，
        票数相同时再按同帧支持度裁决。框定不出来时退回旧的逐级放宽读法，但同样要过句式解析校验。结构校验判定为 OCR
        错词/碎片的候选直接作废（不写日志，交给重读/未识别流程）。对不上任何句式的读法直接忽略。
        """
        x0, y0, x1, y1 = block[:4]
        self._card_fallback_used = False
        sx, _ = self._viewport.frame_scale(frame.shape[:2])
        box = self._card_box_of_block(frame, block)
        if box:
            bx0, by0, bx1, by1 = box
            crops = [frame[by0 + 2:by1 - 1, bx0:bx1 - 1]]
            # 框内裁剪对边界很敏感（实测框宽 475 时 OCR 会漏词、445 就正常），
            # 再补一张右边界收到「文字块右边 +24px」的紧裁剪，两张一起投票
            cap = min(bx1 - 1, int(x1 + 24 * sx))
            if cap < bx1 - 1 - 8:
                crops.append(frame[by0 + 2:by1 - 1, bx0:max(0, cap)])
            texts = []
            for crop in crops:
                texts.extend(self._card_ocr_texts(crop))
        else:
            self._card_fallback_used = True
            texts = [self._card_top_text(frame, x0, y0, x1, y1, block[4])]
        cands, raws, rejects = [], [], []
        for t in texts:
            if not t:
                continue
            raws.append(t)
            res = parse_card_text(t)
            if not res:
                continue
            canon, kind = res
            if kind == "drone":
                rebuilt = repair_card_drone_text(canon, self._card_drone_names())
                if rebuilt:
                    canon = rebuilt
                else:
                    self._card_learn_drone_name(canon)
                if not parse_card_text(canon):
                    continue
            ok, why = card_structure_check(canon, kind)
            if not ok:
                rejects.append(why)
                continue
            cands.append(canon)          # 保留重复用于同帧支持度；独立票由上层按帧去重
        return cands, " ｜ ".join(raws), "；".join(dict.fromkeys(rejects))

    @staticmethod
    def _card_text_ok(text):
        """判断 OCR 出来的是不是一句正常提示框文字，挡掉 iiE'、53 这类残字。"""
        t = (text or "").strip()
        if len(t) < 6:
            return False
        if re.search(r"[A-Za-z]{3,}", t):
            return True
        if re.search(r"\(\s*\d+\s*/\s*\d+\s*\)", t):
            return True
        return False

    @staticmethod
    def _card_text_complete(text):
        """整句应该以感叹号/括号/句号这类收尾；停在字母或数字上多半被切了半句。

        2026-12-15 05:39 的 `in Drone i 5` 就是这种情况：字数够、也过得了
        _card_text_ok，但明显缺后半句，得继续放宽裁剪重读。
        """
        t = (text or "").strip()
        if not t:
            return False
        if re.search(r"[!?.)\]}…:：]\s*$", t):
            return True
        # `Rolled on: 70/43` 这类以数字收尾的也算整句（有冒号/斜杠撑着）
        if re.search(r"\d\s*$", t) and re.search(r"[:/]", t):
            return True
        return False

    @staticmethod
    def _card_fix_text(text):
        """fallback 重读用的补充修正；空白整理和句首裁剪在 normalize_card_text 里。

        额外处理：句首 `- 10 u` 杂前缀、漏掉 `on:` 的 `Rolled 207/522`、
        `Very lucky!` 后粘上的计时条垃圾（`lucky!` 之后全截掉）。
        """
        t = normalize_card_text(text)
        t = re.sub(r"^[-\u2013]\s*\d{1,3}\s*[A-Za-z]?\s*(?=[A-Z][a-z]{2,})", "", t)
        t = re.sub(r"\bRolled\s+(\d+\s*/\s*\d+)", r"Rolled on: \1", t)
        m = re.search(r"[A-Za-z]*ucky!", t)
        if m:
            t = t[:m.end()]
        return t.strip("'\"`´‘’“”|_~ \t")

    def _card_drone_names(self):
        """已经读到过的 Drone 名字：从历史 card-shots 文件名里学，边跑边补。

        Drone 不止 Chain / Void / Prism，新名字第一次出现时只能按 OCR 原样记，
        读对了就进这个集合；以后同名字被拆开时用它模糊匹配修回来。
        """
        pool = getattr(self, "_card_drone_pool", None)
        if pool is not None:
            return pool
        pool = set()
        for _day_dir, fn, _p in self._card_shot_files():
            m = re.search(r"_([A-Za-z]{3,})_Drone_is_now_Grade", fn)
            if m:
                pool.add(m.group(1))
        self._card_drone_pool = pool
        return pool

    def _card_learn_drone_name(self, text):
        m = re.match(r"([A-Za-z]{3,})\s+Drone\s+is\s+now\s+Grade\s+\d+\s*!$",
                     (text or "").strip(), re.IGNORECASE)
        if m:
            pool = getattr(self, "_card_drone_pool", None)
            if pool is not None:
                pool.add(m.group(1))

    def _card_repair_drone(self, text):
        rebuilt = repair_card_drone_text(text, self._card_drone_names())
        if rebuilt:
            return rebuilt
        self._card_learn_drone_name(text)
        return text

    def _card_top_text(self, frame, x0, y0, x1, y1, region_text):
        """把块内整句和按 bbox 逐级放宽的重读结果放一起，投票选最一致的一句。

        重读顺序：bbox+12 → bbox+24 → 提示框整行（左右到 CARD_TEXT_LEFT/RIGHT，
        上下 24/48）。候选间按「和其他候选的相似度总和」投票（medoid），平票取
        更长的，免得某一次读残/粘了前缀的候选把整句带偏。
        2026-12-15 05:39 的 `Chain Drone is now Grade 107!` 是 bbox 右边缘停在
        `is` 上，前两级只读出 `in Drone i 5`，走到整行重读 + Drone 模板重建才对。
        2026-12-16 08:33:57 的行框上下重叠把四行拆成单行块，单行 bbox 重读读出
        `You Tier Oil t Arch w r her, mr.` 以句号收尾就溜了过去；行合并已放宽，
        整句候选现在一起投票。
        """
        fh, fw = frame.shape[:2]
        cands = []
        region_fixed = self._card_repair_drone(self._card_fix_text(region_text))
        if region_fixed:
            cands.append(region_fixed)
        narrow = (max(0, x0 - 12), min(fw, x1 + 12))
        narrow2 = (max(0, x0 - 24), min(fw, x1 + 24))
        sx, _ = self._viewport.frame_scale(frame.shape[:2])
        wide = (max(0, int(round(CARD_TEXT_LEFT * sx))),
                min(fw, int(round(CARD_TEXT_RIGHT * sx))))
        plan = ((12, narrow), (24, narrow2), (24, wide), (48, wide))
        for pad, (left, right) in plan:
            crop = frame[max(0, y0 - pad):min(fh, y1 + pad), left:right]
            if crop.size == 0:
                continue
            text = self._card_repair_drone(self._card_fix_text(self._card_ocr_text(crop)))
            if text:
                cands.append(text)
        if not cands:
            return ""
        ok = [c for c in cands if self._card_text_ok(c)] or cands
        complete = [c for c in ok if self._card_text_complete(c)]
        pool = complete or ok
        best, best_key = None, None
        for c in pool:
            votes = sum(difflib.SequenceMatcher(None, c, o).ratio() for o in pool)
            key = (round(votes, 3), len(c))
            if best_key is None or key > best_key:
                best, best_key = c, key
        return best

    def _vote_top_card(self, frame, top, sy):
        """对最上面的提示框多次重读并投票。

        返回 (status, text, raws, rejects, shot_frame, sx)；
        status 为 ok / vanished / stop。
        """
        votes = {}
        support = {}
        raws = []
        rejects = []
        shot_frame = frame
        sx = self._viewport.frame_scale(frame.shape[:2])[0]
        fallback_used = False
        for attempt in range(CARD_READ_TRIES):
            if attempt > 0:
                if not self._io.sleep(CARD_READ_WAIT):
                    self._card_fallback_used = fallback_used
                    return "stop", None, raws, rejects, shot_frame, sx
                f2 = self._io.grab_checked(0.3)
                if f2 is None:
                    continue
                b2 = self._card_blocks(f2)
                if not b2:
                    self._card_fallback_used = fallback_used
                    return "vanished", None, raws, rejects, shot_frame, sx
                if not (CARD_TOP_BAND[0] * sy <= b2[0][1] <= CARD_TOP_BAND[1] * sy):
                    continue
                frame, top = f2, b2[0]
            sx = self._viewport.frame_scale(frame.shape[:2])[0]
            cands, raw, reject = self._card_read_frame(frame, top)
            fallback_used = fallback_used or getattr(self, "_card_fallback_used", False)
            shot_frame = frame
            if raw:
                raws.append(raw)
            if reject:
                rejects.append(reject)
            for c in cands:
                support[c] = support.get(c, 0) + 1
            for c in dict.fromkeys(cands):
                votes[c] = votes.get(c, 0) + 1
            if votes and max(votes.values()) >= 2:
                break

        self._card_fallback_used = fallback_used
        text = None
        if votes:
            winner = max(votes.items(),
                         key=lambda kv: (kv[1], support.get(kv[0], 0)))
            if winner[1] >= 2:
                text = winner[0]
        return "ok", text, raws, rejects, shot_frame, sx

    def _log_card_result(self, text, raws, rejects, shot_frame):
        """记录一次提示框识别结果并保存对应截图。"""
        if text:
            self.save_shot(shot_frame, text)
            self._io.log("[card] %s" % text)
        else:
            raw_show = " ｜ ".join(dict.fromkeys(r for r in raws if r)) or "（无文字）"
            shot = self.save_shot(
                shot_frame, "UNREAD %s" % raw_show[:120], force=True)
            reason = " ｜ 拦截：%s" % "；".join(dict.fromkeys(rejects)) if rejects else ""
            self._io.log("[card] （文字未识别）原始识别：%s%s ｜ 截图：%s"
                      % (raw_show[:200], reason, shot or "（未保存）"))

    def _log_card_fallback_vanished(self, top, shot_frame, raws):
        """兜底重读期间提示框已消失：只留一张说明截图，不点击、不记异常。"""
        raw_show = " ｜ ".join(dict.fromkeys(r for r in raws if r)) or "（无文字）"
        key = (int(top[0]) if top else -1, int(top[1]) if top else -1,
               raw_show[:80])
        seen = getattr(self, "_card_fallback_shot_keys", None)
        if seen is None:
            seen = set()
            self._card_fallback_shot_keys = seen
        if key in seen:
            return
        seen.add(key)
        shot = self.save_shot(
            shot_frame, "VANISHED %s" % raw_show[:120], force=True)
        self._io.log("卡牌提示框兜底读取时框已消失，未点击 ｜ 原始识别：%s ｜ 截图：%s"
                  % (raw_show[:200], shot or "（未保存）"))

    @staticmethod
    def _card_popup_same(block, last_popup):
        """当前最上面的文字块是否仍是刚处理过的同一个提示框。

        慢速模拟器可能吞掉第一次点击，下一轮 OCR 到同一块提示框时据此只补点，
        不重复写 [card] 日志、不重复计数。数字变了（如 (5/10) -> (6/10)）按新提示处理。
        """
        if block is None or not last_popup:
            return False
        cur = normalize_card_text(str(block[4] or ""))
        cur_low = cur.lower()
        if not cur_low:
            return True
        refs = [last_popup.get("block_text", ""), last_popup.get("text", "")]
        refs.extend(last_popup.get("raws") or [])
        cur_nums = re.findall(r"\d+", cur_low)
        for ref in refs:
            ref_low = normalize_card_text(str(ref or "")).lower()
            if not ref_low:
                continue
            if cur_low == ref_low:
                return True
            if (cur_nums == re.findall(r"\d+", ref_low)
                    and difflib.SequenceMatcher(None, cur_low, ref_low).ratio() >= 0.88):
                return True
        return False

    def clear_card_popups(self):
        """作为 Card 子脚本执行时，把左侧那一叠卡牌/碎片提示框逐个记文字并点掉。

        固定点击点：最上面提示框的中心 (CARD_CLICK_X, CARD_CLICK_Y)。
        左下角最多同时显示 4 个，之前累计的会排队，点掉一个补一个。
        不设时间上限：点完重新 OCR，连续两次一个框都扫不到才算清空。

        读取流程：框内裁剪 OCR（两个变体各读一遍）→ 句式解析校验 → 投票。
        同一帧内多个裁剪/变体的重复读法只算一票，至少两次独立重读一致（≥2 票）
        才写正式日志，票数相同按同帧支持度裁决；读不出来就隔 0.35s 重截帧重读（最多 3 次），
        还不行就保留截图，日志写「（文字未识别）」+ 原始识别串 + 截图文件名，方便后期核对。
        点击后下一轮若仍识别到同一提示框（慢速时点击被吞），只补点不重复记日志/计数，
        最多补点 CARD_CLICK_RETRIES 次。
        """
        cleared = 0
        empty_confirm = 0
        last_popup = None
        stuck = False
        self._card_fallback_shot_keys = set()

        while not self._io.is_stopped():
            if self._io.paused:
                if not self._io.sleep(0.4):
                    return cleared
                continue
            frame = self._io.grab_checked(0.3)
            if frame is None:
                if self._io.is_stopped():
                    return cleared
                continue
            blocks = self._card_blocks(frame)
            top = blocks[0] if blocks else None
            sx, sy = self._viewport.frame_scale(frame.shape[:2])
            if top is not None and not (CARD_TOP_BAND[0] * sy <= top[1] <= CARD_TOP_BAND[1] * sy):
                # 最上面的文字块不在提示框那一格：当空处理，避免把下方 UI 噪声点掉
                top = None
            if top is None:
                empty_confirm += 1
                if empty_confirm >= 2:
                    break
                if not self._io.sleep(0.35):
                    return cleared
                continue
            empty_confirm = 0

            if self._card_popup_same(top, last_popup):
                if last_popup["retries"] >= CARD_CLICK_RETRIES:
                    stuck = True
                    if cleared:
                        cleared -= 1
                    self._io.log("卡牌提示框补点 %d 次后仍未消失，先跳过本轮清理"
                              % CARD_CLICK_RETRIES)
                    break
                last_popup["retries"] += 1
                self._io.log("卡牌提示框点击后仍在，补点第 %d 次" % last_popup["retries"])
                self._io.click(int(CARD_CLICK_X * sx), int(CARD_CLICK_Y * sy),
                            press_ms=CARD_CLICK_PRESS_MS)
                if not self._io.sleep(CARD_CLICK_WAIT):
                    return cleared
                continue

            status, text, raws, rejects, shot_frame, sx = \
                self._vote_top_card(frame, top, sy)
            if status == "stop":
                return cleared
            if status == "vanished":
                if getattr(self, "_card_fallback_used", False):
                    self._log_card_fallback_vanished(top, shot_frame, raws)
                continue          # 提示框自己消失了（被别的逻辑点掉/淡出），不点不记

            self._log_card_result(text, raws, rejects, shot_frame)
            last_popup = {
                "block_text": normalize_card_text(str(top[4] or "")),
                "text": text or "",
                "raws": list(raws or []),
                "retries": 0,
            }
            self._io.click(int(CARD_CLICK_X * sx), int(CARD_CLICK_Y * sy),
                        press_ms=CARD_CLICK_PRESS_MS)
            cleared += 1
            if not self._io.sleep(CARD_CLICK_WAIT):
                return cleared

        if stuck:
            if cleared:
                self._io.log("卡牌提示框清理结束（共消除 %d 个，最后一个补点后仍未消失）"
                          % cleared)
        elif cleared:
            self._io.log("卡牌提示框已清空（共消除 %d 个）" % cleared)
        return cleared
