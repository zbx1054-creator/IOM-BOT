# -*- coding: utf-8 -*-
"""脚本配置页：挂机/间隔两块列表 + 同分支拖动 + 行尾开关 + ⚙ 参数窗 + 右栏运行状态。

- 只有 Bomb / Drone / Obelisk / Lootbug / Event 带 ⚙ 参数窗；挂机标题旁带执行间隔 ⚙。
- 拖动只能在同分支内换位（指针移到另一分支只在本分支内夹紧，不跨分支）。
- 任何开关/排序/参数修改即时写回 cfg 并发 config_changed，由上位保存并同步引擎。
"""

from __future__ import annotations

import time

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...config import normalize_script_partition
from ...engine.scheduler import template_status
from ..theme import THEME
from ..widgets import Card, ScriptRow
from ..widgets.param_dialog import PARAM_SCRIPTS, IntervalDialog, ScriptParamDialog

_SIDE_MIN_W = 900

DESCRIPTIONS = {
    "Construct": "自动建造雕像",
    "Stargazing": "自动观星 / 星星升级",
    "AutoFarm": "自动刷矿 / 矿脉",
    "Card": "抽卡牌",
    "Store": "免费礼包领取",
    "Lootbug": "清理 Lootbug",
    "Founder&Lootfrog": "网格点击",
    "Bomb": "按队列投弹",
    "Drone": "升级 / 买油 / 燃料",
    "Obelisk": "长按方尖碑",
    "Event": "活动礼包拾取",
    "Arcanist": "奥术师资源切换",
    "Codes": "Wiki 兑换码",
}

_STATE_TEXT = {
    "running": "运行中", "paused": "已暂停", "stopping": "正在停止…",
    "stopped": "已停止", "error": "异常停止",
}

_RECENT_PLACEHOLDER = "暂无识别记录"
_HINT_TEXT = "按住行首 ⠿ 可在同分支内上下拖动排序；开关、排序与参数修改即时保存并同步到正在运行的引擎。"


