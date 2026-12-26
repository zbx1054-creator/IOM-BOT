# -*- coding: utf-8 -*-
"""主窗口：无边框窗口、自绘标题栏、三页导航、底部状态条、拖边缩放与自收回。

三页（运行日志 / 脚本配置 / 设置）使用 ui/pages 下的真实页面；本窗口只负责
外框、导航、底部状态条与状态展示，业务动作通过信号交给 __main__ 的控制器。
"""

from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from .. import APP_NAME, APP_VERSION
from ..config import ICON_PATH
from .pages.log_page import LogPage
from .pages.scripts_page import ScriptsPage, fmt_hms, fmt_mmss
from .pages.settings_page import SettingsPage
from .theme import THEME
from .widgets import NavButton, add_shadow

_WIN_MARGIN = 6     # 外圈留给拖边缩放
_MIN_W = 980
_MIN_H = 640

# 缩放边位掩码
_EDGE_L, _EDGE_R, _EDGE_T, _EDGE_B = 1, 2, 4, 8


class MainWindow(QWidget):
    """无边框主窗口：外框 + 三页 + 底部状态条。"""

    close_requested = Signal()
    hide_requested = Signal()
    start_requested = Signal()
    pause_requested = Signal()
    resume_requested = Signal()
    stop_requested = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._ui_state = "stopped"
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(_MIN_W, _MIN_H)
        icon_path = ICON_PATH
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self._icon_path = icon_path
        self._resize_edges = 0
        self._press_global = QPoint()
        self._start_geom = QRect()
        self._drag_offset = QPoint()
        self._dragging = False
        self._allow_close = False
        self._clamping = False

        self._build_ui()
        self._build_titlebar()
        self._build_body()
        self._build_bottom_bar()
        self._switch_page("log")

    # ------------------------------------------------------------ 构建

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._root = QWidget(self)
        self._root.setObjectName("WindowRoot")
        self._root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(self._root)
        self._root_layout = QVBoxLayout(self._root)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)

    def _build_titlebar(self):
        bar = QWidget(self._root)
        bar.setObjectName("TitleBar")
        bar.setFixedHeight(THEME.title_h)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 0, 10, 0)
        lay.setSpacing(8)

        icon = QLabel(bar)
        if os.path.isfile(self._icon_path):
            pix = QPixmap(self._icon_path).scaled(
                26, 26, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            icon.setPixmap(pix)
        else:
            icon.setText("⛏")
        lay.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)

        title = QLabel(APP_NAME, bar)
        title.setObjectName("AppTitle")
        lay.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)

        badge = QLabel("v%s" % APP_VERSION, bar)
        badge.setObjectName("VersionBadge")
        lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addStretch(1)

        self._state_pill = QLabel("已停止", bar)
        self._state_pill.setObjectName("StatePill")
        lay.addWidget(self._state_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addSpacing(6)

        self._min_btn = QPushButton("─", bar)
        self._min_btn.setObjectName("TitleBtn")
        self._min_btn.setToolTip("收进托盘")
        self._min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._min_btn.clicked.connect(self.hide_requested.emit)
        lay.addWidget(self._min_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._close_btn = QPushButton("✕", bar)
        self._close_btn.setObjectName("TitleClose")
        self._close_btn.setProperty("class", "TitleBtn")
        self._close_btn.setStyleSheet(
            "QPushButton { border:none; background:transparent; border-radius:8px;"
            " font-size:15px; min-width:32px; min-height:28px; }"
            "QPushButton:hover { background:%s; color:%s; }" % (THEME.error_soft, THEME.error))
        self._close_btn.setToolTip("关闭程序")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.close_requested.emit)
        lay.addWidget(self._close_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        bar.mousePressEvent = self._title_press
        bar.mouseMoveEvent = self._title_move
        bar.mouseReleaseEvent = self._title_release
        bar.mouseDoubleClickEvent = lambda _e: None
        self._title_bar = bar
        self._root_layout.addWidget(bar)

    def _build_body(self):
        body = QWidget(self._root)
        lay = QHBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # --- 侧栏
        side = QWidget(body)
        side.setObjectName("Sidebar")
        side.setFixedWidth(THEME.side_w)
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 16, 12, 14)
        sl.setSpacing(6)
        nav_head = QLabel("助手", side)
        nav_head.setObjectName("SideHeading")
        sl.addWidget(nav_head)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons = {}
        for key, text, glyph in (("log", "运行日志", "\uE8A5"),
                                 ("scripts", "脚本配置", "\uE8FD"),
                                 ("settings", "设置", "\uE713")):
            btn = NavButton(glyph, text, side)
            btn.clicked.connect(lambda _c=False, k=key: self._switch_page(k))
            self._nav_group.addButton(btn)
            self._nav_buttons[key] = btn
            sl.addWidget(btn)

        # 运行日志页专属：当前日志 / 历史日志
        self._log_sub_box = QWidget(side)
        ssl = QVBoxLayout(self._log_sub_box)
        ssl.setContentsMargins(0, 10, 0, 0)
        ssl.setSpacing(6)
        sub_head = QLabel("日志视图", self._log_sub_box)
        sub_head.setObjectName("SideHeading")
        ssl.addWidget(sub_head)
        self._sub_group = QButtonGroup(self)
        self._sub_group.setExclusive(True)
        self._sub_buttons = {}
        for key, text in (("current", "当前日志"), ("history", "历史日志")):
            btn = QPushButton(text, self._log_sub_box)
            btn.setObjectName("SideSubBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=key: self._on_sub_changed(k))
            self._sub_group.addButton(btn)
            self._sub_buttons[key] = btn
            ssl.addWidget(btn)
        self._sub_buttons["current"].setChecked(True)
        sl.addWidget(self._log_sub_box)
        sl.addStretch(1)

        lay.addWidget(side)

        # --- 右侧主内容列：页面栈 + 底部状态条（侧栏因此通到窗口底部）
        self._right_col = QWidget(body)
        self._right_layout = QVBoxLayout(self._right_col)
        self._right_layout.setContentsMargins(0, 0, 0, 0)
        self._right_layout.setSpacing(0)
        self._stack = QStackedWidget(self._right_col)
        self._pages = {}
        for key, page in (("log", LogPage(self.cfg, self._stack)),
                          ("scripts", ScriptsPage(self.cfg, self._stack)),
                          ("settings", SettingsPage(self.cfg, self._stack))):
            self._pages[key] = page
            self._stack.addWidget(page)
        self._current_page = "log"
        self._right_layout.addWidget(self._stack, 1)
        lay.addWidget(self._right_col, 1)
        self._root_layout.addWidget(body, 1)

    def _build_bottom_bar(self):
        bar = QWidget(self._right_col)
        bar.setObjectName("BottomBar")
        bar.setFixedHeight(THEME.bottom_h)
        outer_lay = QHBoxLayout(bar)
        outer_lay.setContentsMargins(18, 6, 18, 10)
        outer_lay.setSpacing(0)

        card = QFrame(bar)
        card.setObjectName("BottomCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        add_shadow(card)
        outer_lay.addWidget(card)

        lay = QHBoxLayout(card)
        lay.setContentsMargins(16, 6, 10, 6)
        lay.setSpacing(12)

        self._state_label = QLabel("● 已停止", card)
        self._state_label.setObjectName("StateCapsule")
        self._state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._state_label.setStyleSheet(
            "QLabel#StateCapsule { background:%s; color:%s; border-radius:14px;"
            " padding:5px 14px; font-size:%dpx; font-weight:600; }"
            % (THEME.idle_soft, THEME.idle, THEME.fs_body))
        lay.addWidget(self._state_label)

        self._stat_pill = QLabel("", card)
        self._stat_pill.setObjectName("StatPill")
        self._stat_pill.setVisible(False)
        lay.addWidget(self._stat_pill)

        self._elapsed_label = QLabel("已运行 00:00:00", card)
        self._elapsed_label.setObjectName("Dim")
        lay.addWidget(self._elapsed_label)
        lay.addStretch(1)

        self._start_btn = QPushButton("▶ 开始", card)
        self._start_btn.setObjectName("PrimaryBtn")
        self._start_btn.setMinimumHeight(40)
        self._start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_btn.clicked.connect(self.start_requested.emit)
        lay.addWidget(self._start_btn)

        self._pause_btn = QPushButton("⏸ 暂停", card)
        self._pause_btn.setObjectName("PrimaryBtn")
        self._pause_btn.setMinimumHeight(40)
        self._pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pause_btn.setVisible(False)
        self._pause_btn.clicked.connect(self._on_pause_clicked)
        lay.addWidget(self._pause_btn)

        self._stop_btn = QPushButton("■ 停止", card)
        self._stop_btn.setObjectName("DangerBtn")
        self._stop_btn.setMinimumHeight(40)
        self._stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stop_btn.setEnabled(False)
        self._stop_btn.clicked.connect(self.stop_requested.emit)
        lay.addWidget(self._stop_btn)

        self._right_layout.addWidget(bar)

    # ------------------------------------------------------------ 页面切换

    def _switch_page(self, key: str):
        if key not in self._pages:
            return
        self._stack.setCurrentWidget(self._pages[key])
        self._current_page = key
        for k, btn in self._nav_buttons.items():
            btn.setChecked(k == key)
        self._log_sub_box.setVisible(key == "log")
        page = self._pages[key]
        if hasattr(page, "on_shown"):
            page.on_shown()

    def _on_sub_changed(self, key: str):
        self._pages["log"].set_mode(key)

    def show_log_page(self):
        """从「最近识别」跳转到运行日志页（并切到当前日志）。"""
        self._sub_buttons["current"].setChecked(True)
        self._pages["log"].set_mode("current")
        self._switch_page("log")

    def _on_pause_clicked(self):
        if self._ui_state == "paused":
            self.resume_requested.emit()
        else:
            self.pause_requested.emit()

    # ------------------------------------------------------------ 状态刷新

    def apply_status(self, snap, elapsed_seconds: float, state: str):
        """刷新标题栏状态胶囊、底部状态条与两页右栏（controller 每 ~400ms 调用）。"""
        self._ui_state = state
        palette = {
            "running": ("运行中", THEME.ok, THEME.ok_soft),
            "paused": ("已暂停", THEME.warn, THEME.warn_soft),
            "stopping": ("正在停止…", THEME.warn, THEME.warn_soft),
            "error": ("异常停止", THEME.error, THEME.error_soft),
            "stopped": ("已停止", THEME.idle, THEME.idle_soft),
        }
        text, fg, bg = palette.get(state, palette["stopped"])
        self._state_pill.setText(text)
        self._state_pill.setStyleSheet(
            "QLabel#StatePill { background:%s; color:%s; border-radius:13px;"
            " padding:4px 12px; font-size:%dpx; font-weight:600; }"
            % (bg, fg, THEME.fs_body))
        self._state_label.setText("● " + text)
        self._state_label.setStyleSheet(
            "QLabel#StateCapsule { background:%s; color:%s; border-radius:14px;"
            " padding:5px 14px; font-size:%dpx; font-weight:600; }"
            % (bg, fg, THEME.fs_body))
        self._elapsed_label.setText("已运行 %s" % fmt_hms(elapsed_seconds))

        parts = []
        if snap.rounds_completed > 0 or state in ("running", "paused"):
            parts.append("%d 轮" % int(snap.rounds_completed or 0))
        if snap.gift_total > 0:
            parts.append("gift %d" % int(snap.gift_total))
        if state in ("running", "paused") and snap.phase.startswith("gap") and snap.gap_remaining > 0:
            parts.append("空档 %s" % fmt_mmss(snap.gap_remaining))
        if parts:
            self._stat_pill.setText(" · ".join(parts))
            self._stat_pill.setVisible(True)
        else:
            self._stat_pill.setVisible(False)

        # 底部只保留两个按钮：主按钮（开始/暂停/继续）动态切换 + 停止
        self._start_btn.setVisible(state in ("stopped", "error"))
        if state in ("running", "paused"):
            self._pause_btn.setVisible(True)
            self._pause_btn.setEnabled(True)
            self._pause_btn.setText("▶ 继续" if state == "paused" else "⏸ 暂停")
        elif state == "stopping":
            self._pause_btn.setVisible(True)
            self._pause_btn.setEnabled(False)
        else:
            self._pause_btn.setVisible(False)
        self._stop_btn.setEnabled(state in ("running", "paused"))

        self._pages["log"].update_snapshot(snap)
        self._pages["scripts"].update_snapshot(snap, elapsed_seconds, state)

    def shutdown(self):
        self._pages["log"].shutdown()

    # ------------------------------------------------------------ 标题栏拖动

    def _title_press(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def _title_move(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def _title_release(self, _event):
        self._dragging = False

    # ------------------------------------------------------------ 工作区约束（自收回贴合）

    def _clamp_to_screen(self):
        """窗口超出工作区时收回：底部超出就上移贴合可用高度，保证窗口完整可见。"""
        if self._clamping:
            return
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x, y = self.x(), self.y()
        want_x, want_y = x, y
        if x + self.width() > avail.left() + avail.width():
            want_x = max(avail.left(), avail.left() + avail.width() - self.width())
        if x < avail.left():
            want_x = avail.left()
        if y + self.height() > avail.top() + avail.height():
            want_y = max(avail.top(), avail.top() + avail.height() - self.height())
        if y < avail.top():
            want_y = avail.top()
        if (want_x, want_y) != (x, y):
            self._clamping = True
            try:
                self.move(want_x, want_y)
            finally:
                self._clamping = False

    def moveEvent(self, event):
        super().moveEvent(event)
        self._clamp_to_screen()

    def showEvent(self, event):
        super().showEvent(event)
        self._clamp_to_screen()

    # ------------------------------------------------------------ 拖边缩放

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._root.setGeometry(self.rect().adjusted(
            _WIN_MARGIN, _WIN_MARGIN, -_WIN_MARGIN, -_WIN_MARGIN))

    def _hit_edge(self, pos) -> int:
        edges = 0
        if pos.x() <= _WIN_MARGIN:
            edges |= _EDGE_L
        elif pos.x() >= self.width() - _WIN_MARGIN:
            edges |= _EDGE_R
        if pos.y() <= _WIN_MARGIN:
            edges |= _EDGE_T
        elif pos.y() >= self.height() - _WIN_MARGIN:
            edges |= _EDGE_B
        return edges

    def _set_edge_cursor(self, edges: int):
        if edges in (_EDGE_L | _EDGE_T, _EDGE_R | _EDGE_B):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in (_EDGE_R | _EDGE_T, _EDGE_L | _EDGE_B):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges in (_EDGE_L, _EDGE_R):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges in (_EDGE_T, _EDGE_B):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._hit_edge(event.position().toPoint())
            if edges:
                self._resize_edges = edges
                self._press_global = event.globalPosition().toPoint()
                self._start_geom = self.geometry()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resize_edges and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._press_global
            geom = QRect(self._start_geom)
            if self._resize_edges & _EDGE_L:
                geom.setLeft(min(geom.left() + delta.x(), geom.right() - _MIN_W))
            if self._resize_edges & _EDGE_R:
                geom.setRight(max(geom.right() + delta.x(), geom.left() + _MIN_W))
            if self._resize_edges & _EDGE_T:
                geom.setTop(min(geom.top() + delta.y(), geom.bottom() - _MIN_H))
            if self._resize_edges & _EDGE_B:
                geom.setBottom(max(geom.bottom() + delta.y(), geom.top() + _MIN_H))
            self.setGeometry(geom)
            return
        self._set_edge_cursor(self._hit_edge(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._resize_edges = 0
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------ 关闭

    def closeEvent(self, event):
        """✕ 与 Alt+F4 走同一退出流程；_allow_close 置位后才真正关闭。"""
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        self.close_requested.emit()