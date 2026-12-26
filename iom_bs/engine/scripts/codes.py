# -*- coding: utf-8 -*-
"""Codes 脚本流程：到点抓 wiki → 进游戏 Codes 面板逐码兑换 → 记状态与下次时间。"""
from __future__ import annotations

import time

from ...codes import (
    CODES_MAX_INVALID_ATTEMPTS, CODES_RETRY_SECONDS, CODES_STATE_PATH,
    clamp_interval_hours, classify_message, fetch_wikitext, format_clock,
    load_codes_state, parse_reward_codes, save_codes_state, select_candidates,
)
from ...vision import (
    CODES_CLEAR_POS, CODES_KEYS, CODES_LINK_POS, CODES_MENU_POS,
    CODES_MENU_WAIT, CODES_OPTIONS_POS, CODES_PAGE_WAIT, CODES_RESET_TIMEOUT,
    CODES_SUBMIT_POLL, CODES_SUBMIT_POS, CODES_SUBMIT_TIMEOUT,
    CODES_TAP_WAIT, CODES_TAP_WAIT_SLOW,
)

_STAT_KEYS = {
    "success": "success", "already": "already", "founder": "founder",
    "world": "condition", "invalid": "invalid", "unknown": "unknown",
}


class CodesScriptMixin:
    """Codes 兑换码脚本：每 interval_hours 小时读一次 wiki，只兑 Reward Codes。"""

    def _run_codes_action(self, name, item, last_run, done):
        # Codes 脚本：读 wiki 新增兑换码 → 游戏内逐个兑换 → 记状态
        last_run[name] = time.monotonic()
        self._run_codes_check(name, item)
        return self._finish_action(name, done)

    # ---------- 基础动作

    def _codes_tap(self, pos, wait):
        """点固定坐标并等待；被停止打断返回 False。"""
        x, y = self._scale_point(pos)
        if not self._click(x, y):
            return False
        return self._sleep(wait)

    def _codes_clear(self):
        return self._codes_tap(CODES_CLEAR_POS, 0.3)

    def _codes_schedule_retry(self, state, delay):
        """写入下次检查时间并同步引擎闸门。"""
        now = time.time()
        state["last_check_at"] = now
        state["next_check_at"] = now + max(1.0, float(delay))
        save_codes_state(state)
        self._codes_ready_at = time.monotonic() + max(
            0.0, state["next_check_at"] - time.time())

    # ---------- 面板开关

    def _codes_open_panel(self, name):
        """主界面 → 底部菜单 → Options → Codes 面板；每步核验，失败回主界面。"""
        if not self._codes_tap(CODES_MENU_POS, CODES_MENU_WAIT):
            return False
        if not self._codes_tap(CODES_OPTIONS_POS, CODES_PAGE_WAIT):
            return False
        frame = self._grab_checked(0.3)
        if not self._recognizer.codes_entry_ready(frame):
            if not self._sleep(0.5):
                return False
            frame = self._grab_checked(0.3)
        if not self._recognizer.codes_entry_ready(frame):
            shot = self._recognizer.save_shot(
                frame, "Codes options fail", force=True)
            self._log("%s Options 页没打开（看不到底部 Codes 入口），本次放弃 ｜ 截图：%s"
                      % (name, shot or "（未保存）"))
            self._back_to_main(quiet=True)
            return False
        if not self._codes_tap(CODES_LINK_POS, CODES_PAGE_WAIT):
            return False
        frame = self._grab_checked(0.3)
        if not self._recognizer.codes_panel_open(frame):
            # 点按可能被吞，补点一次再判
            if not self._codes_tap(CODES_LINK_POS, CODES_PAGE_WAIT):
                return False
            frame = self._grab_checked(0.3)
        if not self._recognizer.codes_panel_open(frame):
            shot = self._recognizer.save_shot(
                frame, "Codes panel fail", force=True)
            self._log("%s Codes 面板打不开，本次放弃 ｜ 截图：%s"
                      % (name, shot or "（未保存）"))
            self._codes_close_panel(name)
            return False
        return True

    def _codes_close_panel(self, name):
        """收起 Codes 面板并退回主界面（兜底由 _back_to_main 处理）。"""
        frame = self._grab_checked(0.2)
        if self._recognizer.codes_panel_open(frame):
            self._codes_tap(CODES_LINK_POS, 0.6)
            frame = self._grab_checked(0.2)
            if self._recognizer.codes_panel_open(frame):
                self._codes_tap(CODES_LINK_POS, 0.6)
        self._back_to_main(quiet=True)

    # ---------- 逐码输入与提交

    def _codes_type(self, code, interval):
        for ch in code:
            if self._stop_flag.is_set():
                return False
            pos = CODES_KEYS.get(ch)
            if pos is None:
                return False
            if not self._codes_tap(pos, interval):
                return False
        return self._sleep(0.25)

    def _codes_input(self, code):
        """清空 → 逐字输入 → 回显核对；不符清空慢速重打一次。

        返回 "ok"（可提交）/ "fail"（放弃该码）/ "aborted"（被停止打断）。
        """
        for attempt in (1, 2):
            if not self._codes_clear():
                return "aborted"
            interval = CODES_TAP_WAIT if attempt == 1 else CODES_TAP_WAIT_SLOW
            if not self._codes_type(code, interval):
                return "aborted"
            frame = self._grab_checked(0.3)
            text, state = self._recognizer.read_codes_echo(frame, len(code))
            if state == "empty":
                verdict = "empty"
            elif state == "unreadable":
                # 有回显白字但 OCR 读不出：不拦提交，交给游戏判定
                verdict = "match"
            else:
                verdict = "match" if text == code else "mismatch"
            if verdict == "match":
                return "ok"
            if attempt == 1:
                self._log("Codes 回显核对未通过（%s，读到「%s」），清空重打"
                          % ("空回显" if verdict == "empty" else "不符",
                             text or "空"))
                continue
            shot = self._recognizer.save_shot(
                frame, "Codes echo %s" % verdict, force=True)
            self._log("Codes 输入核对失败：%s（读到「%s」），跳过此码 ｜ 截图：%s"
                      % (code, text or "空", shot or "（未保存）"))
            return "fail"
        return "fail"

    def _codes_submit_and_read(self):
        """点 Submit 并轮询最终提示，返回 (状态, 文案, 帧)。"""
        if not self._codes_tap(CODES_SUBMIT_POS, 0.0):
            return "aborted", "", None
        start = time.monotonic()
        deadline = start + CODES_SUBMIT_TIMEOUT
        retried = False
        last_frame = None
        while time.monotonic() < deadline:
            if not self._sleep(CODES_SUBMIT_POLL):
                return "aborted", "", last_frame
            frame = self._grab_checked(0.3)
            if frame is None:
                continue
            last_frame = frame
            text, yellow = self._recognizer.read_codes_message(frame)
            if yellow:
                if text and classify_message(text) != "checking":
                    return "ok", text, frame
                continue
            # 没出现黄字且 Submit 已恢复常态红：点击可能被吞，补点一次
            if (not retried and time.monotonic() - start >= 1.0
                    and self._recognizer.codes_submit_state(frame) == "ready"):
                retried = True
                self._click(*self._scale_point(CODES_SUBMIT_POS))
        if last_frame is not None:
            _, yellow = self._recognizer.read_codes_message(last_frame)
            if yellow:
                return "unreadable", "", last_frame
        return "timeout", "", last_frame

    def _codes_wait_reset(self):
        """等提示自动清空、Submit 恢复常态红；超时就点清空键兜底。"""
        deadline = time.monotonic() + CODES_RESET_TIMEOUT
        while time.monotonic() < deadline:
            if not self._sleep(0.3):
                return False
            frame = self._grab_checked(0.2)
            if frame is None:
                continue
            _, yellow = self._recognizer.read_codes_message(frame)
            if (not yellow
                    and self._recognizer.codes_submit_state(frame) == "ready"):
                return True
        self._codes_clear()
        return True

    # ---------- 状态记录

    @staticmethod
    def _codes_entry(state, code):
        entry = state["codes"].get(code)
        if not isinstance(entry, dict):
            entry = {"status": "pending", "attempts": 0,
                     "first_seen": time.time()}
            state["codes"][code] = entry
        return entry

    def _codes_mark_pending(self, state, code, reason, extra=""):
        """输入/提交没拿到可用结果：累计尝试，满上限标 failed；返回是否已放弃。"""
        entry = self._codes_entry(state, code)
        entry["last_try"] = time.time()
        entry["message"] = reason[:160]
        entry["attempts"] = int(entry.get("attempts") or 0) + 1
        if entry["attempts"] >= CODES_MAX_INVALID_ATTEMPTS:
            entry["status"] = "failed"
            self._log("Codes %s，已试 %d 次不再重试：%s%s"
                      % (reason, entry["attempts"], code, extra))
        else:
            entry["status"] = "pending"
            self._log("Codes %s（第 %d/%d 次）：%s，下轮再试%s"
                      % (reason, entry["attempts"],
                         CODES_MAX_INVALID_ATTEMPTS, code, extra))
        save_codes_state(state)

    def _codes_handle_result(self, state, info, code, kind, msg, frame):
        """写入一次提交结果并记日志；返回 True 表示本轮应中止。"""
        entry = self._codes_entry(state, code)
        entry["last_try"] = time.time()
        entry["message"] = (msg or "")[:160]
        if kind == "success":
            entry["status"] = "redeemed"
            entry["reward"] = (info.get("reward") or "")[:160]
            self._log("Codes 兑换成功：%s → %s" % (code, msg))
        elif kind == "already":
            entry["status"] = "already"
            self._log("Codes 已兑换过：%s → %s" % (code, msg))
        elif kind == "founder":
            entry["status"] = "founder"
            self._log("Codes 需 Founder 资格，不再重试：%s → %s" % (code, msg))
        elif kind == "world":
            entry["status"] = "condition"
            entry["attempts"] = int(entry.get("attempts") or 0) + 1
            self._log("Codes 条件不足（世界未解锁），下轮再试：%s → %s"
                      % (code, msg))
        elif kind == "invalid":
            entry["attempts"] = int(entry.get("attempts") or 0) + 1
            if entry["attempts"] >= CODES_MAX_INVALID_ATTEMPTS:
                entry["status"] = "failed"
                self._log("Codes 无效码，已试 %d 次不再重试：%s → %s"
                          % (entry["attempts"], code, msg))
            else:
                entry["status"] = "invalid"
                self._log("Codes 无效码（第 %d/%d 次）：%s → %s"
                          % (entry["attempts"], CODES_MAX_INVALID_ATTEMPTS,
                             code, msg))
        elif kind in ("account", "network"):
            entry["status"] = "pending"
            entry["attempts"] = int(entry.get("attempts") or 0) + 1
            self._log("Codes %s提示，本轮中止：%s → %s"
                      % ("账号/云存档" if kind == "account" else "网络",
                         code, msg))
            save_codes_state(state)
            return True
        else:
            entry["status"] = "unknown"
            entry["attempts"] = int(entry.get("attempts") or 0) + 1
            shot = self._recognizer.save_shot(
                frame, "Codes reply unknown", force=True)
            self._log("Codes 文案未归类（按已处理记录）：%s → %s ｜ 截图：%s"
                      % (code, msg or "空", shot or "（未保存）"))
        save_codes_state(state)
        return False

    # ---------- 主流程

    def _redeem_codes(self, state, candidates, info_by_code):
        """进游戏逐码兑换，返回 (统计, 是否需尽快重试, 是否中断)。"""
        stats = {"success": 0, "already": 0, "condition": 0, "founder": 0,
                 "invalid": 0, "unknown": 0, "pending": 0}
        name = "Codes"
        if not self._codes_open_panel(name):
            return stats, True, False
        retry_soon = False
        aborted = False
        total = len(candidates)
        self._state_update(step_total=total, step_index=0, step_label="")
        try:
            for idx, info in enumerate(candidates, 1):
                code = info["code"]
                if self._stop_flag.is_set():
                    aborted = True
                    break
                if not self._recovery.guard_foreground(name):
                    aborted = True
                    break
                self._state_update(step_index=idx,
                                   step_label="兑换 %s" % code)
                input_state = self._codes_input(code)
                if input_state == "aborted":
                    aborted = True
                    break
                if input_state == "fail":
                    self._codes_mark_pending(state, code, "输入核对失败")
                    stats["pending"] += 1
                    retry_soon = True
                    continue
                read_state, msg, frame = self._codes_submit_and_read()
                if read_state == "aborted":
                    aborted = True
                    break
                if read_state == "timeout":
                    self._codes_mark_pending(state, code, "未收到提示文案")
                    stats["pending"] += 1
                    retry_soon = True
                    if not self._codes_wait_reset():
                        aborted = True
                        break
                    continue
                if read_state == "unreadable":
                    shot = self._recognizer.save_shot(
                        frame, "Codes reply unread", force=True)
                    self._codes_mark_pending(
                        state, code, "提示文案读取失败",
                        extra=" ｜ 截图：%s" % (shot or "（未保存）"))
                    stats["pending"] += 1
                    retry_soon = True
                    if not self._codes_wait_reset():
                        aborted = True
                        break
                    continue
                kind = classify_message(msg)
                if kind == "unknown":
                    # 过渡动画或 OCR 闪读：半秒后再读一次，仍是未知才按已处理记录
                    if not self._sleep(0.5):
                        aborted = True
                        break
                    frame2 = self._grab_checked(0.3)
                    text2, yellow2 = self._recognizer.read_codes_message(frame2)
                    if yellow2 and text2 and text2 != msg:
                        msg, frame, kind = text2, frame2, classify_message(text2)
                if self._codes_handle_result(state, info, code, kind, msg,
                                             frame):
                    stats["pending"] += 1
                    retry_soon = True
                    aborted = True
                    break
                stats[_STAT_KEYS.get(kind, "unknown")] += 1
                if self._stop_flag.is_set():
                    aborted = True
                    break
                if not self._codes_wait_reset():
                    aborted = True
                    break
        finally:
            self._state_update(step_index=0, step_total=0, step_label="")
            self._codes_close_panel(name)
        return stats, retry_soon, aborted

    def _run_codes_check(self, name, item):
        interval = clamp_interval_hours(item.get("interval_hours", 6))
        state, ok = load_codes_state(CODES_STATE_PATH)
        if not ok:
            self._log("Codes 状态文件损坏，已按空状态继续")
        try:
            wikitext = fetch_wikitext()
            rows = parse_reward_codes(wikitext)
        except Exception as exc:
            err = " ".join(str(exc).split())[:80]
            self._codes_schedule_retry(state, CODES_RETRY_SECONDS)
            self._log("Codes 抓取 wiki 失败（%s），%d 分钟后重试"
                      % (err, CODES_RETRY_SECONDS // 60))
            return
        if not rows:
            self._codes_schedule_retry(state, CODES_RETRY_SECONDS)
            self._log("Codes 解析 wiki 失败（Reward Codes 为空），%d 分钟后重试"
                      % (CODES_RETRY_SECONDS // 60))
            return
        candidates = select_candidates(rows, state)
        if not candidates:
            self._codes_schedule_retry(state, interval * 3600)
            self._log("Codes 本轮完成：无新码（wiki 共 %d 个），下次检查 %s"
                      % (len(rows), format_clock(state["next_check_at"])))
            return
        self._log("Codes 开始兑换：wiki 共 %d 个，待处理 %d 个"
                  % (len(rows), len(candidates)))
        info_by_code = {row["code"]: row for row in rows}
        stats, retry_soon, aborted = self._redeem_codes(
            state, candidates, info_by_code)
        if self._stop_flag.is_set() or self._round_invalid:
            save_codes_state(state)
            if not self._round_invalid:
                self._log("Codes 已停止，进度已保存，下次启动继续")
            return
        delay = CODES_RETRY_SECONDS if retry_soon else interval * 3600
        self._codes_schedule_retry(state, delay)
        if retry_soon:
            tail = "；%d 分钟后重试" % (delay // 60)
        else:
            tail = "；下次检查 %s（%d 小时后）" % (
                format_clock(state["next_check_at"]), interval)
        self._log("Codes 本轮完成：新兑 %d，已兑 %d，条件 %d，无效 %d，未归类 %d，待重试 %d%s"
                  % (stats["success"], stats["already"],
                     stats["condition"] + stats["founder"], stats["invalid"],
                     stats["unknown"], stats["pending"], tail))