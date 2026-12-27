# -*- coding: utf-8 -*-
"""设置页：开机自启动、启动后自动开始挂机、ADB 与节奏、识别截图。

点「保存设置」把表单写回 cfg 并发出 config_changed（控制器负责落盘 + 同步引擎）；
开机自启动单独发 autostart_changed，由控制器写 HKCU Run 项。
"""

from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ...app import autostart_enabled
from ...config import GAME_JSON_PATH, GameJsonConfig
from ...game_json import (
    GAME_JSON_INTERVAL_MAX, GAME_JSON_INTERVAL_MIN, load_game_json_cache,
)
from ..theme import THEME
from ..widgets import Card, ToggleSwitch


class SettingsPage(QWidget):
    """设置页。"""

    config_changed = Signal()
    autostart_changed = Signal(bool)
    export_game_json_requested = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._build_ui()
        self.refresh_from_config()
        self._autostart.setChecked(autostart_enabled())

    # ------------------------------------------------------------ 构建

    def _section(self, content: QVBoxLayout, title: str, icon: str = "") -> Card:
        card = Card(title, self, icon=icon, shadow=True)
        content.addWidget(card)
        return card

    def _toggle_row(self, card: Card, title: str, desc: str, switch: ToggleSwitch):
        row = QHBoxLayout()
        row.setSpacing(12)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        name = QLabel(title, self)
        name.setStyleSheet("font-weight:600;")
        text_col.addWidget(name)
        sub = QLabel(desc, self)
        sub.setObjectName("Faint")
        sub.setWordWrap(True)
        text_col.addWidget(sub)
        row.addLayout(text_col, 1)
        row.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
        card.add_layout(row)

    def _edit_row(self, card: Card, title: str, desc: str, widget: QWidget):
        row = QHBoxLayout()
        row.setSpacing(12)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        name = QLabel(title, self)
        name.setStyleSheet("font-weight:600;")
        text_col.addWidget(name)
        if desc:
            sub = QLabel(desc, self)
            sub.setObjectName("Faint")
            sub.setWordWrap(True)
            text_col.addWidget(sub)
        row.addLayout(text_col, 1)
        row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        card.add_layout(row)

    def _build_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(22, 16, 22, 8)
        outer.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.viewport().setAutoFillBackground(False)
        content_widget = QWidget(scroll)
        content = QVBoxLayout(content_widget)
        content.setContentsMargins(6, 4, 16, 12)
        content.setSpacing(10)

        title = QLabel("设置", content_widget)
        title.setObjectName("PageTitle")
        content.addWidget(title)
        subtitle = QLabel("启动方式、ADB 与操作节奏、识别截图保留策略", content_widget)
        subtitle.setObjectName("PageSub")
        content.addWidget(subtitle)

        # ---- 启动
        card = self._section(content, "启动", "\uE768")
        self._autostart = ToggleSwitch(False, self)
        self._toggle_row(card, "开机自启动",
                         "写入当前用户启动项 IOM-BOT（不覆盖旧版助手）；下次登录系统后自动打开本程序。",
                         self._autostart)
        self._auto_start = ToggleSwitch(False, self)
        self._toggle_row(card, "启动后自动开始挂机",
                         "打开满 3 秒后自动点开始；模拟器没开时会顺手拉起。",
                         self._auto_start)

        # ---- ADB 与节奏
        card = self._section(content, "ADB 与节奏", "\uE713")
        adb_box = QWidget(self)
        adb_row = QHBoxLayout(adb_box)
        adb_row.setContentsMargins(0, 0, 0, 0)
        adb_row.setSpacing(6)
        self._adb_path = QLineEdit(adb_box)
        self._adb_path.setMinimumWidth(280)
        self._adb_path.setPlaceholderText(r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe")
        browse = QPushButton("浏览", adb_box)
        browse.setObjectName("ToolBtn")
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(self._browse_adb)
        adb_row.addWidget(self._adb_path, 1)
        adb_row.addWidget(browse)
        self._edit_row(card, "ADB 路径", "BlueStacks 自带的 HD-Adb.exe", adb_box)

        self._serial = QLineEdit(self)
        self._serial.setMinimumWidth(200)
        self._serial.setPlaceholderText("127.0.0.1:5555")
        self._edit_row(card, "ADB 序列号", "模拟器 adb 地址（默认 127.0.0.1:5555）", self._serial)

        self._interval = QSpinBox(self)
        self._interval.setRange(100, 3000)
        self._interval.setSingleStep(50)
        self._interval.setSuffix(" ms")
        self._edit_row(card, "操作间隔", "脚本步骤之间的停顿，太大拖慢挂机，太小容易点空。", self._interval)

        self._item_timeout = QSpinBox(self)
        self._item_timeout.setRange(5, 600)
        self._item_timeout.setSuffix(" 秒")
        self._edit_row(card, "单脚本超时", "单个脚本一次执行的最长等待时间。", self._item_timeout)

        self._run_once_timeout = QSpinBox(self)
        self._run_once_timeout.setRange(10, 900)
        self._run_once_timeout.setSuffix(" 秒")
        self._edit_row(card, "单次运行超时", "单次运行（一次脚本动作）的超时兜底。", self._run_once_timeout)

        # ---- 游戏数据（JSON）
        card = self._section(content, "游戏数据（JSON）", "\uE943")
        self._gj_enabled = ToggleSwitch(False, self)
        self._toggle_row(
            card, "轮前自动抓取游戏 JSON",
            "每轮挂机开始前检查是否到期，到期自动进 Stats 双击导出并落盘到 logs\\game-stats.json，供自动刷矿及后续计算器共用；未到期直接跳过。",
            self._gj_enabled,
        )
        self._gj_interval = QSpinBox(self)
        self._gj_interval.setRange(GAME_JSON_INTERVAL_MIN, GAME_JSON_INTERVAL_MAX)
        self._gj_interval.setSuffix(" 分钟")
        self._edit_row(card, "JSON 更新间隔", "两次导出之间的间隔（1–1440 分钟，默认 30）；重启自动续期。",
                       self._gj_interval)

        gj_foot = QHBoxLayout()
        gj_foot.setSpacing(8)
        self._gj_status = QLabel("尚未抓取过游戏 JSON", self)
        self._gj_status.setObjectName("Faint")
        self._gj_status.setWordWrap(True)
        gj_foot.addWidget(self._gj_status, 1)
        self._export_gj_btn = QPushButton("立即导出 JSON", self)
        self._export_gj_btn.setObjectName("SoftBtn")
        self._export_gj_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_gj_btn.setToolTip(
            "立即前往游戏 Stats 页双击 Export，自动把最新存档 JSON 导出并写入脚本（logs\\game-stats.json）")
        self._export_gj_btn.clicked.connect(self.export_game_json_requested.emit)
        gj_foot.addWidget(self._export_gj_btn)
        open_gj = QPushButton("打开 JSON", self)
        open_gj.setObjectName("ToolBtn")
        open_gj.setCursor(Qt.CursorShape.PointingHandCursor)
        open_gj.clicked.connect(self._open_game_json)
        gj_foot.addWidget(open_gj)
        copy_gj = QPushButton("复制 JSON", self)
        copy_gj.setObjectName("ToolBtn")
        copy_gj.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_gj.clicked.connect(self._copy_game_json)
        gj_foot.addWidget(copy_gj)
        card.add_layout(gj_foot)

        # ---- 识别截图
        card = self._section(content, "识别截图", "\uE91B")
        self._card_shot = ToggleSwitch(True, self)
        self._toggle_row(card, "保存识别截图",
                         "每次卡牌 OCR 的同一帧原样存到 logs\\card-shots（按日期分子目录），方便回来核对识别问题。",
                         self._card_shot)
        self._keep_days = QSpinBox(self)
        self._keep_days.setRange(1, 90)
        self._keep_days.setSuffix(" 天")
        self._edit_row(card, "截图保留天数", "超过天数的识别截图自动清理。", self._keep_days)

        # ---- 保存
        foot = QHBoxLayout()
        foot.setSpacing(10)
        self._save_btn = QPushButton("保存设置", content_widget)
        self._save_btn.setObjectName("PrimaryBtn")
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.clicked.connect(self._on_save)
        foot.addWidget(self._save_btn)
        self._msg = QLabel("修改后点保存：写入 config.json 并同步到正在运行的引擎。", content_widget)
        self._msg.setObjectName("Faint")
        self._msg.setWordWrap(True)
        foot.addWidget(self._msg, 1)
        content.addLayout(foot)
        content.addStretch(1)

        scroll.setWidget(content_widget)
        outer.addWidget(scroll)
        self._content_widget = content_widget

    # ------------------------------------------------------------ 数据

    def refresh_from_config(self):
        engine = self.cfg.engine
        self._adb_path.setText(str(engine.adb_path or ""))
        self._adb_path.setCursorPosition(0)
        self._serial.setText(str(engine.adb_serial or ""))
        self._interval.setValue(int(engine.interval_ms))
        self._item_timeout.setValue(int(engine.item_timeout))
        self._run_once_timeout.setValue(int(engine.run_once_timeout))
        self._card_shot.setChecked(bool(engine.card_shot))
        self._keep_days.setValue(int(engine.card_shot_keep_days))
        self._auto_start.setChecked(bool(self.cfg.auto_start))
        gj = getattr(self.cfg, "game_json", None) or GameJsonConfig()
        self._gj_enabled.setChecked(bool(gj.enabled))
        self._gj_interval.setValue(int(gj.interval_minutes))
        self._refresh_game_json_status()

    def _refresh_game_json_status(self):
        self._gj_status.setStyleSheet("")
        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok:
            self._gj_status.setText("尚未抓取过游戏 JSON（logs\\game-stats.json 未生成）")
            return
        fetched = time.strftime("%m-%d %H:%M", time.localtime(rec["fetched_at"])) if rec["fetched_at"] else "—"
        nxt = (time.strftime("%m-%d %H:%M", time.localtime(rec["next_update_at"]))
               if rec["next_update_at"] > time.time() else "下一轮更新")
        ver = rec.get("version") or "?"
        floor = int(float(((rec.get("data") or {}).get("stats") or {}).get("current_floor", 0) or 0))
        self._gj_status.setText("最新：%s · %s · 第 %d 层 · 下次：%s" % (fetched, ver, floor, nxt))

    def set_game_json_busy(self, busy: bool, note: str = ""):
        """同步立即导出按钮的禁用态与过程提示。"""
        self._export_gj_btn.setEnabled(not busy)
        self._export_gj_btn.setText("正在导出…" if busy else "立即导出 JSON")
        if note:
            self._gj_status.setStyleSheet("color:%s; font-size:11px;" % THEME.primary_pressed)
            self._gj_status.setText(note)

    def notify_game_json_synced(self, ok: bool, message: str = ""):
        """导出完成（手动或轮前自动）后刷新状态文本与提示色。"""
        self._export_gj_btn.setEnabled(True)
        self._export_gj_btn.setText("立即导出 JSON")
        if ok:
            self._refresh_game_json_status()
            stamp = time.strftime("%H:%M:%S")
            tail = (" · " + message) if message else ""
            self._gj_status.setStyleSheet("color:%s; font-size:11px;" % THEME.ok)
            self._gj_status.setText("已导出 %s%s · %s" % (stamp, tail, self._gj_status.text()))
        else:
            self._gj_status.setStyleSheet("color:%s; font-size:11px;" % THEME.error)
            self._gj_status.setText("导出失败：%s" % (message or "详见运行日志"))

    def _open_game_json(self):
        target = GAME_JSON_PATH if os.path.isfile(GAME_JSON_PATH) else os.path.dirname(GAME_JSON_PATH)
        if os.path.exists(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def _copy_game_json(self):
        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok or not rec.get("data"):
            self._gj_status.setText("暂无可复制的游戏 JSON 缓存")
            return
        import json as _json
        QApplication.clipboard().setText(_json.dumps(rec["data"], ensure_ascii=False))
        self._gj_status.setText("已将最新游戏 JSON 复制到剪贴板")

    def _browse_adb(self):
        start_dir = os.path.dirname(self._adb_path.text().strip()) or ""
        if not os.path.isdir(start_dir):
            start_dir = ""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 HD-Adb.exe", start_dir, "可执行文件 (*.exe);;所有文件 (*)")
        if path:
            self._adb_path.setText(path)

    def _on_save(self):
        cfg = self.cfg
        cfg.engine.adb_path = self._adb_path.text().strip()
        cfg.engine.adb_serial = self._serial.text().strip()
        cfg.engine.interval_ms = int(self._interval.value())
        cfg.engine.item_timeout = int(self._item_timeout.value())
        cfg.engine.run_once_timeout = int(self._run_once_timeout.value())
        cfg.engine.card_shot = bool(self._card_shot.isChecked())
        cfg.engine.card_shot_keep_days = int(self._keep_days.value())
        cfg.auto_start = bool(self._auto_start.isChecked())
        if getattr(cfg, "game_json", None) is None:
            cfg.game_json = GameJsonConfig()
        cfg.game_json.enabled = bool(self._gj_enabled.isChecked())
        cfg.game_json.interval_minutes = int(self._gj_interval.value())
        want_autostart = bool(self._autostart.isChecked())
        if want_autostart != autostart_enabled():
            self.autostart_changed.emit(want_autostart)
        self._msg.setText("正在保存…")
        self.config_changed.emit()

    def notify_saved(self, ok: bool, message: str = ""):
        """控制器落盘后回报结果。"""
        stamp = time.strftime("%H:%M:%S")
        if ok:
            self._msg.setText("已保存 %s · 已写入 config.json%s"
                              % (stamp, message))
            self._msg.setStyleSheet("color:%s; font-size:11px;" % THEME.ok)
        else:
            self._msg.setText("保存失败：%s" % (message or "未知错误"))
            self._msg.setStyleSheet("color:%s; font-size:11px;" % THEME.error)

    def on_shown(self):
        self._autostart.setChecked(autostart_enabled())
        self._refresh_game_json_status()