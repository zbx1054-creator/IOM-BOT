# -*- coding: utf-8 -*-
"""日志页纯数据模型（不依赖 Qt）：过滤、精简、搜索、15 分钟统计、历史日志增量读取。

日志分类规则全部复用 logbus（is_abnormal_entry / is_success_entry / log_tag 等），
界面只渲染 LogEntry；「清空视图」只清显示缓存，不动统计（统计独立累计并按墙钟 15 分钟滚动）。
"""

from __future__ import annotations

import os
import re
import time
from collections import deque

from ..contracts import LogEntry
from ..logbus import CHIP_FILTERS, classify_entry, item_from_text, line_matches_filter

MAX_LOG_LINES = 2000
STATS_WINDOW_SECONDS = 15 * 60
HISTORY_TAIL_BYTES = 256 * 1024

# 精简模式保留的关键词（结果行由 category 判定：ok / warn 都算结果；这里收轮次小结与启停）
COMPACT_KEYWORDS = (
    "轮结束", "本轮完成", "空档结束", "执行间隔", "开始运行", "开始挂机",
    "已暂停", "继续运行", "暂停", "继续", "停止", "引擎", "空档", "gift",
)

_STAMP_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})\]\s?(.*)$")
_LOG_NAME_RE = re.compile(r"run-\d{8}\.log")


def is_compact_entry(entry: LogEntry) -> bool:
    """精简模式：异常/成功结果行 + 轮次小结 + 开始暂停停止 + 空档与 gift。"""
    if entry.category in ("ok", "warn"):
        return True
    return any(word in entry.text for word in COMPACT_KEYWORDS)


def parse_search_terms(keyword: str) -> list[str]:
    """搜索词按 `|` 拆成多词 OR，不区分大小写；空词丢弃。"""
    return [part.strip().lower() for part in str(keyword or "").split("|") if part.strip()]


class LogStats:
    """15 分钟滚动统计：异常 > 成功 > 普通，按墙钟过期（暂停/清空视图都不影响）。"""

    def __init__(self, window_seconds: int = STATS_WINDOW_SECONDS):
        self.window = window_seconds
        self._items: deque[tuple[float, str]] = deque()

    def add(self, category: str, ts: float | None = None):
        now = time.time() if ts is None else ts
        self._items.append((now, category or "normal"))
        self._prune(now)

    def _prune(self, now: float):
        while self._items and now - self._items[0][0] > self.window:
            self._items.popleft()

    def counts(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        self._prune(now)
        out = {"ok": 0, "warn": 0, "normal": 0}
        for _ts, cat in self._items:
            if cat in out:
                out[cat] += 1
        out["total"] = out["ok"] + out["warn"] + out["normal"]
        return out

    def status(self, now: float | None = None) -> str:
        counts = self.counts(now)
        if counts["warn"] > 0:
            return "有异常"
        return "状态良好" if counts["total"] > 0 else "暂无数据"


class LogModel:
    """当前日志视图模型：保存最近 MAX_LOG_LINES 条，按筛选条件输出匹配项。"""

    def __init__(self, max_lines: int = MAX_LOG_LINES):
        self.max_lines = max_lines
        self._records: list[LogEntry] = []
        self.stats = LogStats()
        self.script: str | None = None    # None=全部；其余=脚本名
        self.chip: str | None = None      # "card" / "gift" / "warn" / None
        self.compact = False
        self.search = ""

    def append(self, entries: list[LogEntry]):
        for entry in entries:
            self._records.append(entry)
            self.stats.add(entry.category)
        overflow = len(self._records) - self.max_lines
        if overflow > 0:
            del self._records[:overflow]

    def clear_view(self):
        """清空当前视图（仅内存显示，不影响统计）。"""
        self._records.clear()

    def set_script(self, script: str | None):
        self.script = script or None

    def set_chip(self, chip: str | None):
        self.chip = chip if chip in CHIP_FILTERS else None

    def set_compact(self, compact: bool):
        self.compact = bool(compact)

    def set_search(self, keyword: str):
        self.search = keyword or ""

    def matches(self, entry: LogEntry) -> bool:
        if self.script:
            if entry.item != self.script:
                tag = "[%s]" % self.script.lower()
                if tag not in entry.line.lower():
                    return False
        if self.chip:
            kw = CHIP_FILTERS[self.chip]
            terms = [t.strip().lower() for t in kw.split("|") if t.strip()]
            if not line_matches_filter(entry.line, kw, terms):
                return False
        if self.compact and not is_compact_entry(entry):
            return False
        terms = parse_search_terms(self.search)
        if terms:
            low = entry.line.lower()
            if not any(term in low for term in terms):
                return False
        return True

    def filtered(self) -> list[LogEntry]:
        return [entry for entry in self._records if self.matches(entry)]


def entry_from_line(line: str) -> LogEntry | None:
    """把历史日志文件里的一行还原成 LogEntry（保留着色分类）。"""
    raw = line.rstrip("\r\n")
    if not raw.strip():
        return None
    m = _STAMP_RE.match(raw)
    if m:
        stamp, text = m.group(2), m.group(3)
    else:
        stamp, text = "", raw
    category, tag = classify_entry(text)
    return LogEntry(stamp=stamp, text=text, item=item_from_text(text), tag=tag,
                    category=category, line=raw)


class HistoryLog:
    """历史日志增量读取：每个文件记字节偏移，只读新增行；首次从末尾 HISTORY_TAIL_BYTES 开始。"""

    def __init__(self, log_dir: str):
        self.log_dir = log_dir
        self._offsets: dict[str, int] = {}

    def list_files(self) -> list[str]:
        """logs 目录下 run-YYYYMMDD.log，最新日期在前。"""
        try:
            names = [n for n in os.listdir(self.log_dir) if _LOG_NAME_RE.fullmatch(n)]
        except OSError:
            return []
        names.sort(reverse=True)
        return [os.path.join(self.log_dir, name) for name in names]

    def reset(self):
        self._offsets.clear()

    def refresh(self, path: str) -> list[LogEntry]:
        """读出自上次以来新增的完整行（末尾未写完的行留待下次）。"""
        try:
            size = os.path.getsize(path)
        except OSError:
            return []
        offset = self._offsets.get(path)
        if offset is None or size < offset:
            offset = max(0, size - HISTORY_TAIL_BYTES) if offset is None else 0
        try:
            with open(path, "rb") as fp:
                if offset > 0:
                    fp.seek(offset - 1)
                    fp.readline()   # 丢掉从半行开始的部分
                data = fp.read()
                pos = fp.tell()
        except OSError:
            return []
        if not data:
            self._offsets[path] = pos
            return []
        parts = data.split(b"\n")
        if parts and parts[-1] != b"":
            incomplete = parts.pop()
            pos -= len(incomplete)
        self._offsets[path] = pos
        entries = []
        for part in parts:
            line = part.decode("utf-8", errors="replace").rstrip("\r")
            entry = entry_from_line(line)
            if entry is not None:
                entries.append(entry)
        return entries