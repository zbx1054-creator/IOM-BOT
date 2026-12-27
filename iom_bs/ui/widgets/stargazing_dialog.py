# -*- coding: utf-8 -*-
"""Stargazing 自动观星五页签参数面板：刷星星 / 无人机与炸弹 / 普通升级 / 超新星升级 / 黑洞（预留）。"""

from __future__ import annotations

import copy
import threading
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QScrollArea, QSpinBox, QStackedWidget, QTabWidget, QVBoxLayout,
    QWidget,
)

from ...config import (
    BOMB_NAMES, GAME_JSON_PATH, STARGAZING_QUEUE_MAX,
    STARGAZING_WIKI_REFRESH_MAX_HOURS, STARGAZING_WIKI_REFRESH_MIN_HOURS,
)
from ...game_json import format_game_number, load_game_json_cache
from ...stargazing import (
    REGULAR_UPGRADE_NAMES, SUPER_STAR_UPGRADE_NAMES, eval_cost_table_level,
    load_stargazing_data, read_stargazing_progress, refresh_wiki_stargazing_data,
    regular_upgrade_cap, star_entry_by_name, star_total_cost,
    super_star_upgrade_unlocked,
)
from ...statues import STAR_NAMES
from ..theme import THEME
from .autofarm_dialog import _DronePresetBox


def _make_card(parent) -> QFrame:
    card = QFrame(parent)
    card.setObjectName("SgCard")
    card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    card.setStyleSheet(
        "QFrame#SgCard { background: %s; border: 1px solid %s; border-radius: 10px; }"
        % (THEME.card, THEME.card_border)
    )
    return card


