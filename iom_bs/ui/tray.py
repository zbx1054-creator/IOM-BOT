# -*- coding: utf-8 -*-
"""系统托盘：QSystemTrayIcon 封装。"""

from __future__ import annotations

import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class Tray(QObject):
    """托盘图标：左键还原主窗口，右键「显示主窗口 / 退出程序」。"""

    show_requested = Signal()
    quit_requested = Signal()

    def __init__(self, icon_path: str, parent=None):
        super().__init__(parent)
        self._icon = QIcon(icon_path) if icon_path and os.path.isfile(icon_path) else QIcon()
        self._tray = QSystemTrayIcon(self._icon, self)
        self._notified = False
        menu = QMenu()
        act_show = QAction("显示主窗口", menu)
        act_quit = QAction("退出程序", menu)
        act_show.triggered.connect(self.show_requested)
        act_quit.triggered.connect(self.quit_requested)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_quit)
        self._tray.setContextMenu(menu)
        self._tray.setToolTip("IOM-BOT")
        self._tray.activated.connect(self._on_activated)

    def show(self):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()

    def hide(self):
        self._tray.hide()

    def notify_hidden(self):
        """首次收进托盘时气泡提示一次。"""
        if self._notified:
            return
        self._notified = True
        self._tray.showMessage(
            "IOM-BOT",
            "程序已收进托盘，挂机继续运行；点击托盘图标可重新打开窗口。",
            self._icon, 3000)

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_requested.emit()