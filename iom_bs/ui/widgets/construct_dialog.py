# -*- coding: utf-8 -*-
"""Construct 自动建造雕像参数面板：目标阶段/数量、耗时上限、当前进度与 Wiki 成本预览。"""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from ...config import (
    CONSTRUCT_WIKI_REFRESH_MAX_HOURS, CONSTRUCT_WIKI_REFRESH_MIN_HOURS,
    GAME_JSON_PATH, STATUE_STAGE_LABELS, STATUE_STAGES,
)
from ...game_json import load_game_json_cache
from ...statues import (
    estimate_step_full_hours, load_statue_costs, plan_remaining_steps,
    refresh_wiki_statue_costs,
)
from ..theme import THEME


class ConstructParamWidget(QWidget):
    """内嵌在 ScriptParamDialog 中的自动建造雕像配置表单与实时预览卡片。"""

    _wiki_refreshed = Signal(bool, str)

    def __init__(self, item_cfg: dict, parent=None):
        super().__init__(parent)
        self._item = dict(item_cfg or {})
        self._refreshing = False
        self._wiki_refreshed.connect(self._on_wiki_refreshed)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        hint = QLabel(
            "自动读取游戏 JSON 雕像进度，按 Wiki 成本核对资源：够则自动建造，缺矿自动联动刷矿（BoP 自动 Craft All），"
            "仅缺钻石或 W4 星星时记忆需求并按累计量预刷后续雕像矿物。",
            self,
        )
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        # ---- 1) 目标与保护参数
        form_card = self._make_card()
        fl = QVBoxLayout(form_card)
        fl.setContentsMargins(14, 12, 14, 12)
        fl.setSpacing(10)

        row_stage = QHBoxLayout()
        row_stage.addWidget(QLabel("目标阶段", form_card))
        row_stage.addStretch(1)
        self._stage = QComboBox(form_card)
        self._stage.setMinimumWidth(200)
        for st in STATUE_STAGES:
            self._stage.addItem(STATUE_STAGE_LABELS.get(st, st), st)
        cur_stage = str(self._item.get("target_stage") or "normal")
        idx = self._stage.findData(cur_stage)
        self._stage.setCurrentIndex(idx if idx >= 0 else 0)
        self._stage.currentIndexChanged.connect(self._refresh_preview)
        row_stage.addWidget(self._stage)
        fl.addLayout(row_stage)

        row_cnt = QHBoxLayout()
        row_cnt.addWidget(QLabel("目标完成数量（x / 9）", form_card))
        row_cnt.addStretch(1)
        self._count = QSpinBox(form_card)
        self._count.setRange(1, 9)
        self._count.setSuffix(" / 9 座")
        self._count.setValue(max(1, min(9, int(self._item.get("target_count", 9) or 9))))
        self._count.valueChanged.connect(self._refresh_preview)
        row_cnt.addWidget(self._count)
        fl.addLayout(row_cnt)

        row_hours = QHBoxLayout()
        row_hours.addWidget(QLabel("单座雕像最长预计耗时上限", form_card))
        row_hours.addStretch(1)
        self._max_hours = QDoubleSpinBox(form_card)
        self._max_hours.setRange(0.0, 999.0)
        self._max_hours.setDecimals(1)
        self._max_hours.setSingleStep(1.0)
        self._max_hours.setSuffix(" 小时（0=不限）")
        self._max_hours.setMinimumWidth(180)
        self._max_hours.setValue(max(0.0, float(self._item.get("max_hours", 0.0) or 0.0)))
        self._max_hours.valueChanged.connect(self._refresh_preview)
        row_hours.addWidget(self._max_hours)
        fl.addLayout(row_hours)

        row_wiki_h = QHBoxLayout()
        row_wiki_h.addWidget(QLabel("Wiki 成本表自动刷新周期", form_card))
        row_wiki_h.addStretch(1)
        self._wiki_hours = QSpinBox(form_card)
        self._wiki_hours.setRange(CONSTRUCT_WIKI_REFRESH_MIN_HOURS, CONSTRUCT_WIKI_REFRESH_MAX_HOURS)
        self._wiki_hours.setSuffix(" 小时")
        self._wiki_hours.setValue(
            max(CONSTRUCT_WIKI_REFRESH_MIN_HOURS,
                min(CONSTRUCT_WIKI_REFRESH_MAX_HOURS,
                    int(self._item.get("wiki_refresh_hours", 24) or 24)))
        )
        row_wiki_h.addWidget(self._wiki_hours)
        fl.addLayout(row_wiki_h)

        row_batch = QHBoxLayout()
        row_batch.addWidget(QLabel("同模式批量预刷雕像数（减少挖矿↔观星/合约切换）", form_card))
        row_batch.addStretch(1)
        self._batch_n = QSpinBox(form_card)
        self._batch_n.setRange(1, 9)
        self._batch_n.setSuffix(" 座（1=逐座）")
        self._batch_n.setValue(max(1, min(9, int(self._item.get("batch_mode_statues", 1) or 1))))
        row_batch.addWidget(self._batch_n)
        fl.addLayout(row_batch)

        self._contract_mode = QCheckBox("挖矿 / 观星模式切换前自动更换合约（预留，待合约模块接入）", form_card)
        self._contract_mode.setChecked(bool(self._item.get("switch_contract_on_mode_change", False)))
        fl.addWidget(self._contract_mode)

        root.addWidget(form_card)

        # ---- 2) 当前进度与下一座雕像预览卡片
        prev_card = self._make_card()
        pl = QVBoxLayout(prev_card)
        pl.setContentsMargins(14, 12, 14, 12)
        pl.setSpacing(6)

        hdr = QHBoxLayout()
        title = QLabel("当前进度与下一座雕像预览", prev_card)
        title.setObjectName("ColumnTitle")
        hdr.addWidget(title)
        hdr.addStretch(1)
        self._refresh_btn = QPushButton("刷新 Wiki 成本表", prev_card)
        self._refresh_btn.setObjectName("GhostBtn")
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.clicked.connect(self._start_wiki_refresh)
        hdr.addWidget(self._refresh_btn)
        pl.addLayout(hdr)

        self._prog_label = QLabel("", prev_card)
        self._prog_label.setWordWrap(True)
        pl.addWidget(self._prog_label)

        self._next_label = QLabel("", prev_card)
        self._next_label.setWordWrap(True)
        self._next_label.setStyleSheet("line-height: 145%;")
        pl.addWidget(self._next_label)

        self._warn_label = QLabel("", prev_card)
        self._warn_label.setStyleSheet("color: %s; font-size: 12px;" % THEME.warn)
        self._warn_label.setWordWrap(True)
        pl.addWidget(self._warn_label)

        self._wiki_meta = QLabel("", prev_card)
        self._wiki_meta.setObjectName("Faint")
        self._wiki_meta.setWordWrap(True)
        pl.addWidget(self._wiki_meta)

        root.addWidget(prev_card)
        self._refresh_preview()

    def _make_card(self) -> QFrame:
        card = QFrame(self)
        card.setObjectName("ConstructCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setStyleSheet(
            "QFrame#ConstructCard { background: %s; border: 1px solid %s; border-radius: 10px; }"
            % (THEME.card, THEME.card_border)
        )
        return card

    def _refresh_preview(self):
        costs, src = load_statue_costs()
        fetched_at = float(costs.get("fetched_at") or 0.0)
        if src == "cache" and fetched_at > 0:
            ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(fetched_at))
            self._wiki_meta.setText("成本表来源：Wiki 在线缓存（更新于 %s）" % ts)
        elif src == "baseline":
            self._wiki_meta.setText("成本表来源：内置 Wiki 基线（72 步），点击右上按钮可在线同步最新 Wiki")
        else:
            self._wiki_meta.setText("成本表状态：未找到可用数据文件")

        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        if not ok or not isinstance((rec.get("data") or {}).get("stats"), dict):
            self._prog_label.setText("尚未导出游戏 JSON 缓存：请先点「导出游戏 JSON」按钮（脚本配置页顶栏或设置页）或运行一轮脚本。")
            self._next_label.setText("")
            self._warn_label.setText("")
            return

        stats = rec["data"]["stats"]
        stage = str(self._stage.currentData() or "normal")
        count = int(self._count.value())
        prog, steps, warn = plan_remaining_steps(stats, stage, count, costs)

        self._prog_label.setText(
            "当前活跃组：%s  ｜  建造 %d/9 · 镀金 %d/9 · 白金化 %d/9"
            % (prog.label, prog.normal_done, prog.gilded_done, prog.platinized_done)
        )

        if not steps:
            self._next_label.setText("当前进度已达到或超过所选目标（剩余 0 步）。")
            self._warn_label.setText(warn)
            return

        s0 = steps[0]
        parts = []
        if s0.bars:
            parts.append("矿锭：" + "、".join("%s %s" % (nm, raw) for nm, _a, raw in s0.bars))
        if s0.veins:
            parts.append("矿脉：" + "、".join("%s %s" % (nm, raw) for nm, _a, raw in s0.veins))
        if s0.stars:
            parts.append("星星：" + "、".join("%s %s" % (nm, raw) for nm, _a, raw in s0.stars))
        parts.append("钻石：%d" % s0.gems)

        est_h, est_w = estimate_step_full_hours(stats, s0)
        est_txt = ("%.1f 小时" % est_h) if est_h >= 0.1 else "< 0.1 小时"
        self._next_label.setText(
            "下一座：%s（距目标共 %d 步，零库存满刷预计约 %s）\n%s"
            % (s0.label, len(steps), est_txt, "\n".join(parts))
        )

        warns = [w for w in (warn,) if w]
        max_h = float(self._max_hours.value())
        if max_h > 0 and est_h > max_h:
            warns.append("提示：下一座满额耗时 %.1fh 超过当前上限 %.1fh（运行期将按实际缺口复算）"
                         % (est_h, max_h))
        if est_w:
            warns.extend(est_w[:1])
        self._warn_label.setText("；".join(warns))

    def _start_wiki_refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        self._refresh_btn.setEnabled(False)
        self._refresh_btn.setText("正在拉取 Wiki…")

        def _worker():
            try:
                refresh_wiki_statue_costs()
                self._wiki_refreshed.emit(True, "已成功从 Wiki 更新最新雕像成本表")
            except Exception as exc:
                self._wiki_refreshed.emit(False, "刷新失败（已沿用本地数据）：%s" % exc)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_wiki_refreshed(self, ok: bool, msg: str):
        self._refreshing = False
        self._refresh_btn.setEnabled(True)
        self._refresh_btn.setText("刷新 Wiki 成本表")
        self._refresh_preview()
        if msg:
            self._wiki_meta.setText(msg)

    def to_config_updates(self) -> dict:
        return {
            "target_stage": str(self._stage.currentData() or "normal"),
            "target_count": int(self._count.value()),
            "max_hours": round(float(self._max_hours.value()), 2),
            "wiki_refresh_hours": int(self._wiki_hours.value()),
            "batch_mode_statues": int(self._batch_n.value()),
            "switch_contract_on_mode_change": bool(self._contract_mode.isChecked()),
        }
