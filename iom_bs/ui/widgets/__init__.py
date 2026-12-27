# -*- coding: utf-8 -*-
"""通用小控件：卡片 Card、开关 ToggleSwitch、过滤 Chip、导航 NavButton、可拖动脚本行 ScriptRow。"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget,
)

from ..theme import THEME

# 脚本徽标底色 / 字色（首字母方形徽标）
SCRIPT_BADGE_COLORS = {
    "Construct": ("#FBE8DA", "#B85C19"),
    "Stargazing": ("#E8ECFF", "#3B5BDB"),
    "AutoFarm": ("#E3F5E9", "#1E7E4C"),
    "Card": ("#EFE7FB", "#7A52C7"),
    "Store": ("#FFE9D2", "#C77A16"),
    "Lootbug": ("#E3F7EC", "#1F9D63"),
    "Founder&Lootfrog": ("#E1EEFF", "#2F6FDB"),
    "Bomb": ("#FFE3E9", "#D6336C"),
    "Drone": ("#E0F4F7", "#1A8FA3"),
    "Obelisk": ("#F3E8FF", "#7A52C7"),
    "Event": ("#FFF2DC", "#C77700"),
    "Arcanist": ("#E8E4FF", "#5B54C9"),
    "Codes": ("#E6F7F1", "#147D64"),
}


def icon_font(size: int) -> QFont:
    """系统线性图标字体（Windows 自带；缺 Fluent 时退回 MDL2）。"""
    font = QFont()
    font.setFamilies(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
    font.setPixelSize(size)
    return font


def add_shadow(widget: QWidget):
    """轻粉色投影，只给内容基本静态的卡片用（日志卡不加，避免每条日志重绘整卡）。"""
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(18)
    eff.setOffset(0, 3)
    eff.setColor(QColor(214, 130, 156, 46))
    widget.setGraphicsEffect(eff)
    return widget


class Card(QFrame):
    """白圆角卡片：可选图标标题行（可带右侧小控件）+ 内容区。"""

    def __init__(self, title: str = "", parent=None, icon: str = "", shadow: bool = False):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        if shadow:
            add_shadow(self)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(14, 12, 14, 12)
        self._lay.setSpacing(8)
        self._title_row = None
        self._title_label = None
        if title:
            self._title_row = QHBoxLayout()
            self._title_row.setSpacing(6)
            if icon:
                ic = QLabel(icon, self)
                ic.setFont(icon_font(13))
                ic.setStyleSheet("color: %s; background: transparent;" % THEME.primary)
                ic.setFixedWidth(16)
                self._title_row.addWidget(ic)
            self._title_label = QLabel(title, self)
            self._title_label.setObjectName("CardTitle")
            self._title_row.addWidget(self._title_label)
            self._title_row.addStretch(1)
            self._lay.addLayout(self._title_row)

    def add(self, widget: QWidget, stretch: int = 0):
        self._lay.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout):
        self._lay.addLayout(layout)
        return layout

    def add_title_widget(self, widget: QWidget):
        if self._title_row is not None:
            self._title_row.addWidget(widget)
        return widget


class ToggleSwitch(QWidget):
    """圆角拨动开关（自绘，无需图标资源）。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self.setFixedSize(38, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, emit: bool = False):
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        self.update()
        if emit:
            self.toggled.emit(checked)

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.setChecked(not self._checked, emit=True)
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = QColor(THEME.primary if self._checked else THEME.input_border)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(1, 2, 36, 18), 9, 9)
        painter.setBrush(QColor("#FFFFFF"))
        knob_x = 21 if self._checked else 3
        painter.drawEllipse(QRectF(knob_x, 4, 14, 14))


class Chip(QPushButton):
    """过滤 chip（可选中；单选/取消由页面自己管）。"""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("ChipBtn")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class NavButton(QPushButton):
    """侧栏导航按钮：系统线性图标 + 文字，选中态白底粉字。"""

    def __init__(self, glyph: str, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("NavBtn")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 12, 0)
        lay.setSpacing(10)
        self._icon = QLabel(glyph, self)
        self._icon.setFont(icon_font(13))
        self._icon.setFixedWidth(18)
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._icon)
        self._text = QLabel(text, self)
        lay.addWidget(self._text, 1)
        self.toggled.connect(self._sync_checked)
        self._sync_checked(False)

    def _sync_checked(self, checked: bool):
        color = THEME.sidebar_active_text if checked else THEME.sidebar_text
        self._icon.setStyleSheet("background: transparent; color: %s;" % color)
        self._text.setStyleSheet(
            "background: transparent; color: %s; font-size: %dpx; font-weight: 600;"
            % (color, THEME.fs_nav))


