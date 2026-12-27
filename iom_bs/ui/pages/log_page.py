# -*- coding: utf-8 -*-
"""运行日志页：工具行 + 着色日志视图 + 右栏「最新提示框」「日志统计」。

- 工具行：脚本筛选（全部/各脚本）、card/gift/异常三 chip（单选可取消）、
  精简、搜索（不区分大小写，`|` 多词 OR，显示命中行数）、清空（仅当前日志视图）、
  清除（仅历史日志视图，确认弹窗）、自动滚动。
- 历史日志：列出 logs/run-YYYYMMDD.log，可「全部历史（合并）」或单日；每 5 秒增量读取。
- 右栏：最新提示框（只扫 Card 提示框截图，228×86 等比，5 秒轮询签名不变不解码）与
  15 分钟日志统计（暂停/清空视图不清统计，按墙钟过期）。
"""

from __future__ import annotations

import os
import re
import time

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontMetricsF, QImage, QPainter, QPixmap,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextOption)
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTextEdit,
    QVBoxLayout, QWidget,
)

from ...config import CARD_SHOT_DIR, ITEM_NAMES, LOGS_DIR
from ...contracts import LogEntry
from ..log_model import MAX_LOG_LINES, HistoryLog, LogModel
from ..theme import TAG_COLORS, THEME
from ..widgets import Card, Chip

HISTORY_MAX_LINES = 3000
ALL_HISTORY_LABEL = "全部历史（合并）"

# 最新提示框（与 v1 main.py 同口径）
SHOT_DAY_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHOT_STAMP_PREFIX_RE = re.compile(r"^\d{6}_\d{3}_")
PROMPT_SHOT_CROP = (0, 910, 480, 1090)      # 基准 1080×1920 的裁剪框
PROMPT_SHOT_SIZE = (228, 86)
SHOT_POLL_MS = 5000
HISTORY_POLL_MS = 5000
_LINE_RE = re.compile(r"^(\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\])\s?(.*)$")
_PREFIX_RE = re.compile(r"^(\[[^\]]{1,16}\]|[^\s：:]{1,18}[：:])")
_SIDE_MIN_W = 900


def is_prompt_shot_name(filename: str) -> bool:
    """只把 Card 提示框截图算作右栏候选；按业务前缀排除共用目录里的其他截图。"""
    rest = SHOT_STAMP_PREFIX_RE.sub("", os.path.basename(filename or ""), count=1)
    low = rest.lower()
    return not low.startswith(("drone_", "drone ", "eventgift", "lootbug",
                               "arcanist", "codes", "autofarm", "gamejson",
                               "construct", "stargazing"))


def scan_latest_shot(root: str):
    """扫描卡牌截图目录（根目录或 YYYY-MM-DD 子目录），返回最新提示框截图信息。"""
    if not root or not os.path.isdir(root):
        return None
    best = None
    best_key = None
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath == root:
            dirnames[:] = [name for name in dirnames if SHOT_DAY_DIR_RE.fullmatch(name)]
        else:
            dirnames[:] = []
        for fn in filenames:
            if not fn.lower().endswith(".jpg") or not is_prompt_shot_name(fn):
                continue
            path = os.path.join(dirpath, fn)
            try:
                st = os.stat(path)
            except OSError:
                continue
            key = (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), path)
            if best_key is None or key > best_key:
                best_key = key
                best = (path, key[0], st.st_mtime, st.st_size, dirpath)
    return best


class _RatioBar(QWidget):
    """统计占比条：灰色底 + 彩色占比。"""

    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._ratio = 0.0
        self.setFixedHeight(6)
        self.setMinimumWidth(60)

    def set_counts(self, count: int, total: int):
        ratio = (count / total) if total > 0 else 0.0
        if abs(ratio - self._ratio) > 1e-6:
            self._ratio = ratio
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(0, 0, self.width(), self.height())
        painter.setBrush(QColor(THEME.grey))
        painter.drawRoundedRect(rect, 3, 3)
        if self._ratio > 0:
            painter.setBrush(self._color)
            painter.drawRoundedRect(QRectF(0, 0, max(3.0, self.width() * self._ratio),
                                           self.height()), 3, 3)