def fmt_mmss(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return "%02d:%02d" % (seconds // 60, seconds % 60)


def fmt_hms(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return "%02d:%02d:%02d" % (h, m, s)


def clip_text(text: str, limit: int) -> str:
    raw = " ".join(str(text or "").split())
    return raw if len(raw) <= limit else raw[:max(1, limit - 1)] + "…"


class ScriptsPage(QWidget):
    """脚本配置页。"""

    config_changed = Signal()
    jump_log = Signal()
    export_game_json_requested = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._rows: dict[str, ScriptRow] = {}
        self._orders: dict[str, list[str]] = {"main": [], "gap": []}
        self._layouts: dict[str, QVBoxLayout] = {}
        self._boxes: dict[str, QWidget] = {}
        self._count_labels: dict[str, QLabel] = {}
        self._drag_name = ""
        self._pill = None
        self._recent: list[tuple[str, str]] = []
        self._build_ui()
        self._rebuild_rows()
        self._refresh_counts()
        self._refresh_interval_btn()
        self._refresh_templates()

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
        title_row.setSpacing(8)
        title = QLabel("脚本配置", self)
        title.setObjectName("PageTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        self._export_gj_btn = QPushButton("导出游戏 JSON", self)
        self._export_gj_btn.setObjectName("SoftBtn")
        self._export_gj_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_gj_btn.setToolTip(
            "立即去游戏 Stats 页导出最新存档 JSON 并写入脚本（挂机运行中会在当前步骤结束后执行）")
        self._export_gj_btn.clicked.connect(self.export_game_json_requested.emit)
        title_row.addWidget(self._export_gj_btn)
        self._banner = QLabel("已停止", self)
        self._banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._set_banner("stopped")
        title_row.addWidget(self._banner)
        head.addLayout(title_row)
        subtitle = QLabel("勾选启用的脚本、调整执行顺序和参数，修改即时保存并同步到引擎", self)
        subtitle.setObjectName("PageSub")
        head.addWidget(subtitle)
        left.addLayout(head)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.viewport().setAutoFillBackground(False)
        content = QWidget(scroll)
        content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._content_lay = QVBoxLayout(content)
        self._content_lay.setContentsMargins(6, 0, 14, 12)
        self._content_lay.setSpacing(8)

        self._content_lay.addLayout(self._section_header("挂机脚本", "main", with_interval=True))
        self._add_branch_box("main")
        self._content_lay.addSpacing(6)
        self._content_lay.addLayout(self._section_header("间隔脚本", "gap", with_interval=False))
        self._add_branch_box("gap")

        self._hint = QLabel(_HINT_TEXT, self)
        self._hint.setObjectName("Faint")
        self._hint.setWordWrap(True)
        self._content_lay.addSpacing(4)
        self._content_lay.addWidget(self._hint)
        self._content_lay.addStretch(1)
        scroll.setWidget(content)
        left.addWidget(scroll, 1)
        outer.addLayout(left, 1)

        # ---- 右栏
        self._side = QWidget(self)
        self._side.setFixedWidth(276)
        side_lay = QVBoxLayout(self._side)
        side_lay.setContentsMargins(0, 54, 0, 0)
        side_lay.setSpacing(12)
        side_lay.addWidget(self._build_run_card())
        side_lay.addWidget(self._build_recent_card())
        side_lay.addWidget(self._build_template_card())
        side_lay.addWidget(self._build_guide_card())
        side_lay.addStretch(1)
        outer.addWidget(self._side)

    def _section_header(self, title: str, branch: str, with_interval: bool) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        label = QLabel(title, self)
        label.setStyleSheet("font-size:15px; font-weight:700; color:%s;" % THEME.text)
        row.addWidget(label)
        row.addStretch(1)
        if with_interval:
            self._interval_btn = QPushButton("执行间隔", self)
            self._interval_btn.setObjectName("ToolBtn")
            self._interval_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._interval_btn.setToolTip("挂机脚本每轮结束后的等待时间（空档脚本在这段时间里调度）")
            self._interval_btn.clicked.connect(self._open_interval)
            row.addWidget(self._interval_btn)
        count = QLabel("0/0 启用", self)
        count.setStyleSheet(
            "QLabel { background:%s; color:%s; border-radius:9px; padding:3px 11px;"
            " font-size:11px; font-weight:600; }" % (THEME.primary_soft, THEME.primary_pressed))
        row.addWidget(count)
        self._count_labels[branch] = count
        return row

    def _add_branch_box(self, branch: str):
        box = QWidget(self)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._boxes[branch] = box
        self._layouts[branch] = lay
        self._content_lay.addWidget(box)

    def _info_row(self, card: Card, title: str):
        row = QHBoxLayout()
        row.setSpacing(8)
        name = QLabel(title, self)
        name.setObjectName("Faint")
        name.setFixedWidth(84)
        name.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        row.addWidget(name)
        value = QLabel("—", self)
        value.setWordWrap(True)
        value.setStyleSheet("font-weight:600;")
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(value, 1)
        card.add_layout(row)
        return value

    def _build_run_card(self) -> Card:
        card = Card("本次运行", self, icon="\uE768", shadow=True)
        self._v_round = self._info_row(card, "轮次")
        self._v_current = self._info_row(card, "当前脚本/步骤")
        self._v_progress = self._info_row(card, "进度")
        self._v_obelisk = self._info_row(card, "下次 Obelisk")
        self._v_gap = self._info_row(card, "空档倒计时")
        self._v_elapsed = self._info_row(card, "已运行")
        self._v_engine = self._info_row(card, "引擎")
        self._v_adb = self._info_row(card, "设备")
        return card

    def _build_recent_card(self) -> Card:
        card = Card("最近识别", self, icon="\uE8FD", shadow=True)
        jump = QPushButton("查看运行日志", self)
        jump.setObjectName("ToolBtn")
        jump.setCursor(Qt.CursorShape.PointingHandCursor)
        jump.clicked.connect(self.jump_log.emit)
        card.add_title_widget(jump)
        self._recent_labels = []
        for _ in range(3):
            label = QLabel(_RECENT_PLACEHOLDER, self)
            label.setObjectName("Faint")
            label.setWordWrap(True)
            card.add(label)
            self._recent_labels.append(label)
        return card

    def _build_template_card(self) -> Card:
        card = Card("模板检查", self, icon="\uE8A5", shadow=True)
        self._template_label = QLabel("模板就绪 —/—", self)
        card.add(self._template_label)
        self._template_missing = QLabel("", self)
        self._template_missing.setObjectName("Faint")
        self._template_missing.setWordWrap(True)
        card.add(self._template_missing)
        return card

    def _build_guide_card(self) -> Card:
        card = Card("优先级与协同说明", self, icon="\uE946", shadow=True)
        lbl = QLabel(
            "• 雕像 / 观星 / 刷矿的控制权按左侧拖动顺序先到先得。\n"
            "• 开启雕像且缺 W4 星星时，自动调用观星刷星。\n"
            "• 开启黑洞模式时，自动暂停雕像与星星升级。",
            self,
        )
        lbl.setObjectName("Faint")
        lbl.setWordWrap(True)
        card.add(lbl)
        return card

    # ------------------------------------------------------------ 行构建与刷新

    def _rebuild_rows(self):
        for branch in ("main", "gap"):
            lay = self._layouts[branch]
            while lay.count():
                item = lay.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
        self._rows.clear()
        self._orders = {
            "main": list(self.cfg.scripts.main_order),
            "gap": list(self.cfg.scripts.gap_order),
        }
        for branch, names in self._orders.items():
            for idx, name in enumerate(names, 1):
                item_cfg = self.cfg.scripts.items.get(name) or {}
                row = ScriptRow(name, DESCRIPTIONS.get(name, ""),
                                bool(item_cfg.get("enabled", False)),
                                has_params=name in PARAM_SCRIPTS,
                                parent=self._boxes[branch])
                row.set_index(idx)
                row.toggled.connect(self._on_row_toggled)
                row.gear_clicked.connect(self._open_params)
                row.drag_begin.connect(self._on_drag_begin)
                row.drag_move.connect(self._on_drag_move)
                row.drag_end.connect(self._on_drag_end)
                self._layouts[branch].addWidget(row)
                self._rows[name] = row

    def _refresh_counts(self):
        for branch in ("main", "gap"):
            names = self._orders.get(branch, [])
            enabled = sum(1 for n in names
                          if (self.cfg.scripts.items.get(n) or {}).get("enabled"))
            self._count_labels[branch].setText("%d/%d 启用" % (enabled, len(names)))

    def _refresh_interval_btn(self):
        minutes = int(getattr(self.cfg.loop, "gap_minutes", 0) or 0)
        seconds = int(getattr(self.cfg.loop, "gap_seconds", 0) or 0)
        self._interval_btn.setText("执行间隔 %d分%02d秒" % (minutes, seconds))

    def _refresh_templates(self):
        try:
            status = template_status()
        except Exception as exc:
            self._template_label.setText("模板检查失败")
            self._template_missing.setText(str(exc))
            return
        self._template_label.setText("模板就绪 %d/%d" % (status.ready, status.total))
        if status.missing:
            self._template_missing.setText("缺少：" + "、".join(status.missing))
        else:
            self._template_missing.setText("全部模板就绪")

    def _emit_changed(self):
        self.config_changed.emit()

    # ------------------------------------------------------------ 交互

    def _on_row_toggled(self, name: str, checked: bool):
        item = self.cfg.scripts.items.setdefault(name, {})
        item["enabled"] = bool(checked)
        row = self._rows.get(name)
        if row is not None:
            row.set_enabled_visual(checked)
        self._refresh_counts()
        self._emit_changed()

    def set_item_enabled(self, name: str, enabled: bool):
        """引擎侧自动关闭某脚本时同步界面开关（不回发 config_changed）。"""
        row = self._rows.get(name)
        if row is not None:
            row.switch.setChecked(bool(enabled), emit=False)
            row.set_enabled_visual(bool(enabled))
        self._refresh_counts()

    def _open_interval(self):
        dlg = IntervalDialog(self, self.cfg.loop.gap_minutes, self.cfg.loop.gap_seconds)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            minutes, seconds = dlg.value()
            self.cfg.loop.gap_minutes = minutes
            self.cfg.loop.gap_seconds = seconds
            self._refresh_interval_btn()
            self._emit_changed()

    def _open_params(self, name: str):
        item = self.cfg.scripts.items.get(name)
        if item is None:
            return
        dlg = ScriptParamDialog(self, name, item)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply()
            self._emit_changed()

    # ---- 同分支拖动

    def _branch_of(self, name: str):
        for branch, names in self._orders.items():
            if name in names:
                return branch
        return None

    def _show_drag_hint(self, text=None):
        if text:
            self._hint.setText(text)
            self._hint.setStyleSheet("color:%s; font-weight:600;" % THEME.primary_pressed)
        else:
            self._hint.setText(_HINT_TEXT)
            self._hint.setStyleSheet("")

    def _show_pill(self, name: str, row):
        pill = QLabel("⠿ " + name, self)
        pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        pill.setStyleSheet(
            "QLabel { background:%s; color:#FFFFFF; border-radius:12px; padding:4px 12px;"
            " font-size:12px; font-weight:700; }" % THEME.primary)
        pill.adjustSize()
        pos = row.mapTo(self, QPoint(0, 0))
        pill.move(pos.x() + 12, pos.y() + 4)
        pill.show()
        pill.raise_()
        self._pill = pill

    def _on_drag_begin(self, name: str):
        self._drag_name = name
        row = self._rows.get(name)
        if row is not None:
            row.set_placeholder_visual(True)
            self._show_pill(name, row)
        branch = self._branch_of(name)
        if branch is not None:
            self._show_drag_hint("正在拖动：%s（第 %d 位）→ 上下移动到目标位置，松手保存"
                                 % (name, self._orders[branch].index(name) + 1))

    def _on_drag_move(self, name: str, global_y: float, global_x: float = 0.0):
        if self._pill is not None:
            pos = self.mapFromGlobal(QPoint(int(global_x), int(global_y)))
            self._pill.move(pos.x() + 14, pos.y() - 12)
            self._pill.raise_()
        branch = self._branch_of(name)
        if branch is None:
            return
        order = self._orders[branch]
        current = order.index(name)
        centers = []
        for other in order:
            row = self._rows.get(other)
            if row is not None:
                centers.append(row.mapToGlobal(row.rect().center()).y())
        if not centers:
            return
        # 指针离开本分支范围（拖到另一分支）：不参与排序，直接忽略
        if global_y < centers[0] - 24 or global_y > centers[-1] + 24:
            self._show_drag_hint("正在拖动：%s → 拖到另一分支无效，请在本分支内拖动" % name)
            return
        new_index = 0
        for center_y in centers:
            if center_y < global_y:
                new_index += 1
        new_index = max(0, min(len(order) - 1, new_index))
        if new_index == current:
            return
        order.pop(current)
        order.insert(new_index, name)
        self._apply_order_visual(branch)
        self._show_drag_hint("正在拖动：%s → 第 %d 位，松手保存" % (name, new_index + 1))

    def _apply_order_visual(self, branch: str):
        lay = self._layouts[branch]
        for idx, other in enumerate(self._orders[branch]):
            row = self._rows.get(other)
            if row is None:
                continue
            lay.removeWidget(row)
            lay.insertWidget(idx, row)
            row.set_index(idx + 1)

    def _on_drag_end(self, _name: str):
        row = self._rows.get(_name)
        if row is not None:
            row.set_placeholder_visual(False)
        if self._pill is not None:
            self._pill.deleteLater()
            self._pill = None
        self._show_drag_hint(None)
        self._drag_name = ""
        main_order, gap_order = normalize_script_partition(
            self._orders["main"], self._orders["gap"])
        if (main_order == list(self.cfg.scripts.main_order)
                and gap_order == list(self.cfg.scripts.gap_order)):
            return
        self.cfg.scripts.main_order = list(main_order)
        self.cfg.scripts.gap_order = list(gap_order)
        self._emit_changed()

    # ------------------------------------------------------------ 最近识别 / 快照

    def add_recent(self, text: str):
        """新增一条「最近识别」（最多显示 3 条，最新在上）。"""
        stamp = time.strftime("%H:%M:%S")
        self._recent.insert(0, (stamp, text))
        self._recent = self._recent[:3]
        for idx, label in enumerate(self._recent_labels):
            if idx < len(self._recent):
                t, body = self._recent[idx]
                label.setText("%s  %s" % (t, clip_text(body, 44)))
                label.setStyleSheet("color:%s;" % THEME.text)
            else:
                label.setText(_RECENT_PLACEHOLDER)
                label.setStyleSheet("color:%s;" % THEME.text_faint)

    def clear_recent(self):
        """新开始清零（停止保留，由控制器决定是否调用）。"""
        self._recent = []
        for label in self._recent_labels:
            label.setText(_RECENT_PLACEHOLDER)
            label.setStyleSheet("color:%s;" % THEME.text_faint)

    def _set_banner(self, state: str, detail: str = ""):
        palette = {
            "running": (THEME.ok_soft, THEME.ok),
            "paused": (THEME.warn_soft, THEME.warn),
            "stopping": (THEME.warn_soft, THEME.warn),
            "error": (THEME.error_soft, THEME.error),
            "stopped": (THEME.idle_soft, THEME.idle),
        }
        bg, fg = palette.get(state, palette["stopped"])
        text = _STATE_TEXT.get(state, "已停止")
        if detail:
            text = "%s · %s" % (text, detail)
        self._banner.setText(text)
        self._banner.setStyleSheet(
            "QLabel { background:%s; color:%s; border-radius:12px; padding:4px 14px;"
            " font-size:12px; font-weight:600; }" % (bg, fg))

    def update_snapshot(self, snap, elapsed_seconds: float, state: str = "stopped"):
        """controller 每 ~400ms 调一次：state ∈ running/paused/stopping/stopped/error。"""
        # 横幅
        if state == "running":
            detail = snap.current_name or {
                "preparing": "准备中", "gap_wait": "空档等待中", "gap_scripts": "空档脚本执行中",
            }.get(snap.phase, "")
            self._set_banner("running", detail)
        elif state == "paused":
            self._set_banner("paused", snap.current_name or "")
        elif state == "stopping":
            self._set_banner("stopping")
        elif state == "error":
            self._set_banner("error", clip_text(snap.last_error, 36))
        else:
            self._set_banner("stopped")

        # 本次运行
        rounds = int(snap.rounds_completed or 0)
        if state in ("running", "paused") and snap.round_pending and snap.round_display:
            self._v_round.setText("已完成 %d 轮 · 正在第 %s 轮" % (rounds, snap.round_display))
        else:
            self._v_round.setText("已完成 %d 轮" % rounds)

        name = snap.current_name or "—"
        if snap.step_total:
            step = "%d/%d %s" % (snap.step_index, snap.step_total,
                                 clip_text(snap.step_label, 18) if snap.step_label else "")
            self._v_current.setText("%s · %s" % (name, step.strip()))
        else:
            self._v_current.setText(name)

        if state in ("running", "paused") and snap.phase in ("main", "gap_scripts", "gap_wait"):
            branch_label = "空档" if snap.phase.startswith("gap") else "本轮"
            if snap.round_total:
                self._v_progress.setText("%s %d/%d" % (branch_label, snap.round_done,
                                                       snap.round_total))
            else:
                self._v_progress.setText("—")
        elif state in ("running", "paused") and snap.phase == "preparing":
            self._v_progress.setText("准备中")
        else:
            self._v_progress.setText("—")

        if not (snap.obelisk_gap_enabled or snap.obelisk_main_enabled):
            self._v_obelisk.setText("未启用")
        elif snap.obelisk_ready_at <= 0:
            self._v_obelisk.setText("等待调度")
        else:
            remain = snap.obelisk_ready_at - time.monotonic()
            self._v_obelisk.setText("已就绪" if remain <= 0 else "约 %s 后" % fmt_mmss(remain))

        if state in ("running", "paused") and snap.phase.startswith("gap") and snap.gap_remaining > 0:
            self._v_gap.setText(fmt_mmss(snap.gap_remaining))
        elif state in ("running", "paused") and snap.phase.startswith("gap"):
            self._v_gap.setText("00:00")
        else:
            self._v_gap.setText("—")

        self._v_elapsed.setText(fmt_hms(elapsed_seconds))
        engine_text = _STATE_TEXT.get(state, "已停止")
        if snap.last_error and state in ("error", "stopped"):
            engine_text += " · " + clip_text(snap.last_error, 22)
        self._v_engine.setText(engine_text)
        serial = snap.adb_serial or getattr(self.cfg.engine, "adb_serial", "") or "—"
        self._v_adb.setText("ADB 模式 · %s" % serial)

    def set_game_json_busy(self, busy: bool):
        """同步顶栏「导出游戏 JSON」按钮状态。"""
        self._export_gj_btn.setEnabled(not busy)
        self._export_gj_btn.setText("导出 JSON 中…" if busy else "导出游戏 JSON")

    def on_shown(self):
        self._refresh_counts()
        self._refresh_templates()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._side.setVisible(self.width() >= _SIDE_MIN_W)