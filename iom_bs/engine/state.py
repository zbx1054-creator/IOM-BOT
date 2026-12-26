# -*- coding: utf-8 -*-
"""运行状态与快照：Engine 的线程安全状态字段与小状态机（独立于调度逻辑）。"""
from __future__ import annotations

import threading
from dataclasses import dataclass

from ..contracts import RunSnapshot


class RunState:
    """界面只读状态：独立锁保护，所有字段写入都经 update()/小 helper 成对保护。"""

    def __init__(self, shot_dir="", adb_serial=""):
        self._lock = threading.Lock()
        self._fields = {
            "phase": "stopped",
            "last_error": "",
            "rounds_completed": 0,
            "round_display": None,
            "round_pending": False,
            "current_name": "",
            "current_branch": "",
            "step_index": 0,
            "step_total": 0,
            "step_label": "",
            "round_done": 0,
            "round_total": 0,
            "obelisk_ready_at": 0.0,
            "gap_total": 0.0,
            "gap_deadline_monotonic": 0.0,
            "gap_pause_base": 0.0,
            "gift_total": 0,
            "shot_dir": str(shot_dir or ""),
            "adb_serial": str(adb_serial or ""),
        }

    def update(self, **kwargs):
        """只改小字段，锁内不做任何慢操作。"""
        with self._lock:
            self._fields.update(kwargs)

    def get(self, key, default=None):
        with self._lock:
            return self._fields.get(key, default)

    def note_gift(self):
        with self._lock:
            self._fields["gift_total"] = int(self._fields.get("gift_total", 0)) + 1

    def reset_for_run(self):
        """开始新一轮运行时把展示字段清零（错误、轮次、当前项、空档）。"""
        self.update(phase="preparing", last_error="",
                    rounds_completed=0, gift_total=0, round_display=1,
                    round_pending=False, current_name="",
                    current_branch="", step_index=0, step_total=0,
                    step_label="", round_done=0, round_total=0,
                    obelisk_ready_at=0.0, gap_total=0.0,
                    gap_deadline_monotonic=0.0, gap_pause_base=0.0)

    def finish(self):
        """线程收尾：清掉当前项/空档字段；保留 error 状态供界面展示。"""
        with self._lock:
            keep_error = self._fields.get("phase") == "error"
            self._fields.update(
                current_name="", current_branch="",
                step_index=0, step_total=0, step_label="",
                round_pending=False, round_display=None,
                round_done=0, round_total=0,
                gap_total=0.0, gap_deadline_monotonic=0.0, gap_pause_base=0.0)
            if not keep_error:
                self._fields["phase"] = "stopped"

    def snapshot(self, *, profile, main_order, gap_order, gap_remaining):
        """组装 RunSnapshot；gap_remaining(deadline, pause_base) 由调度器提供。"""
        with self._lock:
            st = dict(self._fields)
        ob_enabled = bool(profile.get("Obelisk"))
        deadline = st.pop("gap_deadline_monotonic", 0.0)
        pause_base = st.pop("gap_pause_base", 0.0)
        if deadline and st.get("phase") in ("gap_scripts", "gap_wait"):
            gap_total = st.get("gap_total", 0.0)
            gap_left = max(0.0, gap_remaining(deadline, pause_base))
        else:
            gap_total = 0.0
            gap_left = 0.0
        return RunSnapshot(
            phase=str(st.get("phase", "stopped") or "stopped"),
            last_error=str(st.get("last_error", "") or ""),
            rounds_completed=int(st.get("rounds_completed", 0) or 0),
            round_display=st.get("round_display"),
            round_pending=bool(st.get("round_pending")),
            current_name=str(st.get("current_name", "") or ""),
            current_branch=str(st.get("current_branch", "") or ""),
            step_index=int(st.get("step_index", 0) or 0),
            step_total=int(st.get("step_total", 0) or 0),
            step_label=str(st.get("step_label", "") or ""),
            round_done=int(st.get("round_done", 0) or 0),
            round_total=int(st.get("round_total", 0) or 0),
            obelisk_ready_at=float(st.get("obelisk_ready_at", 0.0) or 0.0),
            gap_total=float(gap_total or 0.0),
            gap_remaining=float(gap_left or 0.0),
            gift_total=int(st.get("gift_total", 0) or 0),
            shot_dir=str(st.get("shot_dir", "") or ""),
            adb_serial=str(st.get("adb_serial", "") or ""),
            obelisk_main_enabled=bool(ob_enabled and "Obelisk" in main_order),
            obelisk_gap_enabled=bool(ob_enabled and "Obelisk" in gap_order),
        )


@dataclass
class MainRoundState:
    """主循环轮次状态；当前版本固定无限循环，无次数/时长字段。"""
    templates: dict
    last_run: dict
    round_started: float
    engine_cfg: dict
    interval: float
    round_timeout: float
    done: set
    last_main_check: float = 0.0
    rounds: int = 0