class _UpgradeModeTab(QWidget):
    """通用升级配置子页（供「普通升级」与「超新星升级」复用）：支持队列指定 & 便宜优先升满双模式。"""

    def __init__(self, *, title_desc: str, entries: list[dict],
                 cfg: dict, cur_levels: tuple[int, ...], cap_fn,
                 show_farm_vein: bool = False, parent=None):
        super().__init__(parent)
        self._entries = entries
        self._by_name = {e["name"]: e for e in entries}
        self._cur_levels = cur_levels
        self._cap_fn = cap_fn
        self._queue: list[dict] = copy.deepcopy(cfg.get("queue") or [])
        self._cheapest_checks: dict[str, QCheckBox] = {}
        self._q_rows: list[QFrame] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # 顶栏开关与模式单选
        top = QHBoxLayout()
        top.setSpacing(12)
        self._enabled = QCheckBox("启用本页自动升级", self)
        self._enabled.setChecked(bool(cfg.get("enabled", False)))
        top.addWidget(self._enabled)

        if show_farm_vein:
            self._farm_vein = QCheckBox("缺矿脉时自动联动刷取 Vein", self)
            self._farm_vein.setChecked(bool(cfg.get("farm_missing_vein", False)))
            self._farm_vein.setToolTip("关闭时仅检查当前矿车库存够就买；勾上后普通升级缺 Vein 时可自动切层刷矿脉")
            top.addWidget(self._farm_vein)
        else:
            self._farm_vein = None

        top.addStretch(1)
        self._rb_queue = QRadioButton("按队列指定升级", self)
        self._rb_cheap = QRadioButton("勾选从便宜开始升满", self)
        mode = str(cfg.get("mode") or "queue")
        self._rb_cheap.setChecked(mode == "cheapest")
        self._rb_queue.setChecked(mode != "cheapest")
        self._rb_queue.toggled.connect(self._sync_stack)
        top.addWidget(self._rb_queue)
        top.addWidget(self._rb_cheap)
        root.addLayout(top)

        hint = QLabel(title_desc, self)
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self._stack = QStackedWidget(self)
        self._stack.addWidget(self._build_queue_pane())
        self._stack.addWidget(self._build_cheapest_pane(set(cfg.get("cheapest_list") or [])))
        root.addWidget(self._stack, 1)
        self._sync_stack()

    def _sync_stack(self):
        self._stack.setCurrentIndex(1 if self._rb_cheap.isChecked() else 0)

    def _entry_summary(self, entry: dict) -> str:
        idx = int(entry["index"])
        cur = self._cur_levels[idx] if idx < len(self._cur_levels) else 0
        cap = int(self._cap_fn(idx, entry))
        max_lv = int(entry.get("max_level", 1) or 1)
        if cap == 0:
            return "Lv %d/%d（未解锁）" % (cur, max_lv)
        if cur >= cap:
            return "Lv %d/%d（已满）" % (cur, cap)
        res = eval_cost_table_level(entry, cur + 1)
        if res is None:
            return "Lv %d/%d" % (cur, cap)
        return "Lv %d/%d · %s %s" % (cur, cap, format_game_number(res[1]), res[0])

    def _build_queue_pane(self) -> QWidget:
        pane = QWidget(self)
        cols = QHBoxLayout(pane)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(10)

        # 左栏：所有升级项点击加入
        left_scroll = QScrollArea(pane)
        left_scroll.setObjectName("BombScroll")
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lb = QWidget(left_scroll)
        ll = QVBoxLayout(lb)
        ll.setContentsMargins(6, 6, 6, 6)
        ll.setSpacing(4)
        for entry in self._entries:
            nm = entry["name"]
            btn = QPushButton("＋  %s  (%s)" % (nm, self._entry_summary(entry)), lb)
            btn.setObjectName("ToolBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("text-align: left; padding: 5px 8px;")
            btn.clicked.connect(lambda _c=False, n=nm: self._add_queue_item(n))
            ll.addWidget(btn)
        ll.addStretch(1)
        left_scroll.setWidget(lb)
        cols.addWidget(left_scroll, 6)

        # 右栏：已选升级队列
        right = QVBoxLayout()
        right.setSpacing(6)
        rh = QHBoxLayout()
        rt = QLabel("升级顺序与目标等级", pane)
        rt.setObjectName("ColumnTitle")
        rh.addWidget(rt)
        rh.addStretch(1)
        clr = QPushButton("清空", pane)
        clr.setObjectName("ToolBtn")
        clr.setCursor(Qt.CursorShape.PointingHandCursor)
        clr.clicked.connect(self._clear_queue)
        rh.addWidget(clr)
        right.addLayout(rh)

        q_scroll = QScrollArea(pane)
        q_scroll.setObjectName("BombScroll")
        q_scroll.setWidgetResizable(True)
        q_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        qb = QWidget(q_scroll)
        self._q_lay = QVBoxLayout(qb)
        self._q_lay.setContentsMargins(6, 6, 6, 6)
        self._q_lay.setSpacing(6)
        self._q_empty = QLabel("队列为空：点击左侧升级项加入", qb)
        self._q_empty.setObjectName("Faint")
        self._q_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._q_lay.addWidget(self._q_empty)
        self._q_lay.addStretch(1)
        q_scroll.setWidget(qb)
        right.addWidget(q_scroll, 1)
        cols.addLayout(right, 6)

        self._rebuild_queue_rows()
        return pane

    def _add_queue_item(self, name: str):
        if len(self._queue) >= STARGAZING_QUEUE_MAX:
            return
        entry = self._by_name.get(name) or {}
        max_lv = int(entry.get("max_level", 1) or 1)
        self._queue.append({"name": name, "target_level": max_lv})
        self._rebuild_queue_rows()

    def _clear_queue(self):
        self._queue.clear()
        self._rebuild_queue_rows()

    def _rebuild_queue_rows(self):
        for r in self._q_rows:
            self._q_lay.removeWidget(r)
            r.deleteLater()
        self._q_rows.clear()
        self._q_empty.setVisible(not self._queue)

        for idx, item in enumerate(self._queue):
            nm = item["name"]
            entry = self._by_name.get(nm) or {}
            max_lv = int(entry.get("max_level", 200) or 200)
            row = QFrame(self._q_lay.parentWidget())
            row.setObjectName("BombRow")
            row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 5, 8, 5)
            rl.setSpacing(6)

            lbl = QLabel("%d. %s" % (idx + 1, nm), row)
            lbl.setStyleSheet("font-weight:600;")
            rl.addWidget(lbl, 1)

            rl.addWidget(QLabel("升至", row))
            sp = QSpinBox(row)
            sp.setRange(1, max(1, max_lv))
            sp.setSuffix(" 级")
            sp.setValue(max(1, min(max_lv, int(item.get("target_level", max_lv) or max_lv))))
            sp.valueChanged.connect(lambda v, i=idx: self._set_q_lvl(i, v))
            rl.addWidget(sp)

            up = QPushButton("↑", row)
            up.setObjectName("ToolBtn")
            up.setStyleSheet("padding:0; min-width:0;")
            up.setFixedSize(26, 26)
            up.setEnabled(idx > 0)
            up.clicked.connect(lambda _c=False, i=idx: self._move_q(i, -1))
            rl.addWidget(up)

            dn = QPushButton("↓", row)
            dn.setObjectName("ToolBtn")
            dn.setStyleSheet("padding:0; min-width:0;")
            dn.setFixedSize(26, 26)
            dn.setEnabled(idx < len(self._queue) - 1)
            dn.clicked.connect(lambda _c=False, i=idx: self._move_q(i, 1))
            rl.addWidget(dn)

            rm = QPushButton("−", row)
            rm.setObjectName("BombMinusBtn")
            rm.setFixedSize(24, 24)
            rm.clicked.connect(lambda _c=False, i=idx: self._del_q(i))
            rl.addWidget(rm)

            self._q_rows.append(row)
            self._q_lay.insertWidget(idx, row)

    def _set_q_lvl(self, idx: int, val: int):
        if 0 <= idx < len(self._queue):
            self._queue[idx]["target_level"] = int(val)

    def _move_q(self, idx: int, delta: int):
        ni = idx + delta
        if 0 <= idx < len(self._queue) and 0 <= ni < len(self._queue):
            self._queue[idx], self._queue[ni] = self._queue[ni], self._queue[idx]
            self._rebuild_queue_rows()

    def _del_q(self, idx: int):
        if 0 <= idx < len(self._queue):
            self._queue.pop(idx)
            self._rebuild_queue_rows()

    def _build_cheapest_pane(self, selected: set[str]) -> QWidget:
        pane = QWidget(self)
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("勾选参与「便宜优先升满」的升级项：", pane))
        bar.addStretch(1)
        b_all = QPushButton("全选", pane)
        b_all.setObjectName("ToolBtn")
        b_all.clicked.connect(lambda: self._set_all_cheap(True))
        bar.addWidget(b_all)
        b_none = QPushButton("全不选", pane)
        b_none.setObjectName("ToolBtn")
        b_none.clicked.connect(lambda: self._set_all_cheap(False))
        bar.addWidget(b_none)
        lay.addLayout(bar)

        scroll = QScrollArea(pane)
        scroll.setObjectName("BombScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(scroll)
        bl = QVBoxLayout(body)
        bl.setContentsMargins(8, 8, 8, 8)
        bl.setSpacing(6)
        for entry in self._entries:
            nm = entry["name"]
            cb = QCheckBox("%s  （%s）" % (nm, self._entry_summary(entry)), body)
            cb.setChecked(nm in selected)
            self._cheapest_checks[nm] = cb
            bl.addWidget(cb)
        bl.addStretch(1)
        scroll.setWidget(body)
        lay.addWidget(scroll, 1)
        return pane

    def _set_all_cheap(self, val: bool):
        for cb in self._cheapest_checks.values():
            cb.setChecked(val)

    def to_dict(self) -> dict:
        out = {
            "enabled": bool(self._enabled.isChecked()),
            "mode": "cheapest" if self._rb_cheap.isChecked() else "queue",
            "queue": copy.deepcopy(self._queue),
            "cheapest_list": [nm for nm, cb in self._cheapest_checks.items() if cb.isChecked()],
        }
        if self._farm_vein is not None:
            out["farm_missing_vein"] = bool(self._farm_vein.isChecked())
        return out


class StargazingParamWidget(QWidget):
    """内嵌在 ScriptParamDialog 中的五页签观星参数窗。"""

    _wiki_refreshed = Signal(bool, str)

    def __init__(self, item_cfg: dict, parent=None):
        super().__init__(parent)
        self._cfg = copy.deepcopy(item_cfg or {})
        self._star_queue: list[dict] = copy.deepcopy(self._cfg.get("star_queue") or [])
        self._star_rows: list[QFrame] = []
        self._refreshing = False
        self._wiki_refreshed.connect(self._on_wiki_refreshed)

        rec, ok = load_game_json_cache(GAME_JSON_PATH)
        self._stats = (rec.get("data") or {}).get("stats") if ok else {}
        self._prog = read_stargazing_progress(self._stats or {})
        self._sg_data, self._sg_src = load_stargazing_data()

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self._tabs = QTabWidget(self)
        self._tabs.setStyleSheet(
            "QTabWidget::pane { border:1px solid %s; border-radius:10px; background:%s; }"
            "QTabBar::tab { background:%s; color:%s; padding:6px 13px; border-radius:8px;"
            " margin-right:4px; font-weight:600; }"
            "QTabBar::tab:selected { background:%s; color:#FFFFFF; }"
            % (THEME.card_border, THEME.card, THEME.grey, THEME.text_dim, THEME.primary)
        )
        self._tabs.addTab(self._build_stars_tab(), "刷星星")
        self._tabs.addTab(self._build_drones_tab(), "无人机与炸弹")
        self._tabs.addTab(self._build_regular_tab(), "普通升级")
        self._tabs.addTab(self._build_super_tab(), "超新星升级")
        self._tabs.addTab(self._build_blackhole_tab(), "黑洞")
        root.addWidget(self._tabs, 1)

    # ------------------------------------------------------------ Tab 1: 刷星星

    def _build_stars_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        # 顶部技能状态 + Wiki 刷新按钮
        top = QHBoxLayout()
        if self._stats:
            ctrl_s_txt = "可能已解锁(Ob%d，进页核验 Wish)" % self._prog.obelisk_level if self._prog.may_have_ctrl_s else "未解锁(需 Ob55)"
            skill_txt = (
                "JSON 状态：望远镜 Lv%d ｜ Ctrl+F：%s ｜ Ctrl+S：%s"
                % (self._prog.telescope_level,
                   "已解锁" if self._prog.has_ctrl_f else "未解锁（01/31 分自动重跟）",
                   ctrl_s_txt)
            )
        else:
            skill_txt = "尚未导出游戏 JSON 缓存：请先在设置页导出或运行一轮脚本以读取星级与技能树状态。"
        self._skill_lbl = QLabel(skill_txt, page)
        self._skill_lbl.setObjectName("Faint")
        self._skill_lbl.setWordWrap(True)
        top.addWidget(self._skill_lbl, 1)

        self._wiki_btn = QPushButton("刷新 Wiki 观星表", page)
        self._wiki_btn.setObjectName("GhostBtn")
        self._wiki_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wiki_btn.clicked.connect(self._start_wiki_refresh)
        top.addWidget(self._wiki_btn)
        lay.addLayout(top)

        # 按住屏幕中心 + Ctrl+F 减速层跳过开关卡片
        opt_card = _make_card(page)
        ol = QVBoxLayout(opt_card)
        ol.setContentsMargins(12, 8, 12, 8)
        ol.setSpacing(6)

        hc_row = QHBoxLayout()
        self._hold_center = QCheckBox("刷星星中按住屏幕中心", opt_card)
        self._hold_center.setChecked(bool(self._cfg.get("hold_center", False)))
        hc_row.addWidget(self._hold_center)
        hc_tip = QLabel("（选中该选项星星效率能提高大约 25%，但整体稳定性可能降低，需综合挂机时间与目标考虑）", opt_card)
        hc_tip.setObjectName("Faint")
        hc_tip.setWordWrap(True)
        hc_row.addWidget(hc_tip, 1)
        ol.addLayout(hc_row)

        deb_row = QHBoxLayout()
        deb_row.setSpacing(14)
        deb_row.addWidget(QLabel("Ctrl+F / Ctrl+S 减益避坑：", opt_card))
        self._skip_gs = QCheckBox("跳过游戏减速层", opt_card)
        self._skip_gs.setChecked(bool(self._cfg.get("skip_game_speed_debuff", True)))
        deb_row.addWidget(self._skip_gs)
        self._skip_bs = QCheckBox("跳过炸弹减速层", opt_card)
        self._skip_bs.setChecked(bool(self._cfg.get("skip_bomb_slow_debuff", True)))
        deb_row.addWidget(self._skip_bs)
        deb_row.addStretch(1)
        deb_row.addWidget(QLabel("Wiki 刷新周期", opt_card))
        self._wiki_hours = QSpinBox(opt_card)
        self._wiki_hours.setRange(STARGAZING_WIKI_REFRESH_MIN_HOURS, STARGAZING_WIKI_REFRESH_MAX_HOURS)
        self._wiki_hours.setSuffix(" 小时")
        self._wiki_hours.setValue(max(
            STARGAZING_WIKI_REFRESH_MIN_HOURS,
            min(STARGAZING_WIKI_REFRESH_MAX_HOURS, int(self._cfg.get("wiki_refresh_hours", 24) or 24)),
        ))
        deb_row.addWidget(self._wiki_hours)
        ol.addLayout(deb_row)
        lay.addWidget(opt_card)

        # 双栏：左栏 23 颗星列表 + 右栏刷星顺序与目标设置
        cols = QHBoxLayout()
        cols.setSpacing(10)

        left_scroll = QScrollArea(page)
        left_scroll.setObjectName("BombScroll")
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lb = QWidget(left_scroll)
        ll = QVBoxLayout(lb)
        ll.setContentsMargins(6, 6, 6, 6)
        ll.setSpacing(4)
        for idx, snm in enumerate(STAR_NAMES, 1):
            cur_lv = self._prog.star_levels.get(snm, 0)
            meta = star_entry_by_name(snm, self._sg_data) or {}
            max_lv = int(meta.get("max_level", 1) or 1)
            btn = QPushButton("＋  %02d. %s  (Lv %d/%d)" % (idx, snm, cur_lv, max_lv), lb)
            btn.setObjectName("ToolBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet("text-align: left; padding: 4px 8px;")
            btn.clicked.connect(lambda _c=False, n=snm: self._add_star(n))
            ll.addWidget(btn)
        ll.addStretch(1)
        left_scroll.setWidget(lb)
        cols.addWidget(left_scroll, 4)

        right = QVBoxLayout()
        right.setSpacing(6)
        rh = QHBoxLayout()
        rt = QLabel("刷星顺序（勾选「按 Wiki 升到 x 级」则边刷边自动进 Stars 升级）", page)
        rt.setObjectName("ColumnTitle")
        rh.addWidget(rt)
        rh.addStretch(1)
        clr = QPushButton("清空", page)
        clr.setObjectName("ToolBtn")
        clr.clicked.connect(self._clear_stars)
        rh.addWidget(clr)
        right.addLayout(rh)

        q_scroll = QScrollArea(page)
        q_scroll.setObjectName("BombScroll")
        q_scroll.setWidgetResizable(True)
        q_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        qb = QWidget(q_scroll)
        self._star_lay = QVBoxLayout(qb)
        self._star_lay.setContentsMargins(6, 6, 6, 6)
        self._star_lay.setSpacing(6)
        self._star_empty = QLabel("刷星队列为空：点击左侧星星加入", qb)
        self._star_empty.setObjectName("Faint")
        self._star_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._star_lay.addWidget(self._star_empty)
        self._star_lay.addStretch(1)
        q_scroll.setWidget(qb)
        right.addWidget(q_scroll, 1)
        cols.addLayout(right, 7)

        lay.addLayout(cols, 1)
        self._wiki_status = QLabel("", page)
        self._wiki_status.setObjectName("Faint")
        self._refresh_wiki_meta()
        lay.addWidget(self._wiki_status)

        self._rebuild_star_rows()
        return page

    def _refresh_wiki_meta(self):
        fa = float(self._sg_data.get("fetched_at") or 0.0)
        if self._sg_src == "cache" and fa > 0:
            ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(fa))
            self._wiki_status.setText("Wiki 观星数据来源：在线缓存（更新于 %s）" % ts)
        else:
            self._wiki_status.setText("Wiki 观星数据来源：内置基线（23 星 / 16 普通升级 / 22 超新星升级 / Set A~E 楼层表）")

    def _add_star(self, name: str):
        if len(self._star_queue) >= STARGAZING_QUEUE_MAX:
            return
        meta = star_entry_by_name(name, self._sg_data) or {}
        max_lv = int(meta.get("max_level", 20) or 20)
        cur_lv = self._prog.star_levels.get(name, 1)
        self._star_queue.append({
            "name": name,
            "mode": "level",
            "target_amount": "",
            "target_level": min(max_lv, max(cur_lv + 1, 1)),
        })
        self._rebuild_star_rows()

    def _clear_stars(self):
        self._star_queue.clear()
        self._rebuild_star_rows()

    def _rebuild_star_rows(self):
        for r in self._star_rows:
            self._star_lay.removeWidget(r)
            r.deleteLater()
        self._star_rows.clear()
        self._star_empty.setVisible(not self._star_queue)

        for idx, item in enumerate(self._star_queue):
            nm = item["name"]
            meta = star_entry_by_name(nm, self._sg_data) or {}
            max_lv = int(meta.get("max_level", 50) or 50)
            cur_lv = self._prog.star_levels.get(nm, 0)
            is_lvl_mode = (str(item.get("mode") or "amount") == "level")

            row = QFrame(self._star_lay.parentWidget())
            row.setObjectName("BombRow")
            row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            vlay = QVBoxLayout(row)
            vlay.setContentsMargins(8, 6, 8, 6)
            vlay.setSpacing(4)

            top = QHBoxLayout()
            top.setSpacing(6)
            lbl = QLabel("%d. %s  (Lv %d/%d)" % (idx + 1, nm, cur_lv, max_lv), row)
            lbl.setStyleSheet("font-weight:700;")
            top.addWidget(lbl)
            top.addStretch(1)
            up = QPushButton("↑", row)
            up.setObjectName("ToolBtn")
            up.setStyleSheet("padding:0; min-width:0;")
            up.setFixedSize(26, 26)
            up.setEnabled(idx > 0)
            up.clicked.connect(lambda _c=False, i=idx: self._move_star(i, -1))
            top.addWidget(up)
            dn = QPushButton("↓", row)
            dn.setObjectName("ToolBtn")
            dn.setStyleSheet("padding:0; min-width:0;")
            dn.setFixedSize(26, 26)
            dn.setEnabled(idx < len(self._star_queue) - 1)
            dn.clicked.connect(lambda _c=False, i=idx: self._move_star(i, 1))
            top.addWidget(dn)
            rm = QPushButton("−", row)
            rm.setObjectName("BombMinusBtn")
            rm.setFixedSize(26, 26)
            rm.clicked.connect(lambda _c=False, i=idx: self._del_star(i))
            top.addWidget(rm)
            vlay.addLayout(top)

            ctrl = QHBoxLayout()
            ctrl.setSpacing(8)
            amt_edit = QLineEdit(str(item.get("target_amount") or ""), row)
            amt_edit.setPlaceholderText("目标数量 如 500m")
            amt_edit.setFixedWidth(135)
            amt_edit.setEnabled(not is_lvl_mode)
            amt_edit.textChanged.connect(lambda t, i=idx: self._set_star_field(i, "target_amount", t))
            ctrl.addWidget(amt_edit)

            chk_lvl = QCheckBox("按 Wiki 升至", row)
            chk_lvl.setChecked(is_lvl_mode)
            ctrl.addWidget(chk_lvl)

            lv_spin = QSpinBox(row)
            lv_spin.setRange(1, max(1, max_lv))
            lv_spin.setSuffix(" 级")
            lv_spin.setFixedWidth(82)
            lv_spin.setEnabled(is_lvl_mode)
            lv_spin.setValue(max(1, min(max_lv, int(item.get("target_level", max_lv) or max_lv))))
            ctrl.addWidget(lv_spin)
            ctrl.addStretch(1)
            vlay.addLayout(ctrl)

            sub = QLabel("", row)
            sub.setObjectName("Faint")
            vlay.addWidget(sub)

            def _update_sub(i=idx, lbl_sub=sub, n=nm, cl=cur_lv):
                it = self._star_queue[i]
                if it.get("mode") == "level":
                    gl = int(it.get("target_level", 1) or 1)
                    if cl >= gl:
                        lbl_sub.setText("当前 Lv %d 已达目标 Lv %d" % (cl, gl))
                    else:
                        tot = star_total_cost(n, cl, gl, self._sg_data)
                        lbl_sub.setText("Wiki 估算：Lv %d → Lv %d 共需约 %s 颗 %s（边刷边自动升级）"
                                        % (cl, gl, format_game_number(tot), n))
                else:
                    ta = str(it.get("target_amount") or "").strip()
                    lbl_sub.setText("固定数量模式：%s" % (("刷至 " + ta) if ta else "未填目标数量（持续刷取）"))

            def _on_chk(checked, i=idx, ae=amt_edit, ls=lv_spin, fn=_update_sub):
                self._star_queue[i]["mode"] = "level" if checked else "amount"
                ae.setEnabled(not checked)
                ls.setEnabled(checked)
                fn()

            def _on_lv(val, i=idx, fn=_update_sub):
                self._star_queue[i]["target_level"] = int(val)
                fn()

            chk_lvl.toggled.connect(_on_chk)
            lv_spin.valueChanged.connect(_on_lv)
            amt_edit.textChanged.connect(lambda _t, fn=_update_sub: fn())
            _update_sub()

            self._star_rows.append(row)
            self._star_lay.insertWidget(idx, row)

    def _set_star_field(self, idx: int, key: str, val):
        if 0 <= idx < len(self._star_queue):
            self._star_queue[idx][key] = val

    def _move_star(self, idx: int, delta: int):
        ni = idx + delta
        if 0 <= idx < len(self._star_queue) and 0 <= ni < len(self._star_queue):
            self._star_queue[idx], self._star_queue[ni] = self._star_queue[ni], self._star_queue[idx]
            self._rebuild_star_rows()

    def _del_star(self, idx: int):
        if 0 <= idx < len(self._star_queue):
            self._star_queue.pop(idx)
            self._rebuild_star_rows()

    def _start_wiki_refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        self._wiki_btn.setEnabled(False)
        self._wiki_btn.setText("拉取 Wiki 中…")

        def _worker():
            try:
                refresh_wiki_stargazing_data()
                self._wiki_refreshed.emit(True, "已成功从 Wiki 刷新最新观星数据表")
            except Exception as exc:
                self._wiki_refreshed.emit(False, "刷新失败（沿用本地基线）：%s" % exc)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_wiki_refreshed(self, ok: bool, msg: str):
        self._refreshing = False
        self._wiki_btn.setEnabled(True)
        self._wiki_btn.setText("刷新 Wiki 观星表")
        if ok:
            self._sg_data, self._sg_src = load_stargazing_data()
            self._rebuild_star_rows()
        self._wiki_status.setText(msg)

    # ------------------------------------------------------------ Tab 2: 无人机与炸弹

    def _build_drones_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        hint = QLabel(
            "进入刷星星流程时自动差量切换为下方无人机与游戏内 Auto-Bomb；"
            "刷星队列全部完成后自动归位至 AutoFarm「完成后默认配置」里的默认无人机、默认炸弹与默认楼层。",
            page,
        )
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self._drones_box = _DronePresetBox(
            "观星专用无人机组合（最多 5 个，留空则保持当前不换；运行期按账号实际槽位截断）",
            list(self._cfg.get("drones") or []),
            void_mode=None, parent=page,
        )
        lay.addWidget(self._drones_box)

        row_b = QHBoxLayout()
        row_b.addWidget(QLabel("刷星星专用游戏内 Auto-Bomb", page))
        row_b.addStretch(1)
        self._bomb_cb = QComboBox(page)
        self._bomb_cb.setMinimumWidth(220)
        self._bomb_cb.addItem("保持当前 Auto-Bomb 不变", "")
        for bn in BOMB_NAMES:
            self._bomb_cb.addItem(bn, bn)
        cur_b = str(self._cfg.get("auto_bomb") or "")
        bi = self._bomb_cb.findData(cur_b)
        self._bomb_cb.setCurrentIndex(bi if bi >= 0 else 0)
        row_b.addWidget(self._bomb_cb)
        lay.addLayout(row_b)

        self._contract_star = QCheckBox("刷星星前自动切换为观星合约（预留，待合约模块接入后生效）", page)
        self._contract_star.setChecked(bool(self._cfg.get("switch_contract_before_star", False)))
        lay.addWidget(self._contract_star)

        lay.addStretch(1)
        return page

    # ------------------------------------------------------------ Tab 3: 普通升级

    def _build_regular_tab(self) -> QWidget:
        entries = self._sg_data.get("regular_upgrades") or [
            {"index": i, "name": nm, "max_level": 25} for i, nm in enumerate(REGULAR_UPGRADE_NAMES)
        ]
        self._reg_tab = _UpgradeModeTab(
            title_desc="对应 Stargazing → Upgrades 16 项升级（主要消耗 Vein 矿脉与少量 Super Star）。默认仅在矿车库存满足时顺手购买，勾上联动项后缺 Vein 会自动切层刷取。",
            entries=entries,
            cfg=self._cfg.get("regular_upgrades") or {},
            cur_levels=self._prog.regular_levels,
            cap_fn=lambda idx, e: regular_upgrade_cap(idx, self._prog, e),
            show_farm_vein=True,
            parent=self,
        )
        return self._reg_tab

    # ------------------------------------------------------------ Tab 4: 超新星升级

    def _build_super_tab(self) -> QWidget:
        entries = self._sg_data.get("super_star_upgrades") or [
            {"index": i, "name": nm, "max_level": 20} for i, nm in enumerate(SUPER_STAR_UPGRADE_NAMES)
        ]
        self._super_tab = _UpgradeModeTab(
            title_desc="对应 Stargazing → Super Stars 22 项超新星升级（全部消耗 Super Star，在矿车 Tab 6 第 1 行自动读取，足够即自动进页购买）。",
            entries=entries,
            cfg=self._cfg.get("super_star_upgrades") or {},
            cur_levels=self._prog.super_star_levels,
            cap_fn=lambda idx, e: (
                int(e.get("max_level", 1) or 1)
                if super_star_upgrade_unlocked(idx, self._prog, e) else 0
            ),
            show_farm_vein=False,
            parent=self,
        )
        return self._super_tab

    # ------------------------------------------------------------ Tab 5: 黑洞（预留）

    def _build_blackhole_tab(self) -> QWidget:
        page = QWidget(self)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        bh = self._cfg.get("black_hole") or {}
        card = _make_card(page)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(10)

        self._bh_enabled = QCheckBox("启用黑洞优先模式（开启后自动暂停雕像建造与普通/超新星升级）", card)
        self._bh_enabled.setChecked(bool(bh.get("enabled", False)))
        cl.addWidget(self._bh_enabled)

        row_lv = QHBoxLayout()
        row_lv.addWidget(QLabel("目标黑洞等级（1–30）", card))
        row_lv.addStretch(1)
        self._bh_target = QSpinBox(card)
        self._bh_target.setRange(1, 30)
        self._bh_target.setSuffix(" 级")
        self._bh_target.setValue(max(1, min(30, int(bh.get("target_level", 1) or 1))))
        row_lv.addWidget(self._bh_target)
        cl.addLayout(row_lv)

        status_lbl = QLabel(
            "当前 Game JSON 黑洞等级：Lv %d / 30（黑洞在望远镜 18 级通过第 13 项超新星升级解锁）"
            % self._prog.black_hole_level,
            card,
        )
        status_lbl.setWordWrap(True)
        cl.addWidget(status_lbl)

        note = QLabel(
            "说明：自动识别 Black Hole 页面 3 项随机需求（1 矿脉 + 2 星星）并同级缓存：缺矿脉自动联动刷矿（V3.4.6），"
            "缺星自动联动刷星（不触发合约切换），三项集齐后自动点击 Feed 并刷新 Game JSON 复核等级 +1；达成目标等级后自动归位。",
            card,
        )
        note.setObjectName("Faint")
        note.setWordWrap(True)
        cl.addWidget(note)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    # ------------------------------------------------------------ 导出配置

    def to_config_updates(self) -> dict:
        return {
            "hold_center": bool(self._hold_center.isChecked()),
            "skip_game_speed_debuff": bool(self._skip_gs.isChecked()),
            "skip_bomb_slow_debuff": bool(self._skip_bs.isChecked()),
            "star_queue": copy.deepcopy(self._star_queue),
            "drones": self._drones_box.selected(),
            "auto_bomb": str(self._bomb_cb.currentData() or ""),
            "switch_contract_before_star": bool(self._contract_star.isChecked()),
            "regular_upgrades": self._reg_tab.to_dict(),
            "super_star_upgrades": self._super_tab.to_dict(),
            "black_hole": {
                "enabled": bool(self._bh_enabled.isChecked()),
                "target_level": int(self._bh_target.value()),
            },
            "wiki_refresh_hours": int(self._wiki_hours.value()),
        }
