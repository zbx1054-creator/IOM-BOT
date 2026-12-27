# -*- coding: utf-8 -*-
"""AutoFarm 三页签参数编辑器：刷矿队列（含实时计算器预览） / 4 套无人机预设 / 完成后默认配置。"""

from __future__ import annotations

import copy

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox, QTabWidget,
    QVBoxLayout, QWidget,
)

from ...best_floor import list_ores, list_veins, recommend_for_target
from ...config import AUTOFARM_QUEUE_MAX, BOMB_NAMES, GAME_JSON_PATH
from ...game_json import (
    DRONE_SUIT_NAMES, VOID_SUIT_NAME, drone_slot_cap_from_stats,
    load_game_json_cache, parse_game_number,
)
from ..theme import THEME

_PRESET_META = (
    ("ore_void", "Ore · 带 Void 无人机", True),
    ("ore_no_void", "Ore · 不带 Void 无人机", False),
    ("vein_void", "Vein · 带 Void 无人机", True),
    ("vein_no_void", "Vein · 不带 Void 无人机", False),
)


class _ClickItemRow(QFrame):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("BombRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _DronePresetBox(QFrame):
    """单套无人机勾选盒（11 种 Suit，带/不带 Void 防呆，上限 5 个）。"""

    def __init__(self, title: str, selected: list[str], *,
                 void_mode: bool | None = None, parent=None):
        super().__init__(parent)
        self._void_mode = void_mode  # True=强制包含 Void, False=禁止 Void, None=不限
        self.setObjectName("Card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        head = QHBoxLayout()
        lbl = QLabel(title, self)
        lbl.setStyleSheet("font-weight:700; font-size:12px; color:%s;" % THEME.text)
        head.addWidget(lbl)
        head.addStretch(1)
        self._cnt = QLabel("0/5", self)
        self._cnt.setObjectName("Faint")
        head.addWidget(self._cnt)
        lay.addLayout(head)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        init_set = set(selected or [])
        if void_mode is True:
            init_set.add(VOID_SUIT_NAME)
        elif void_mode is False:
            init_set.discard(VOID_SUIT_NAME)

        self._boxes: dict[str, QCheckBox] = {}
        for idx, suit in enumerate(DRONE_SUIT_NAMES):
            short = suit.replace(" Suit", "")
            cb = QCheckBox(short, self)
            cb.setStyleSheet("font-size:12px;")
            cb.setChecked(suit in init_set)
            if suit == VOID_SUIT_NAME and void_mode is True:
                cb.setChecked(True)
                cb.setEnabled(False)
                cb.setToolTip("带 Void 配置必须包含 Void Suit")
            elif suit == VOID_SUIT_NAME and void_mode is False:
                cb.setChecked(False)
                cb.setEnabled(False)
                cb.setToolTip("不带 Void 配置不可选 Void Suit")
            else:
                cb.toggled.connect(lambda _c, s=suit: self._on_toggled(s))
            self._boxes[suit] = cb
            grid.addWidget(cb, idx // 2, idx % 2)
        lay.addLayout(grid)
        self._refresh_count()

    def _on_toggled(self, suit: str):
        chosen = self.selected()
        if len(chosen) > 5:
            cb = self._boxes[suit]
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.blockSignals(False)
        self._refresh_count()

    def _refresh_count(self):
        self._cnt.setText("已选 %d/5" % len(self.selected()))

    def selected(self) -> list[str]:
        return [s for s in DRONE_SUIT_NAMES if self._boxes[s].isChecked()]


class AutoFarmParamWidget(QWidget):
    """AutoFarm 三页签配置主控件。"""

    changed = Signal()
    ROW_STEP = 84

    def __init__(self, item_cfg: dict, parent=None):
        super().__init__(parent)
        self._cfg = copy.deepcopy(item_cfg or {})
        self._queue: list[dict] = list(self._cfg.get("queue") or [])
        self._rows: list[QFrame] = []
        self._drag_idx: int | None = None
        self._drag_y = 0.0

        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        self._stats = (rec.get("data") or {}).get("stats") if ok else None
        self._json_ver = rec.get("version") or "" if ok else ""

        try:
            self._ores = list_ores()
            self._veins = list_veins()
        except Exception:
            self._ores, self._veins = [], []

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        tabs = QTabWidget(self)
        tabs.setStyleSheet(
            "QTabWidget::pane { border:1px solid %s; border-radius:10px; background:%s; }"
            "QTabBar::tab { background:%s; color:%s; padding:6px 14px; border-radius:8px;"
            " margin-right:4px; font-weight:600; }"
            "QTabBar::tab:selected { background:%s; color:#FFFFFF; }"
            % (THEME.card_border, THEME.card, THEME.grey, THEME.text_dim, THEME.primary)
        )
        tabs.addTab(self._build_queue_tab(), "刷矿队列")
        tabs.addTab(self._build_drones_tab(), "无人机预设（4套）")
        tabs.addTab(self._build_finish_tab(), "完成后默认配置")
        root.addWidget(tabs, 1)

    # ------------------------------------------------------------ Tab 1: 刷矿队列

    def _build_queue_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        # 状态条
        if self._stats:
            st_txt = ("已载入游戏 JSON（%s · World %d · 当前第 %d 层），右栏可实时预览 V3.4.6 推荐结果。"
                      % (self._json_ver or "有效",
                         int(float(self._stats.get("worlds_unlocked", 1) or 1)),
                         int(float(self._stats.get("current_floor", 0) or 0))))
        else:
            st_txt = "尚未抓取到游戏 JSON：可点「导出游戏 JSON」按钮立即抓取，或配置队列后运行一轮自动同步。"
        st_lbl = QLabel(st_txt, page)
        st_lbl.setObjectName("Faint")
        st_lbl.setWordWrap(True)
        lay.addWidget(st_lbl)

        cols = QHBoxLayout()
        cols.setSpacing(10)

        # 左栏：两行筛选（分类/世界 + 全宽搜索）+ 候选列表
        left = QVBoxLayout()
        left.setSpacing(6)
        flt = QHBoxLayout()
        flt.setSpacing(6)
        self._kind_cb = QComboBox(page)
        self._kind_cb.addItem("全部", "all")
        self._kind_cb.addItem("Ore", "ore")
        self._kind_cb.addItem("Vein", "vein")
        self._kind_cb.currentIndexChanged.connect(self._populate_candidates)
        flt.addWidget(self._kind_cb, 1)

        self._world_cb = QComboBox(page)
        self._world_cb.addItem("全世界", 0)
        for w in (1, 2, 3, 4):
            self._world_cb.addItem("W%d" % w, w)
        self._world_cb.currentIndexChanged.connect(self._populate_candidates)
        flt.addWidget(self._world_cb, 1)
        left.addLayout(flt)

        self._search = QLineEdit(page)
        self._search.setPlaceholderText("搜索矿石 / 矿脉名称…")
        self._search.textChanged.connect(self._populate_candidates)
        left.addWidget(self._search)

        self._cand_scroll = QScrollArea(page)
        self._cand_scroll.setObjectName("BombScroll")
        self._cand_scroll.setWidgetResizable(True)
        self._cand_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cand_body = QWidget(self._cand_scroll)
        self._cand_lay = QVBoxLayout(cand_body)
        self._cand_lay.setContentsMargins(6, 6, 6, 6)
        self._cand_lay.setSpacing(4)
        self._cand_scroll.setWidget(cand_body)
        left.addWidget(self._cand_scroll, 1)
        cols.addLayout(left, 4)

        # 右栏：刷矿优先级队列
        right = QVBoxLayout()
        right.setSpacing(6)
        r_head = QHBoxLayout()
        r_title = QLabel("刷矿顺序（按住 ⠿ 拖动排序；目标支持 1e13 / 500m）", page)
        r_title.setObjectName("ColumnTitle")
        r_head.addWidget(r_title)
        r_head.addStretch(1)
        clr = QPushButton("清空", page)
        clr.setObjectName("ToolBtn")
        clr.setCursor(Qt.CursorShape.PointingHandCursor)
        clr.clicked.connect(self._clear_queue)
        r_head.addWidget(clr)
        right.addLayout(r_head)

        self._q_scroll = QScrollArea(page)
        self._q_scroll.setObjectName("BombScroll")
        self._q_scroll.setWidgetResizable(True)
        self._q_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        q_body = QWidget(self._q_scroll)
        self._q_lay = QVBoxLayout(q_body)
        self._q_lay.setContentsMargins(6, 6, 6, 6)
        self._q_lay.setSpacing(6)
        self._empty_lbl = QLabel("队列为空：点左侧矿石 / 矿脉即可加入", q_body)
        self._empty_lbl.setObjectName("Faint")
        self._empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._q_lay.addWidget(self._empty_lbl)
        self._q_lay.addStretch(1)
        self._q_scroll.setWidget(q_body)
        right.addWidget(self._q_scroll, 1)
        cols.addLayout(right, 7)
        lay.addLayout(cols, 1)

        # 底部计算器选项
        opt_row = QHBoxLayout()
        opt_row.setSpacing(10)
        self._show_w4 = QCheckBox("W1–W3 显示 W4 楼层", page)
        self._show_w4.setChecked(bool(self._cfg.get("show_w4_for_w1_w3", False)))
        self._show_w4.toggled.connect(self._refresh_all_previews)
        opt_row.addWidget(self._show_w4)

        opt_row.addStretch(1)
        opt_row.addWidget(QLabel("Veinmorpher 转矿脉%", page))
        self._morph_spin = QDoubleSpinBox(page)
        self._morph_spin.setRange(0.0, 100.0)
        self._morph_spin.setDecimals(2)
        self._morph_spin.setSingleStep(0.5)
        self._morph_spin.setFixedWidth(74)
        self._morph_spin.setValue(round(float(self._cfg.get("vein_morph_chance", 0.0) or 0.0) * 100.0, 2))
        self._morph_spin.valueChanged.connect(self._refresh_all_previews)
        opt_row.addWidget(self._morph_spin)

        opt_row.addWidget(QLabel("转黄金矿脉%", page))
        self._gold_spin = QDoubleSpinBox(page)
        self._gold_spin.setRange(0.0, 100.0)
        self._gold_spin.setDecimals(2)
        self._gold_spin.setSingleStep(0.5)
        self._gold_spin.setFixedWidth(74)
        self._gold_spin.setValue(round(float(self._cfg.get("vein_golden_chance", 0.0) or 0.0) * 100.0, 2))
        self._gold_spin.valueChanged.connect(self._refresh_all_previews)
        opt_row.addWidget(self._gold_spin)
        lay.addLayout(opt_row)

        self._contract_farm = QCheckBox("刷矿前自动切换为刷矿合约（预留，待合约模块接入后生效）", page)
        self._contract_farm.setChecked(bool(self._cfg.get("switch_contract_before_farm", False)))
        lay.addWidget(self._contract_farm)

        self._populate_candidates()
        for entry in self._queue:
            self._append_queue_row(entry)
        self._relayout_queue()
        return page

    def _populate_candidates(self):
        while self._cand_lay.count():
            it = self._cand_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        want_kind = self._kind_cb.currentData()
        want_world = int(self._world_cb.currentData() or 0)
        kw = self._search.text().strip().lower()

        items = []
        if want_kind in ("all", "ore"):
            for o in self._ores:
                items.append(("ore", o["world"], o["name"]))
        if want_kind in ("all", "vein"):
            for v in self._veins:
                items.append(("vein", v["world"], v["name"]))

        for kind, world, name in items:
            if want_world and world != want_world:
                continue
            if kw and kw not in name.lower():
                continue
            row = _ClickItemRow(self._cand_scroll.widget())
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 0, 8, 0)
            rl.setSpacing(6)
            tag = QLabel("W%d %s" % (world, "矿脉" if kind == "vein" else "矿"), row)
            tag.setStyleSheet(
                "background:%s; color:%s; border-radius:5px; padding:1px 5px; font-size:10px; font-weight:600;"
                % (("#EDE7F6", "#6A3EC1") if kind == "vein" else ("#E3F5E9", "#1E7E4C")))
            tag.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            rl.addWidget(tag)
            lbl = QLabel(name, row)
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            rl.addWidget(lbl, 1)
            plus = QLabel("＋", row)
            plus.setObjectName("BombPlus")
            plus.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            rl.addWidget(plus)
            row.clicked.connect(lambda k=kind, n=name: self._add_queue_item(k, n))
            self._cand_lay.addWidget(row)
        self._cand_lay.addStretch(1)

    def _preview_text(self, kind: str, name: str) -> str:
        if not self._stats:
            return "等待游戏 JSON 缓存以预览最佳楼层"
        rec = recommend_for_target(
            self._stats, kind, name,
            show_w4=self._show_w4.isChecked(),
            morph_chance=self._morph_spin.value() / 100.0,
            golden_chance=self._gold_spin.value() / 100.0,
        )
        if not rec.unlocked or rec.best_floor is None:
            return "⚠ %s" % (rec.warning or "未解锁")
        bomb_short = rec.recommended_bomb.replace(" (G)", "")
        txt = "最佳：第 %d 层 · %s · %s" % (
            rec.best_floor,
            "带 Void" if rec.use_void else "不带 Void",
            bomb_short,
        )
        if rec.warning:
            txt += "（%s）" % rec.warning
        return txt

    def _make_queue_row(self, entry: dict) -> QFrame:
        row = QFrame(self._q_scroll.widget())
        row.setObjectName("BombRow")
        row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row.setFixedHeight(78)
        outer = QVBoxLayout(row)
        outer.setContentsMargins(8, 5, 8, 5)
        outer.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        handle = QLabel("⠿", row)
        handle.setObjectName("BombHandle")
        handle.setFixedWidth(18)
        handle.setCursor(Qt.CursorShape.SizeVerCursor)
        handle.installEventFilter(self)
        top.addWidget(handle)

        title = QLabel("", row)
        title.setStyleSheet("font-weight:700; font-size:12px;")
        top.addWidget(title, 1)

        minus = QPushButton("−", row)
        minus.setObjectName("BombMinusBtn")
        minus.setFixedSize(24, 24)
        minus.setCursor(Qt.CursorShape.PointingHandCursor)
        top.addWidget(minus)
        outer.addLayout(top)

        mid = QHBoxLayout()
        mid.setContentsMargins(24, 0, 0, 0)
        mid.setSpacing(8)
        t_lbl = QLabel("目标", row)
        t_lbl.setObjectName("Faint")
        mid.addWidget(t_lbl)
        target_edit = QLineEdit(str(entry.get("target") or ""), row)
        target_edit.setPlaceholderText("如 1e13 / 500m")
        target_edit.setFixedWidth(130)
        target_edit.setStyleSheet("font-size:12px; padding:2px 6px;")
        mid.addWidget(target_edit)

        m_lbl = QLabel("最长", row)
        m_lbl.setObjectName("Faint")
        mid.addWidget(m_lbl)
        min_spin = QSpinBox(row)
        min_spin.setRange(0, 10080)
        min_spin.setSuffix(" 分")
        min_spin.setSpecialValueText("不限时")
        min_spin.setFixedWidth(84)
        min_spin.setToolTip("单矿最长挂矿时间（0 = 不限时，只看目标数量）")
        min_spin.setValue(max(0, int(entry.get("max_minutes", 0) or 0)))
        mid.addWidget(min_spin)
        mid.addStretch(1)
        outer.addLayout(mid)

        preview = QLabel(self._preview_text(entry["kind"], entry["name"]), row)
        preview.setObjectName("Faint")
        preview.setContentsMargins(24, 0, 0, 0)
        outer.addWidget(preview)

        def _sync_entry():
            txt = target_edit.text().strip()
            entry["target"] = txt
            entry["max_minutes"] = int(min_spin.value())
            if txt and parse_game_number(txt) is None:
                target_edit.setStyleSheet("font-size:12px; padding:2px 6px; border:1px solid %s;" % THEME.error)
            else:
                target_edit.setStyleSheet("font-size:12px; padding:2px 6px;")

        target_edit.textChanged.connect(_sync_entry)
        min_spin.valueChanged.connect(_sync_entry)
        minus.clicked.connect(lambda _c=False, w=row: self._remove_queue_row(w))

        row._handle = handle
        row._title = title
        row._preview = preview
        row._entry = entry
        return row

    def _append_queue_row(self, entry: dict):
        row = self._make_queue_row(entry)
        self._rows.append(row)
        self._q_lay.insertWidget(len(self._rows) - 1, row)

    def _add_queue_item(self, kind: str, name: str):
        if len(self._queue) >= AUTOFARM_QUEUE_MAX:
            return
        entry = {"kind": kind, "name": name, "target": "", "max_minutes": 0}
        self._queue.append(entry)
        self._append_queue_row(entry)
        self._relayout_queue()

    def _remove_queue_row(self, row: QFrame):
        if row not in self._rows:
            return
        idx = self._rows.index(row)
        self._rows.pop(idx)
        self._queue.pop(idx)
        self._q_lay.removeWidget(row)
        row.deleteLater()
        self._relayout_queue()

    def _clear_queue(self):
        for row in self._rows:
            self._q_lay.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        self._queue.clear()
        self._relayout_queue()

    def _relayout_queue(self):
        for i, row in enumerate(self._rows):
            self._q_lay.insertWidget(i, row)
            e = row._entry
            kind_cn = "矿脉" if e["kind"] == "vein" else "矿石"
            row._title.setText("%d. [%s] %s" % (i + 1, kind_cn, e["name"]))
        self._empty_lbl.setVisible(not self._rows)
        self.changed.emit()

    def _refresh_all_previews(self):
        for row in self._rows:
            e = row._entry
            row._preview.setText(self._preview_text(e["kind"], e["name"]))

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
                    self._relayout_queue()
                self._drag_y = gy
            return True
        elif et == QEvent.Type.MouseButtonRelease:
            self._drag_idx = None
            return False
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------ Tab 2: 4 套无人机预设

    def _build_drones_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        cap = drone_slot_cap_from_stats(self._stats) if self._stats else 5
        tip = QLabel(
            "按计算器结果自动选择对应一套配置（运行时按账号当前槽位上限 %d 个与已拥有套装自动过滤，仅与当前装备不一致时才进无人机页差量切换）。"
            % cap, page)
        tip.setObjectName("Faint")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        grid = QGridLayout()
        grid.setSpacing(8)
        presets = self._cfg.get("drone_presets") or {}
        self._preset_boxes: dict[str, _DronePresetBox] = {}
        for idx, (key, title, void_mode) in enumerate(_PRESET_META):
            box = _DronePresetBox(title, list(presets.get(key) or []),
                                  void_mode=void_mode, parent=page)
            self._preset_boxes[key] = box
            grid.addWidget(box, idx // 2, idx % 2)
        lay.addLayout(grid, 1)
        return page

    # ------------------------------------------------------------ Tab 3: 完成后默认配置

    def _build_finish_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        fin = self._cfg.get("finish_default") or {}
        self._fin_enabled = QCheckBox("队列全部刷完后，自动切回下方日常默认配置并关闭 AutoFarm 开关", page)
        self._fin_enabled.setChecked(bool(fin.get("enabled", True)))
        lay.addWidget(self._fin_enabled)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("默认挂机楼层（1–132）", page))
        row1.addStretch(1)
        self._fin_floor = QSpinBox(page)
        self._fin_floor.setRange(1, 132)
        self._fin_floor.setValue(max(1, min(132, int(fin.get("floor", 1) or 1))))
        row1.addWidget(self._fin_floor)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("默认游戏内 Auto-Bomb", page))
        row2.addStretch(1)
        self._fin_bomb = QComboBox(page)
        for bname in BOMB_NAMES:
            self._fin_bomb.addItem(bname, bname)
        idx = self._fin_bomb.findData(fin.get("auto_bomb") or "Bomb Of Plenty (G)")
        self._fin_bomb.setCurrentIndex(idx if idx >= 0 else 0)
        row2.addWidget(self._fin_bomb)
        lay.addLayout(row2)

        self._fin_drones = _DronePresetBox(
            "默认日常无人机组合（留空则保持当前不换）",
            list(fin.get("drones") or []),
            void_mode=None, parent=page,
        )
        lay.addWidget(self._fin_drones)
        lay.addStretch(1)
        return page

    # ------------------------------------------------------------ 导出配置

    def to_config_updates(self) -> dict:
        return {
            "queue": copy.deepcopy(self._queue),
            "show_w4_for_w1_w3": bool(self._show_w4.isChecked()),
            "vein_morph_chance": round(float(self._morph_spin.value()) / 100.0, 4),
            "vein_golden_chance": round(float(self._gold_spin.value()) / 100.0, 4),
            "switch_contract_before_farm": bool(self._contract_farm.isChecked()),
            "drone_presets": {
                key: box.selected() for key, box in self._preset_boxes.items()
            },
            "finish_default": {
                "enabled": bool(self._fin_enabled.isChecked()),
                "floor": int(self._fin_floor.value()),
                "drones": self._fin_drones.selected(),
                "auto_bomb": str(self._fin_bomb.currentData() or "Bomb Of Plenty (G)"),
            },
        }
