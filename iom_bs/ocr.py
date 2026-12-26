# -*- coding: utf-8 -*-
"""RapidOCRLite 封装：懒加载、模型路径、行识别结果整形、单行识别。

模型外置在根目录 models\\rapidocr（纯 ASCII 路径），不打包进 EXE、缺失不联网。
"""

from __future__ import annotations

import os
import re

import numpy as np

from .config import BASE_DIR


class RapidOcr:
    """RapidOCR 懒加载封装：首次调用时才加载模型；失败只告警一次。"""

    def __init__(self, log=None, model_dir=None):
        self._log = log
        self._model_dir = model_dir
        self._engine = None
        self._init_failed = False
        self._warned = False

    def _warn(self, text):
        if self._warned:
            return
        self._warned = True
        if self._log is not None:
            self._log(text)

    def _resolve_model_dir(self):
        if self._model_dir:
            return self._model_dir
        env = os.environ.get("RAPIDOCR_MODEL_DIR")
        candidates = [env] if env else []
        candidates.append(
            # 模型外置在根目录 models\rapidocr（纯 ASCII 路径），不打包进 EXE。
            os.path.join(BASE_DIR, "models", "rapidocr"))
        required = ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx",
                    "ppocrv6_dict.txt")
        for path in candidates:
            if all(os.path.isfile(os.path.join(path, name)) for name in required):
                return path
        return candidates[0]

    def engine(self):
        if self._engine is not None:
            return self._engine
        if self._init_failed:
            return None
        try:
            from rapidocr import RapidOCR
            model_dir = self._resolve_model_dir()
            params = {
                "Global.log_level": "error",
                "Global.use_cls": False,
                "Global.model_root_dir": model_dir,
                "Det.model_path": os.path.join(model_dir, "PP-OCRv6_det_small.onnx"),
                "Rec.model_path": os.path.join(model_dir, "PP-OCRv6_rec_small.onnx"),
                "Rec.rec_keys_path": os.path.join(model_dir, "ppocrv6_dict.txt"),
            }
            missing = [path for key, path in params.items()
                       if key.endswith(("model_path", "rec_keys_path"))
                       and not os.path.isfile(path)]
            if missing:
                raise FileNotFoundError("模型缺失：%s" % missing[0])
            engine = RapidOCR(params=params)
            self._engine = engine
            return engine
        except Exception as exc:
            self._init_failed = True
            self._warn("RapidOCR 初始化失败：%s" % exc)
            return None

    def lines(self, img):
        """RapidOCR 识别一张图，返回 [(x0, y0, x1, y1, text)]。"""
        if img is None or getattr(img, "size", 0) == 0:
            return []
        engine = self.engine()
        if engine is None:
            return []
        try:
            # 单行数字识别会把引擎参数改成 use_det=False，这里显式恢复检测模式
            res = engine(img, use_det=True, use_cls=False, use_rec=True)
        except Exception as exc:
            self._warn("OCR 识别失败：%s" % exc)
            return []
        txts = getattr(res, "txts", None) or []
        boxes = getattr(res, "boxes", None)
        if boxes is None:
            return []
        boxes = list(boxes)
        if len(boxes) != len(txts):
            return []
        raw = []
        for box, txt in zip(boxes, txts):
            text = (txt or "").strip()
            if not text or not re.search(r"[A-Za-z0-9]", text):
                continue
            try:
                pts = np.asarray(box, dtype=np.float64).reshape(-1, 2)
            except Exception:
                continue
            if pts.shape[0] < 2:
                continue
            x0 = float(pts[:, 0].min())
            y0 = float(pts[:, 1].min())
            x1 = float(pts[:, 0].max())
            y1 = float(pts[:, 1].max())
            raw.append((x0, y0, x1, y1, text))
        if not raw:
            return []
        # RapidOCR 有时会把同一行拆成多个词框，这里按纵向重叠 + 横向间距
        # 重新拼成视觉行，避免后续按行聚合时丢词。
        raw.sort(key=lambda item: ((item[1] + item[3]) / 2.0, item[0]))
        groups = []
        for x0, y0, x1, y1, text in raw:
            h = max(1.0, y1 - y0)
            hit = None
            for g in groups:
                gh = max(1.0, g[3] - g[1])
                inter = min(y1, g[3]) - max(y0, g[1])
                if inter / max(1.0, min(h, gh)) <= 0.5:
                    continue
                gap = max(x0 - g[2], g[0] - x1)
                if gap <= max(24.0, max(h, gh) * 1.2):
                    hit = g
                    break
            if hit is None:
                groups.append([x0, y0, x1, y1, [(x0, text)]])
            else:
                hit[0] = min(hit[0], x0)
                hit[1] = min(hit[1], y0)
                hit[2] = max(hit[2], x1)
                hit[3] = max(hit[3], y1)
                hit[4].append((x0, text))
        lines = []
        for x0, y0, x1, y1, parts in sorted(groups, key=lambda g: g[1]):
            parts.sort(key=lambda p: p[0])
            lines.append((x0, y0, x1, y1, " ".join(p[1] for p in parts)))
        return lines

    def rec(self, img):
        """RapidOCR 单行识别（关闭检测），用于 Satchel 数字条等小图。"""
        if img is None or getattr(img, "size", 0) == 0:
            return ""
        engine = self.engine()
        if engine is None:
            return ""
        try:
            res = engine(img, use_det=False, use_cls=False, use_rec=True)
        except Exception as exc:
            self._warn("Essence OCR 识别失败：%s" % exc)
            return ""
        txts = getattr(res, "txts", None) or []
        return " ".join(str(t).strip() for t in txts if str(t).strip())