class ScriptRow(QFrame):
    """脚本配置页的一行：⠿ 拖动柄 + 序号 + 首字母徽标 + 名称/说明 + 图标齿轮 + 行尾开关。

    拖动只在行内（左侧 ⠿ 区按下并移动）触发，是否允许换位由页面按分支判断。
    """

    toggled = Signal(str, bool)
    gear_clicked = Signal(str)
    drag_begin = Signal(str)
    drag_move = Signal(str, float, float)   # 全局屏幕 y / x
    drag_end = Signal(str)

    HANDLE_ZONE = 36

    def __init__(self, name: str, desc: str, enabled: bool,
                 has_params: bool = False, parent=None):
        super().__init__(parent)
        self.name = name
        self._drag_armed = False
        self._dragging = False
        self._press_global_y = 0.0
        self.setObjectName("ScriptRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(48)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 10, 4)
        lay.setSpacing(8)

        self._handle = QLabel("⠿", self)
        self._handle.setObjectName("Dim")
        self._handle.setFixedWidth(16)
        self._handle.setToolTip("按住上下拖动，同分支内调整顺序")
        self._handle.setCursor(Qt.CursorShape.SizeVerCursor)
        lay.addWidget(self._handle)

        self._idx = QLabel("1", self)
        self._idx.setObjectName("Dim")
        self._idx.setFixedWidth(16)
        lay.addWidget(self._idx)

        bg, fg = SCRIPT_BADGE_COLORS.get(name, (THEME.primary_soft, THEME.primary_pressed))
        self._badge = QLabel(name[:1], self)
        self._badge.setFixedSize(26, 26)
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge.setStyleSheet(
            "QLabel { background:%s; color:%s; border-radius:8px; font-weight:700;"
            " font-size:12px; }" % (bg, fg))
        lay.addWidget(self._badge)

        self._name = QLabel(name, self)
        self._name.setStyleSheet("font-weight:700; font-size:13px;")
        lay.addWidget(self._name)

        self._desc = QLabel(desc, self)
        self._desc.setObjectName("Faint")
        lay.addWidget(self._desc, 1)

        self._gear = QPushButton("\uE713", self)
        self._gear.setObjectName("ToolBtn")
        self._gear.setFont(icon_font(12))
        self._gear.setStyleSheet(
            'QPushButton { border:none; background:transparent; padding:0px; min-width:0px; color:%s;'
            ' font-family:"Segoe Fluent Icons"; font-size:14px; }'
            'QPushButton:hover { background:%s; color:%s; border-radius:8px; }'
            % (THEME.text_dim, THEME.primary_soft, THEME.primary_pressed))
        self._gear.setCursor(Qt.CursorShape.PointingHandCursor)
        self._gear.setFixedWidth(30)
        self._gear.setToolTip("参数设置")
        self._gear.setVisible(bool(has_params))
        self._gear.clicked.connect(lambda: self.gear_clicked.emit(self.name))
        lay.addWidget(self._gear)

        self.switch = ToggleSwitch(enabled, self)
        self.switch.toggled.connect(lambda checked: self.toggled.emit(self.name, checked))
        lay.addWidget(self.switch)
        self.set_enabled_visual(enabled)

    def set_index(self, index: int):
        self._idx.setText(str(index))

    def set_enabled_visual(self, enabled: bool):
        self._enabled = bool(enabled)
        self._name.setStyleSheet(
            "font-weight:700; font-size:13px; color:%s;"
            % (THEME.text if enabled else THEME.text_faint))
        self._desc.setStyleSheet(
            "color:%s;" % (THEME.text_dim if enabled else THEME.text_faint))
        self._badge.setEnabled(True)
        self._badge.setStyleSheet(
            "QLabel { background:%s; color:%s; border-radius:8px; font-weight:700;"
            " font-size:12px; }"
            % (SCRIPT_BADGE_COLORS.get(self.name, (THEME.primary_soft, THEME.primary_pressed))
               if enabled else (THEME.grey, THEME.text_faint)))
        bg = THEME.card if enabled else THEME.grey
        border = THEME.card_border if enabled else "transparent"
        self.setStyleSheet(
            "QFrame#ScriptRow { background:%s; border:1px solid %s; border-radius:12px; }"
            % (bg, border))
        self.switch.setToolTip("已启用" if enabled else "已关闭")

    def _fade_targets(self):
        return (self._handle, self._idx, self._badge, self._name, self._desc, self._gear, self.switch)

    def set_placeholder_visual(self, active: bool):
        """拖动时本行变成虚线占位框（内容淡化），松手后恢复启用/关闭样式。"""
        if active:
            self.setStyleSheet(
                "QFrame#ScriptRow { background:#FFF7FA; border:2px dashed %s; border-radius:12px; }"
                % THEME.primary)
            for w in self._fade_targets():
                eff = QGraphicsOpacityEffect(w)
                eff.setOpacity(0.32)
                w.setGraphicsEffect(eff)
        else:
            for w in self._fade_targets():
                w.setGraphicsEffect(None)
            self.set_enabled_visual(self._enabled)

    # ---- 拖动（仅左侧手柄区）

    def mousePressEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and event.position().x() <= self.HANDLE_ZONE):
            self._drag_armed = True
            self._dragging = False
            self._press_global_y = event.globalPosition().y()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_armed and event.buttons() & Qt.MouseButton.LeftButton:
            gy = event.globalPosition().y()
            if not self._dragging and abs(gy - self._press_global_y) > 4:
                self._dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._handle.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.drag_begin.emit(self.name)
            if self._dragging:
                self.drag_move.emit(self.name, gy, event.globalPosition().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_armed:
            self._drag_armed = False
            self.unsetCursor()
            self._handle.setCursor(Qt.CursorShape.SizeVerCursor)
            if self._dragging:
                self._dragging = False
                self.drag_end.emit(self.name)
            event.accept()
            return
        super().mouseReleaseEvent(event)