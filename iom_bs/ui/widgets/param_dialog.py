# -*- coding: utf-8 -*-
"""参数窗：执行间隔、Bomb 队列编辑、Drone/Lootbug/Bomb/Obelisk/Event/Codes 参数设置。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFrame, QHBoxLayout,
    QLabel, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ...config import BOMB_NAMES, EVENT_MODE_LABELS, EVENT_MODES
from ..theme import THEME
from .autofarm_dialog import AutoFarmParamWidget
from .construct_dialog import ConstructParamWidget
from .stargazing_dialog import StargazingParamWidget

# 带 ⚙ 参数窗的脚本（Store 的 min_fill 仅在 config.json 里改）
PARAM_SCRIPTS = ("Construct", "Stargazing", "AutoFarm", "Bomb", "Drone", "Obelisk", "Lootbug", "Event", "Codes")
BOMB_QUEUE_MAX = 30
INTERVAL_MIN_SECONDS = 5


def _dialog_qss() -> str:
    t = THEME
    return f"""
    QDialog {{ background: {t.bg}; }}
    QLabel {{ color: {t.text}; }}
    QLabel#DialogTitle {{ font-size: 15px; font-weight: 700; color: {t.text}; }}
    QLabel#Faint {{ color: {t.text_faint}; font-size: 11px; }}
    QCheckBox {{ color: {t.text}; spacing: 8px; font-size: 13px; }}
    QListWidget {{ background: {t.card}; border: 1px solid {t.card_border};
                  border-radius: 8px; padding: 4px; color: {t.text}; }}
    QPushButton#GhostBtn {{ padding: 7px 16px; }}
    QPushButton#PrimaryBtn {{ padding: 7px 18px; }}
    QLabel#ColumnTitle {{ font-size: 13px; font-weight: 700; color: {t.text}; }}
    QLabel#CountLabel {{ color: {t.text_dim}; font-size: 12px; }}
    QFrame#BombRow {{ background: {t.input_bg}; border: 1px solid {t.input_border}; border-radius: 8px; }}
    QFrame#BombRow:hover {{ background: {t.primary_soft}; border-color: #F5C7D6; }}
    QLabel#BombPlus {{ color: {t.primary}; font-size: 18px; font-weight: 700; }}
    QLabel#BombHandle {{ color: {t.text_dim}; font-size: 16px; background: transparent; }}
    QPushButton#BombMinusBtn {{ border: none; background: transparent; color: {t.error};
                              font-size: 20px; font-weight: 700; padding: 0px; font-family: "Segoe UI Symbol", "Microsoft YaHei UI"; }}
    QPushButton#BombMinusBtn:hover {{ background: {t.error_soft}; border-radius: 6px; }}
    QScrollArea#BombScroll {{ background: transparent; border: 1px solid {t.card_border}; border-radius: 10px; }}
    QScrollArea#BombScroll > QWidget > QWidget {{ background: transparent; }}
    """


class _BaseDialog(QDialog):
    def __init__(self, parent, title: str):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setStyleSheet(_dialog_qss())
        self.setMinimumWidth(380)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 16)
        self._root.setSpacing(10)
        head = QLabel(title, self)
        head.setObjectName("DialogTitle")
        self._root.addWidget(head)

    def _add_buttons(self):
        if getattr(self, "_custom_buttons", False):
            return
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("取消", self)
        cancel.setObjectName("GhostBtn")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        ok = QPushButton("确定", self)
        ok.setObjectName("PrimaryBtn")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        self._root.addLayout(row)


class IntervalDialog(_BaseDialog):
    """执行间隔：分钟 + 秒（至少 5 秒）。"""

    def __init__(self, parent, minutes: int, seconds: int):
        super().__init__(parent, "执行间隔")
        hint = QLabel("一轮挂机脚本跑完后等待这段时间再进入下一轮；间隔脚本就在这段时间里调度。",
                      self)
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        self._root.addWidget(hint)
        row = QHBoxLayout()
        self._min = QSpinBox(self)
        self._min.setRange(0, 720)
        self._min.setSuffix(" 分")
        self._min.setValue(int(minutes))
        self._sec = QSpinBox(self)
        self._sec.setRange(0, 59)
        self._sec.setSuffix(" 秒")
        self._sec.setValue(int(seconds))
        row.addWidget(self._min)
        row.addWidget(self._sec)
        row.addStretch(1)
        self._root.addLayout(row)
        self._warn = QLabel("", self)
        self._warn.setStyleSheet("color:%s;" % THEME.error)
        self._root.addWidget(self._warn)
        self._add_buttons()

    def value(self) -> tuple[int, int]:
        return int(self._min.value()), int(self._sec.value())

    def accept(self):
        minutes, seconds = self.value()
        if minutes * 60 + seconds < INTERVAL_MIN_SECONDS:
            self._warn.setText("执行间隔至少 %d 秒" % INTERVAL_MIN_SECONDS)
            return
        super().accept()


class _ClickableRow(QFrame):
    """整行可点击的炸弹行（左栏）。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("BombRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _ScrollColumn(QScrollArea):
    """圆角滚动列：内部容器 + 纵向布局。"""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.setObjectName("BombScroll")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(300)
        body = QWidget(self)
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(6, 6, 6, 6)
        self.body_layout.setSpacing(spacing)
        self.setWidget(body)


class BombQueueEditor(QWidget):
    """Bomb 投放队列：左栏点一下加入，右栏按住 ⠿ 拖动排序、− 逐行删除。"""

    changed = Signal()
    ROW_STEP = 44

    def __init__(self, queue, parent=None):
        super().__init__(parent)
        self._queue = list(queue or [])
        self._rows = []
        self._drag_idx = None
        self._drag_y = 0.0
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        hint = QLabel("左栏点一下加到右栏，右栏按住 ⠿ 拖动排序；保存后按这个顺序逐个发射。", self)
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        cols = QHBoxLayout()
        cols.setSpacing(12)
        left_box = QVBoxLayout()
        left_box.setSpacing(6)
        left_title = QLabel("可选炸弹（点一下就加到右边）", self)
        left_title.setObjectName("ColumnTitle")
        left_box.addWidget(left_title)
        left_scroll = _ScrollColumn(self)
        for name in BOMB_NAMES:
            row = _ClickableRow(left_scroll.widget())
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 0, 10, 0)
            rl.setSpacing(4)
            lbl = QLabel(name, row)
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            rl.addWidget(lbl)
            rl.addStretch(1)
            plus = QLabel("＋", row)
            plus.setObjectName("BombPlus")
            plus.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            rl.addWidget(plus)
            row.clicked.connect(lambda n=name: self._add(n))
            left_scroll.body_layout.addWidget(row)
        left_scroll.body_layout.addStretch(1)
        left_box.addWidget(left_scroll, 1)
        cols.addLayout(left_box, 1)

        right_box = QVBoxLayout()
        right_box.setSpacing(6)
        right_title = QLabel("发射顺序（按住 ⠿ 拖动排序，− 删除）", self)
        right_title.setObjectName("ColumnTitle")
        right_box.addWidget(right_title)
        self._right = _ScrollColumn(self)
        self._rows_lay = self._right.body_layout
        self._empty = QLabel("队列为空（保存后不会发射炸弹）", self._right.widget())
        self._empty.setObjectName("Faint")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._rows_lay.addWidget(self._empty)
        self._rows_lay.addStretch(1)
        right_box.addWidget(self._right, 1)
        cols.addLayout(right_box, 1)
        root.addLayout(cols, 1)

        for name in self._queue:
            self._append_row(name)
        self._relayout()

    def _make_row(self, name):
        row = QFrame(self._right.widget())
        row.setObjectName("BombRow")
        row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row.setFixedHeight(38)
        rl = QHBoxLayout(row)
        rl.setContentsMargins(8, 0, 8, 0)
        rl.setSpacing(4)
        handle = QLabel("⠿", row)
        handle.setObjectName("BombHandle")
        handle.setFixedWidth(20)
        handle.setCursor(Qt.CursorShape.SizeVerCursor)
        handle.installEventFilter(self)
        rl.addWidget(handle)
        lbl = QLabel(name, row)
        rl.addWidget(lbl)
        rl.addStretch(1)
        minus = QPushButton("−", row)
        minus.setObjectName("BombMinusBtn")
        minus.setFixedSize(26, 26)
        minus.setCursor(Qt.CursorShape.PointingHandCursor)
        rl.addWidget(minus)
        row._handle = handle
        row._label = lbl
        row._name = name
        minus.clicked.connect(lambda _c=False, w=row: self._remove_row(w))
        return row

    def _append_row(self, name):
        row = self._make_row(name)
        self._rows.append(row)
        self._rows_lay.insertWidget(len(self._rows) - 1, row)

    def _relayout(self):
        for i, row in enumerate(self._rows):
            self._rows_lay.insertWidget(i, row)
            row._label.setText("%d. %s" % (i + 1, row._name))
        self._refresh()

    def _refresh(self):
        self._empty.setVisible(not self._rows)
        self.changed.emit()

    def _add(self, name):
        if len(self._queue) >= BOMB_QUEUE_MAX:
            return
        self._queue.append(name)
        self._append_row(name)
        self._relayout()

    def _remove_row(self, row):
        if row not in self._rows:
            return
        idx = self._rows.index(row)
        self._rows.pop(idx)
        self._queue.pop(idx)
        self._rows_lay.removeWidget(row)
        row.deleteLater()
        self._relayout()

    def clear(self):
        for row in self._rows:
            self._rows_lay.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        self._queue.clear()
        self._relayout()

    def eventFilter(self, obj, event):
        et = event.type()
        if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            for i, row in enumerate(self._rows):
                if row._handle is obj:
                    self._drag_idx = i
                    self._drag_y = event.globalPosition().y()
                    return True
        elif et == QEvent.Type.MouseMove and self._drag_idx is not None:
            gy = event.globalPosition().y()
            steps = int((gy - self._drag_y) // self.ROW_STEP)
            if steps:
                new = max(0, min(len(self._queue) - 1, self._drag_idx + steps))
                if new != self._drag_idx:
                    self._queue.insert(new, self._queue.pop(self._drag_idx))
                    self._rows.insert(new, self._rows.pop(self._drag_idx))
                    self._drag_idx = new
                    self._relayout()
                self._drag_y = gy
            return True
        elif et == QEvent.Type.MouseButtonRelease:
            self._drag_idx = None
            return False
        return super().eventFilter(obj, event)

    def queue(self) -> list[str]:
        return list(self._queue)


class ScriptParamDialog(_BaseDialog):
    """脚本参数窗：直接读 cfg.scripts.items[name] 填表，点确定后由 apply() 写回。"""

    def __init__(self, parent, name: str, item_cfg: dict):
        super().__init__(parent, "%s · 参数设置" % name)
        self.name = name
        self._item = item_cfg
        self._fields: dict[str, QWidget] = {}
        builder = getattr(self, "_build_%s" % name.lower(), None)
        if builder is not None:
            builder()
        self._add_buttons()

    # ---- 小工具

    def _add_check(self, key: str, text: str) -> QCheckBox:
        box = QCheckBox(text, self)
        box.setChecked(bool(self._item.get(key, False)))
        self._root.addWidget(box)
        self._fields[key] = box
        return box

    def _add_spin(self, key: str, label: str, lo: int, hi: int,
                  suffix: str = "", step: int = 1) -> QSpinBox:
        row = QHBoxLayout()
        row.addWidget(QLabel(label, self))
        row.addStretch(1)
        spin = QSpinBox(self)
        spin.setRange(lo, hi)
        spin.setSingleStep(step)
        spin.setSuffix(suffix)
        try:
            value = int(self._item.get(key, lo))
        except (TypeError, ValueError):
            value = lo
        spin.setValue(max(lo, min(hi, value)))
        row.addWidget(spin)
        self._root.addLayout(row)
        self._fields[key] = spin
        return spin

    # ---- 各脚本表单

    def _build_drone(self):
        self._add_check("upgrade", "自动升级（Drone）")
        self._add_check("buy_oil", "自动买油")
        self._add_check("refuel", "自动加燃料")

    def _build_lootbug(self):
        self._add_spin("drift_threshold", "漂移阈值（计数）", 20, 600, "", 5)

    def _build_bomb(self):
        self.setMinimumWidth(660)
        self.resize(700, 540)
        self._bomb_editor = BombQueueEditor(list(self._item.get("queue") or []), self)
        self._root.addWidget(self._bomb_editor, 1)
        self._custom_buttons = True
        foot = QHBoxLayout()
        foot.setSpacing(8)
        cb = QCheckBox("发完关闭面板", self)
        cb.setChecked(bool(self._item.get("close_panel", False)))
        self._fields["close_panel"] = cb
        foot.addWidget(cb)
        self._bomb_count = QLabel("", self)
        self._bomb_count.setObjectName("CountLabel")
        foot.addWidget(self._bomb_count)
        foot.addStretch(1)
        clear_btn = QPushButton("清空列表", self)
        clear_btn.setObjectName("ToolBtn")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self._bomb_editor.clear)
        foot.addWidget(clear_btn)
        cancel = QPushButton("取消", self)
        cancel.setObjectName("GhostBtn")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        ok = QPushButton("保存", self)
        ok.setObjectName("PrimaryBtn")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.clicked.connect(self.accept)
        foot.addWidget(ok)
        self._root.addLayout(foot)
        self._bomb_editor.changed.connect(self._update_bomb_count)
        self._update_bomb_count()

    def _update_bomb_count(self):
        self._bomb_count.setText("共 %d 发" % len(self._bomb_editor.queue()))

    def _build_obelisk(self):
        self._add_spin("hold_seconds", "长按时长（秒）", 5, 180, " 秒")
        self._add_spin("cooldown_seconds", "固定冷却（秒）", 0, 600, " 秒", 5)

    def _build_event(self):
        row = QHBoxLayout()
        row.addWidget(QLabel("拾取模式", self))
        row.addStretch(1)
        combo = QComboBox(self)
        current = self._item.get("pick_mode") or "resource_gift"
        for mode in EVENT_MODES:
            combo.addItem(EVENT_MODE_LABELS.get(mode, mode), mode)
        idx = combo.findData(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        row.addWidget(combo)
        self._root.addLayout(row)
        self._fields["pick_mode"] = combo
        self._add_spin("gift_quiet_minutes", "gift 沉寂时间（分钟）", 1, 1440, " 分", 5)

    def _build_codes(self):
        self._add_spin("interval_hours", "检查间隔（小时）", 1, 24, " 小时")

    def _build_autofarm(self):
        self.setMinimumWidth(840)
        self.resize(880, 640)
        self._autofarm_editor = AutoFarmParamWidget(self._item, self)
        self._root.addWidget(self._autofarm_editor, 1)

    def _build_construct(self):
        self.setMinimumWidth(580)
        self.resize(620, 620)
        self._construct_editor = ConstructParamWidget(self._item, self)
        self._root.addWidget(self._construct_editor, 1)

    def _build_stargazing(self):
        self.setMinimumWidth(900)
        self.resize(960, 680)
        self._stargazing_editor = StargazingParamWidget(self._item, self)
        self._root.addWidget(self._stargazing_editor, 1)

    # ---- 写回

    def apply(self):
        for key, widget in self._fields.items():
            if isinstance(widget, QCheckBox):
                self._item[key] = bool(widget.isChecked())
            elif isinstance(widget, QSpinBox):
                self._item[key] = int(widget.value())
            elif isinstance(widget, QDoubleSpinBox):
                self._item[key] = round(float(widget.value()), 3)
            elif isinstance(widget, QComboBox):
                data = widget.currentData()
                self._item[key] = data if data is not None else widget.currentText()
        if hasattr(self, "_bomb_editor"):
            self._item["queue"] = self._bomb_editor.queue()
        if hasattr(self, "_autofarm_editor"):
            self._item.update(self._autofarm_editor.to_config_updates())
        if hasattr(self, "_construct_editor"):
            self._item.update(self._construct_editor.to_config_updates())
        if hasattr(self, "_stargazing_editor"):
            self._item.update(self._stargazing_editor.to_config_updates())