class LogPage(QWidget):
    """运行日志页。"""

    jump_requested = Signal()   # 预留：脚本页「查看运行日志」跳转

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.model = LogModel()
        self._mode = "current"           # current / history
        self._history = HistoryLog(LOGS_DIR)
        self._history_entries: list[LogEntry] = []
        self._history_value = "__all__"  # 当前选择：__all__ 或文件全路径
        self._history_cleared = False
        self._history_files_sig: tuple = ()
        # 最新提示框状态
        self._shot_sig = None
        self._shot_path = None
        self._shot_dir_open = None
        self._shot_root = CARD_SHOT_DIR
        self._line_no = 1
        self._build_ui()
        self._script_combo.setCurrentIndex(0)
        self._on_script_changed(0)
        self.set_mode("current")

        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(1000)
        self._stats_timer.timeout.connect(self._refresh_stats)
        self._stats_timer.start()

        self._shot_timer = QTimer(self)
        self._shot_timer.setInterval(SHOT_POLL_MS)
        self._shot_timer.timeout.connect(self._shot_poll_tick)
        self._shot_timer.start()

        self._history_timer = QTimer(self)
        self._history_timer.setInterval(HISTORY_POLL_MS)
        self._history_timer.timeout.connect(self._history_poll_tick)
        self._history_timer.start()

    # ------------------------------------------------------------ 构建

    def _build_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(22, 16, 18, 8)
        outer.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(10)
        head = QVBoxLayout()
        head.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title = QLabel("运行日志", self)
        title.setObjectName("PageTitle")
        title_row.addWidget(title)
        self._mode_hint = QLabel("当前日志 · 实时刷新", self)
        self._mode_hint.setObjectName("Faint")
        title_row.addWidget(self._mode_hint, 0, Qt.AlignmentFlag.AlignBottom)
        title_row.addStretch(1)
        head.addLayout(title_row)
        subtitle = QLabel("实时查看识别、执行与恢复记录，支持按关键词筛选", self)
        subtitle.setObjectName("PageSub")
        head.addWidget(subtitle)
        left.addLayout(head)

        # ---- 工具行（两行，白卡容器）
        tool_card = QWidget(self)
        tool_card.setObjectName("ToolCard")
        tool_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        toolbar = QVBoxLayout(tool_card)
        toolbar.setContentsMargins(12, 8, 12, 8)
        toolbar.setSpacing(6)
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self._script_combo = QComboBox(self)
        self._script_combo.addItem("全部脚本", None)
        for name in ITEM_NAMES:
            self._script_combo.addItem(name, name)
        self._script_combo.setFixedWidth(150)
        self._script_combo.currentIndexChanged.connect(self._on_script_changed)
        row1.addWidget(self._script_combo)

        self._chips = {}
        for key, text in (("card", "card"), ("gift", "gift"), ("warn", "异常")):
            chip = Chip(text, self)
            chip.setProperty("kind", key)
            chip.clicked.connect(lambda _c=False, k=key: self._on_chip(k))
            self._chips[key] = chip
            row1.addWidget(chip)

        self._compact_btn = QPushButton("精简", self)
        self._compact_btn.setObjectName("ToolBtn")
        self._compact_btn.setCheckable(True)
        self._compact_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._compact_btn.setToolTip("只看结果行、轮次小结、开始/暂停/停止与异常")
        self._compact_btn.toggled.connect(self._on_compact_toggled)
        row1.addWidget(self._compact_btn)

        self._auto_btn = QPushButton("自动滚动", self)
        self._auto_btn.setObjectName("ToolBtn")
        self._auto_btn.setCheckable(True)
        self._auto_btn.setChecked(True)
        self._auto_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        row1.addWidget(self._auto_btn)
        row1.addStretch(1)
        toolbar.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self._search = QLineEdit(self)
        self._search.setPlaceholderText("搜索日志（不区分大小写，多词用 | 分隔）")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._on_search_changed)
        row2.addWidget(self._search, 1)

        self._clear_btn = QPushButton("清空", self)
        self._clear_btn.setObjectName("ToolBtn")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setToolTip("清空当前日志视图（不删日志文件，不清统计与最近识别）")
        self._clear_btn.clicked.connect(self._on_clear_current)
        row2.addWidget(self._clear_btn)

        self._clear_history_btn = QPushButton("清除历史视图", self)
        self._clear_history_btn.setObjectName("ToolBtn")
        self._clear_history_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_history_btn.clicked.connect(self._on_clear_history)
        row2.addWidget(self._clear_history_btn)

        self._history_combo = QComboBox(self)
        self._history_combo.setFixedWidth(170)
        self._history_combo.currentIndexChanged.connect(self._on_history_combo_changed)
        row2.addWidget(self._history_combo)
        toolbar.addLayout(row2)
        left.addWidget(tool_card)

        log_card = Card("运行日志", self, icon="\uE8A5")
        self._match_label = QLabel("共 0 行", self)
        self._match_label.setObjectName("Faint")
        log_card.add_title_widget(self._match_label)
        self._view = QTextEdit(self)
        self._view.setObjectName("LogView")
        self._view.setReadOnly(True)
        self._view.setUndoRedoEnabled(False)
        self._view.setAcceptRichText(False)
        self._view.document().setMaximumBlockCount(MAX_LOG_LINES + 50)
        self._view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self._view.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self._view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._view.setFont(QFont(THEME.mono_family, 10))
        log_card.add(self._view, 1)
        left.addWidget(log_card, 1)
        outer.addLayout(left, 1)

        # ---- 右栏
        self._side = QWidget(self)
        self._side.setFixedWidth(276)
        side_lay = QVBoxLayout(self._side)
        side_lay.setContentsMargins(0, 54, 0, 0)
        side_lay.setSpacing(12)
        side_lay.addWidget(self._build_shot_card())
        side_lay.addWidget(self._build_stats_card())
        side_lay.addStretch(1)
        outer.addWidget(self._side)

    def _build_shot_card(self) -> Card:
        card = Card("最新提示框", self, icon="\uE91B", shadow=True)
        self._shot_kind = QLabel("暂无", self)
        self._shot_kind.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._style_kind("暂无")
        card.add_title_widget(self._shot_kind)
        self._shot_label = QLabel("暂无提示框截图", self)
        self._shot_label.setFixedSize(244, 100)
        self._shot_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._shot_label.setStyleSheet(
            "QLabel { background:%s; color:%s; border:1px solid %s; border-radius:10px; font-size:12px; }"
            % (THEME.bg_soft, THEME.text_faint, THEME.card_border))
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        wrap.addWidget(self._shot_label)
        wrap.addStretch(1)
        card.add_layout(wrap)

        self._shot_info = QLabel("还没有保存的提示框截图", self)
        self._shot_info.setObjectName("Faint")
        self._shot_info.setWordWrap(True)
        card.add(self._shot_info)

        self._shot_btn = QPushButton("打开截图文件夹", self)
        self._shot_btn.setObjectName("SoftBtn")
        self._shot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._shot_btn.setEnabled(False)
        self._shot_btn.clicked.connect(self._open_shot_dir)
        card.add(self._shot_btn)
        return card

    def _build_stats_card(self) -> Card:
        card = Card("日志统计", self, icon="\uE9D9", shadow=True)
        self._stat_status = QLabel("暂无数据", self)
        self._stat_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.add_title_widget(self._stat_status)
        self._stat_rows = {}
        for key, text, color, soft in (
                ("warn", "异常", THEME.error, THEME.error_soft),
                ("ok", "成功", THEME.ok, THEME.ok_soft),
                ("normal", "普通", THEME.primary, THEME.primary_soft)):
            row = QHBoxLayout()
            row.setSpacing(8)
            badge = QLabel(text, self)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFixedWidth(44)
            badge.setStyleSheet(
                "QLabel { background:%s; color:%s; border-radius:9px; padding:2px 0px;"
                " font-size:11px; font-weight:600; }" % (soft, color))
            row.addWidget(badge)
            bar = _RatioBar(color, self)
            row.addWidget(bar, 1)
            count = QLabel("0", self)
            count.setFixedWidth(68)
            count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            count.setStyleSheet("font-weight:700; font-size:13px; color:%s;" % THEME.text)
            row.addWidget(count)
            card.add_layout(row)
            self._stat_rows[key] = (bar, count)
        self._stat_total = QLabel("最近 15 分钟 · 共 0 条", self)
        self._stat_total.setObjectName("Faint")
        card.add(self._stat_total)
        return card

    # ------------------------------------------------------------ 过滤/工具行

    def _on_script_changed(self, _index: int):
        self.model.set_script(self._script_combo.currentData())
        self._rebuild_view()

    def _on_chip(self, key: str):
        chip = self._chips[key]
        if chip.isChecked():
            for k, other in self._chips.items():
                other.setChecked(k == key)
            self.model.set_chip(key)
        else:
            self.model.set_chip(None)
        self._rebuild_view()

    def _on_compact_toggled(self, checked: bool):
        self.model.set_compact(checked)
        self._rebuild_view()

    def _on_search_changed(self, text: str):
        self.model.set_search(text)
        self._rebuild_view()

    def _on_clear_current(self):
        self.model.clear_view()
        self._rebuild_view()

    def _on_clear_history(self):
        answer = QMessageBox.question(
            self, "清除历史视图",
            "确认清空当前显示的历史日志视图？\n只清空界面显示，不会删除磁盘上的日志文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._history_cleared = True
        self._history_entries = []
        self._rebuild_view()

    # ------------------------------------------------------------ 着色渲染

    def _format_for(self, entry: LogEntry) -> QTextCharFormat:
        fmt = QTextCharFormat()
        color = TAG_COLORS.get(entry.tag, THEME.log_normal)
        if entry.tag == "warn":
            color = THEME.log_warn
        fmt.setForeground(QColor(color))
        if entry.tag in ("hot", "gift", "warn", "unread"):
            fmt.setFontWeight(QFont.Weight.Bold)
        return fmt

    def _insert_entry(self, entry: LogEntry, cursor: QTextCursor | None = None):
        if cursor is None:
            cursor = self._view.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
        line = entry.line
        m = _LINE_RE.match(line)
        if m is not None:
            stamp, text = m.group(1), m.group(2)
        else:
            stamp, text = "", line
        head = "%4d  " % self._line_no + (stamp + "  " if stamp else "")
        indent = QFontMetricsF(self._view.font()).horizontalAdvance(head)
        block_fmt = QTextBlockFormat()
        block_fmt.setLeftMargin(indent)
        block_fmt.setTextIndent(-indent)
        cursor.setBlockFormat(block_fmt)
        faint = QTextCharFormat()
        faint.setForeground(QColor(THEME.text_faint))
        cursor.insertText("%4d  " % self._line_no, faint)
        self._line_no += 1
        if not stamp:
            cursor.insertText(line + "\n", self._format_for(entry))
            return
        cursor.insertText(stamp, faint)
        cursor.insertText("  ", faint)
        fmt = self._format_for(entry)
        pm = _PREFIX_RE.match(text) if entry.item else None
        if pm is None:
            cursor.insertText(text + "\n", fmt)
            return
        head_fmt = QTextCharFormat(fmt)
        head_fmt.setFontWeight(QFont.Weight.Bold)
        cursor.insertText(pm.group(1), head_fmt)
        rest_fmt = QTextCharFormat(fmt)
        if entry.tag not in ("hot", "gift", "warn", "unread"):
            rest_fmt.setForeground(QColor(THEME.log_normal))
            rest_fmt.setFontWeight(QFont.Weight.Normal)
        cursor.insertText(text[len(pm.group(1)):] + "\n", rest_fmt)

    def _scroll_to_bottom(self):
        if self._auto_btn.isChecked():
            bar = self._view.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _rebuild_view(self):
        self._view.setUpdatesEnabled(False)
        try:
            self._view.clear()
            self._line_no = 1
            cursor = self._view.textCursor()
            cursor.beginEditBlock()
            if self._mode == "current":
                shown = self.model.filtered()
                total = len(self.model._records)
                for entry in shown:
                    self._insert_entry(entry, cursor)
                self._set_count(len(shown), total, history=False)
            else:
                shown = [e for e in self._history_entries if self.model.matches(e)]
                for entry in shown:
                    self._insert_entry(entry, cursor)
                self._set_count(len(shown), len(self._history_entries), history=True)
            cursor.endEditBlock()
        finally:
            self._view.setUpdatesEnabled(True)
        self._scroll_to_bottom()

    def _set_count(self, shown: int, total: int, history: bool):
        if shown == total:
            text = "共 %d 行" % total
        else:
            text = "命中 %d 行 / 共 %d 行" % (shown, total)
        if history:
            text = "历史 · " + text
        self._match_label.setText(text)

    # ------------------------------------------------------------ 实时日志入口

    def add_entries(self, entries: list[LogEntry]):
        """界面线程调用：引擎日志经 LogBus 合批后送入。"""
        if not entries:
            return
        self.model.append(entries)
        if self._mode == "current":
            for entry in entries:
                if self.model.matches(entry):
                    self._insert_entry(entry)
            self._set_count(len(self.model.filtered()), len(self.model._records),
                            history=False)
            self._scroll_to_bottom()
        self._refresh_stats()

    # ------------------------------------------------------------ 当前/历史切换

    def set_mode(self, key: str):
        key = key if key in ("current", "history") else "current"
        self._mode = key
        current = key == "current"
        self._mode_hint.setText("当前日志 · 实时刷新" if current else "历史日志 · 每 5 秒增量刷新")
        self._clear_btn.setVisible(current)
        self._clear_history_btn.setVisible(not current)
        self._history_combo.setVisible(not current)
        if current:
            self._rebuild_view()
        else:
            self._reload_history_files(force=True)

    # ------------------------------------------------------------ 历史日志

    def _reload_history_files(self, force: bool = False):
        files = self._history.list_files()
        sig = tuple(files)
        if force or sig != self._history_files_sig:
            self._history_files_sig = sig
            self._history_combo.blockSignals(True)
            self._history_combo.clear()
            self._history_combo.addItem(ALL_HISTORY_LABEL, "__all__")
            for path in files:
                name = os.path.basename(path)
                m = re.match(r"run-(\d{4})(\d{2})(\d{2})\.log$", name)
                label = "%s-%s-%s" % m.groups() if m else name
                self._history_combo.addItem(label, path)
            idx = self._history_combo.findData(self._history_value)
            if idx < 0:
                idx = 0
                self._history_value = "__all__"
            self._history_combo.setCurrentIndex(idx)
            self._history_combo.blockSignals(False)
        self._load_history()

    def _on_history_combo_changed(self, _index: int):
        value = self._history_combo.currentData()
        if value == self._history_value and not self._history_cleared:
            return
        self._history_value = value
        self._history_cleared = False
        self._load_history()

    def _history_sources(self) -> list[str]:
        files = self._history.list_files()
        if self._history_value == "__all__":
            return list(reversed(files))      # 旧 → 新，合并后时间顺序自然
        return [p for p in files if p == self._history_value]

    def _load_history(self):
        self._history.reset()
        entries: list[LogEntry] = []
        for path in self._history_sources():
            for raw in self._history_tail_entries(path):
                entries.append(raw)
        self._history_entries = entries[-HISTORY_MAX_LINES:]
        self._rebuild_view()

    def _history_tail_entries(self, path: str) -> list[LogEntry]:
        """首次读取走 HistoryLog.refresh（只读尾部 HISTORY_TAIL_BYTES 内的完整行）。"""
        out: list[LogEntry] = []
        if len(self._history_sources()) > 1:
            out.append(LogEntry(stamp="", text="", item="", tag="back", category="normal",
                                line="──── %s ────" % os.path.basename(path)))
        out.extend(self._history.refresh(path))
        return out

    def _history_poll_tick(self):
        if self._mode != "history" or not self.isVisible() or self._history_cleared:
            return
        files = self._history.list_files()
        if tuple(files) != self._history_files_sig:
            self._reload_history_files(force=True)
            return
        new_entries: list[LogEntry] = []
        for path in self._history_sources():
            new_entries.extend(self._history.refresh(path))
        if not new_entries:
            return
        self._history_entries.extend(new_entries)
        overflow = len(self._history_entries) - HISTORY_MAX_LINES
        if overflow > 0:
            del self._history_entries[:overflow]
            self._rebuild_view()
            return
        for entry in new_entries:
            if self.model.matches(entry):
                self._insert_entry(entry)
        self._set_count(sum(1 for e in self._history_entries if self.model.matches(e)),
                        len(self._history_entries), history=True)
        self._scroll_to_bottom()

    # ------------------------------------------------------------ 日志统计

    def _refresh_stats(self):
        counts = self.model.stats.counts()
        total = counts["total"]
        for key, (bar, label) in self._stat_rows.items():
            bar.set_counts(counts[key], total)
            pct = int(round(counts[key] * 100 / total)) if total else 0
            label.setText("%d  %d%%" % (counts[key], pct))
        self._stat_total.setText("最近 15 分钟 · 共 %d 条" % total)
        status = self.model.stats.status()
        if status == "有异常":
            bg, fg = THEME.error_soft, THEME.error
        elif status == "状态良好":
            bg, fg = THEME.ok_soft, THEME.ok
        else:
            bg, fg = THEME.idle_soft, THEME.idle
        self._stat_status.setText(status)
        self._stat_status.setStyleSheet(
            "QLabel { background:%s; color:%s; border-radius:9px; padding:3px 11px;"
            " font-size:11px; font-weight:600; }" % (bg, fg))

    # ------------------------------------------------------------ 最新提示框

    def _style_kind(self, text: str):
        if text == "未识别":
            bg, fg = "#EFE5FA", "#7B5CC4"
        elif text == "框已消失":
            bg, fg = THEME.warn_soft, THEME.warn
        elif text == "提示框截图":
            bg, fg = THEME.primary_soft, THEME.primary_pressed
        elif text == "读取失败":
            bg, fg = THEME.warn_soft, THEME.warn
        else:
            bg, fg = THEME.grey, THEME.text_dim
        self._shot_kind.setText(text)
        self._shot_kind.setStyleSheet(
            "QLabel { background:%s; color:%s; border-radius:9px; padding:3px 11px;"
            " font-size:11px; font-weight:600; }" % (bg, fg))

    def _update_shot_button(self):
        ok = bool(self._shot_dir_open and os.path.isdir(self._shot_dir_open))
        self._shot_btn.setEnabled(ok)

    def _shot_clear(self, message: str):
        self._shot_sig = None
        self._shot_path = None
        self._shot_label.setPixmap(QPixmap())
        self._shot_label.setText(message)
        self._style_kind("暂无")
        self._shot_info.setText("还没有保存的提示框截图" if message == "暂无提示框截图" else message)
        self._update_shot_button()

    def _shot_show_error(self, path: str, directory: str):
        self._shot_path = path
        self._shot_dir_open = directory if os.path.isdir(directory) else None
        self._shot_label.setPixmap(QPixmap())
        self._shot_label.setText("截图读取失败")
        self._style_kind("读取失败")
        self._shot_info.setText("截图读取失败，等待下一次刷新")
        self._update_shot_button()

    def refresh_shot(self, force: bool = False):
        """扫描并显示最新 Card 提示框截图；签名（路径/修改时间/大小）不变就不解码。"""
        root = self._shot_root or CARD_SHOT_DIR
        info = scan_latest_shot(root)
        if info is None:
            if force or self._shot_sig is not None or self._shot_path is not None:
                self._shot_dir_open = root if os.path.isdir(root) else None
                self._shot_clear("暂无提示框截图")
            return
        path, mtime_ns, mtime, size, directory = info
        sig = (path, mtime_ns, size)
        self._shot_dir_open = directory if os.path.isdir(directory) else None
        if not force and sig == self._shot_sig:
            self._update_shot_button()
            return
        self._shot_sig = sig
        self._shot_path = path
        image = QImage(path)
        if image.isNull():
            self._shot_show_error(path, directory)
            return
        orig_w, orig_h = image.width(), image.height()
        sx, sy = orig_w / 1080.0, orig_h / 1920.0
        x0, y0, x1, y1 = PROMPT_SHOT_CROP
        left = max(0, min(orig_w - 1, int(round(x0 * sx))))
        top = max(0, min(orig_h - 1, int(round(y0 * sy))))
        right = max(1, min(orig_w, int(round(x1 * sx))))
        bottom = max(1, min(orig_h, int(round(y1 * sy))))
        if right <= left or bottom <= top:
            rect = QRect(0, 0, orig_w, orig_h)
        else:
            rect = QRect(left, top, right - left, bottom - top)
        crop = image.copy(rect)
        pix = QPixmap.fromImage(crop).scaled(
            PROMPT_SHOT_SIZE[0], PROMPT_SHOT_SIZE[1],
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self._shot_label.setPixmap(pix)
        base = os.path.basename(path)
        tail = SHOT_STAMP_PREFIX_RE.sub("", base, count=1).lower()
        if tail.startswith("unread") or "_unread_" in tail:
            self._style_kind("未识别")
        elif tail.startswith("vanished") or "_vanished_" in tail:
            self._style_kind("框已消失")
        else:
            self._style_kind("提示框截图")
        self._shot_info.setText(time.strftime("%m-%d %H:%M:%S", time.localtime(mtime)))
        self._update_shot_button()

    def _shot_poll_tick(self):
        if not self.isVisible():
            return
        try:
            self.refresh_shot(force=False)
        except Exception:
            pass

    def _open_shot_dir(self):
        if self._shot_dir_open and os.path.isdir(self._shot_dir_open):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._shot_dir_open))

    # ------------------------------------------------------------ 生命周期/快照

    def on_shown(self):
        if self._mode == "current":
            self._refresh_stats()
            self.refresh_shot(force=False)
        else:
            self._history_poll_tick()
            self._scroll_to_bottom()

    def update_snapshot(self, snap):
        shot_dir = getattr(snap, "shot_dir", "") or ""
        if shot_dir and shot_dir != self._shot_root:
            self._shot_root = shot_dir
            self.refresh_shot(force=True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._side.setVisible(self.width() >= _SIDE_MIN_W)

    def shutdown(self):
        for timer in (self._stats_timer, self._shot_timer, self._history_timer):
            timer.stop()