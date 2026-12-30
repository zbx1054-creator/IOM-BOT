# -*- coding: utf-8 -*-
"""通用序列流程：按 item['sequence'] 逐步定位/点击/检测（Store/Drone/Lootbug/Obelisk 共用）。"""
from __future__ import annotations

import time

import cv2
import numpy as np

from ...vision import crop_region, match_one


class SequenceScriptMixin:
    """通用序列流程：按 item['sequence'] 逐步定位/点击/检测（Store/Drone/Lootbug/Obelisk 共用）。"""

    def _run_sequence_action(self, name, item, templates, frame, hit, done):
        cx, cy = hit[1]
        t0 = time.monotonic()
        self._step_fail = ""
        ok = self._run_sequence(name, item, templates, (cx, cy))
        cost = time.monotonic() - t0
        if ok:
            self._record_hits(name, 1)
            if self._early_claimed:
                self._log("%s 本轮完成：已领取胜利奖励，后续步骤跳过（用时 %.1f 秒）"
                          % (name, cost))
            else:
                self._log("%s 本轮完成（%d 步，用时 %.1f 秒）"
                          % (name, len(item.get("sequence") or []), cost))
        elif not self._stop_flag.is_set():
            self._log("%s 本轮跳过%s"
                      % (name, ("：" + self._step_fail)
                         if self._step_fail else ""))
        return self._finish_action(name, done)

    def _run_sequence(self, name, item, templates, trigger_point):
        """序列步骤状态用 try/finally 清理；跳过步骤也已推进到该步。"""
        steps = item.get("sequence") or []
        self._state_update(step_index=0,
                           step_total=len(steps) if steps else 0,
                           step_label="")
        try:
            return self._run_sequence_steps(name, item, templates, trigger_point)
        finally:
            self._state_update(step_index=0, step_total=0, step_label="")

    def _run_sequence_steps(self, name, item, templates, trigger_point):
        """按 item["sequence"] 依次执行，任一步超时即中止。

        步骤字段：
          template / pos / skip_if / wait / timeout / threshold / region / scroll / dx / dy
        """
        steps = item.get("sequence") or []
        if not steps:
            self._log("%s 配置为序列动作，但没有 sequence 步骤，跳过" % name)
            return False

        self._early_claimed = False
        self._log("%s 开始流程（共 %d 步）" % (name, len(steps)))
        for index, step in enumerate(steps, 1):
            self._state_update(step_index=index,
                               step_label=self._step_label(step))
            if self._stop_flag.is_set():
                self._log("%s 流程被中止" % name)
                return False
            # 每一步动手前都确认游戏还在前台：中途闪退/被别的 App 顶走就立刻
            # 中断本项，主循环会把这轮作废、从第一个勾选的脚本重来
            if not self._recovery.guard_foreground(name):
                self._log("%s 流程中断：游戏不在前台，本轮重来" % name)
                return False

            wait = float(step.get("wait", 0.0))
            if wait > 0 and not self._sleep(wait):
                self._log("%s 流程被中止" % name)
                return False

            skip_if = step.get("skip_if")
            if skip_if:
                probe = {"threshold": float(step.get("skip_if_threshold", 0.85))}
                if self._find_template(
                        skip_if, templates, probe,
                        float(step.get("skip_if_timeout", 0.6))) is not None:
                    self._log("%s 第 %d 步：界面已经是 %s 状态，跳过"
                                 % (name, index, skip_if))
                    continue

            part = step.get("part")
            if part:
                parts = item.get("parts") or {}
                if not bool(parts.get(part, True)):
                    self._log("%s 第 %d 步：%s 已关闭，跳过"
                              % (name, index, self._step_label(step)))
                    continue

            kind = str(step.get("kind", "")).lower()
            if kind == "detect":
                if not self._seq_detect_red(name, index, step):
                    return False
                continue

            if kind == "click_detect":
                if not self._seq_click_detected(name, index, step):
                    return False
                continue

            if kind == "ensure_green":
                self._seq_ensure_green(name, index, step)
                continue

            if kind == "coal_upgrades":
                self._drone_coal_upgrades_step(name, index, step)
                continue

            if kind == "drone_fuel":
                self._drone_step(name, index, step)
                continue

            if kind == "claim_or_attack":
                outcome = self._seq_claim_or_attack(
                    name, index, step, item, templates)
                if outcome == "claimed":
                    return True
                if outcome == "stop":
                    return False
                continue

            if not self._seq_locate_and_act(name, index, step, templates,
                                            trigger_point):
                return False
        return True

    def _seq_detect_red(self, name, index, step):
        hit = self._detect_red_button(step)
        self._last_detect = hit
        if hit is None:
            self._log("%s 第 %d 步：%s —— 区域内没有亮红按钮"
                      % (name, index, self._step_label(step)))
        else:
            self._log("%s 第 %d 步：%s —— 发现亮红按钮，中心 (%d, %d)"
                      % (name, index, self._step_label(step), hit[0], hit[1]))
        return True

    def _seq_click_detected(self, name, index, step):
        hit = self._last_detect
        if hit is None:
            self._log("%s 第 %d 步：没有可购买按钮，跳过点击" % (name, index))
            return True
        self._do_tap(step, int(hit[0]), int(hit[1]))
        self._log("%s 第 %d 步：%s → 点击 (%d, %d)%s"
                  % (name, index, self._step_label(step), hit[0], hit[1],
                     self._tap_suffix(step)))
        return True

    def _seq_ensure_green(self, name, index, step):
        region = step.get("region")
        need = float(step.get("green_ratio", 0.35))

        def _green_ratio():
            frame = self._grab_checked(0.1)
            if frame is None or not region or len(region) != 4:
                return 0.0
            crop, _, _ = crop_region(frame, region)
            if crop is None:
                return 0.0
            gg = crop[:, :, 1].astype(np.int16)
            rr = crop[:, :, 2].astype(np.int16)
            bb = crop[:, :, 0].astype(np.int16)
            mask = (gg > 130) & (rr < 100) & (bb < 120)
            return float(mask.mean()) if mask.size else 0.0

        ratio = _green_ratio()
        if ratio < need and self._sleep(0.35):
            # 页面刚切过来时可能还是过渡帧，隔一会儿再看一眼，取较高的那次
            ratio = max(ratio, _green_ratio())
        pos = step.get("pos")
        if ratio >= need:
            self._log("%s 第 %d 步：%s 已是绿色选中态（绿占比 %.2f），跳过"
                      % (name, index, self._step_label(step), ratio))
            return
        if not pos:
            self._log("%s 第 %d 步：%s 不是绿色但没配点击坐标，跳过"
                      % (name, index, self._step_label(step)))
            return
        self._click(int(pos[0]), int(pos[1]))
        self._log("%s 第 %d 步：%s 当前绿占比 %.2f 未选中 → 点击 (%d, %d)"
                  % (name, index, self._step_label(step), ratio,
                     int(pos[0]), int(pos[1])))
        # 点完复核：真要是误判，这一点会把选中点成取消，补回来
        if self._sleep(0.5):
            after = _green_ratio()
            if after >= need:
                self._log("%s 第 %d 步：%s 点击后已变选中（绿占比 %.2f）"
                          % (name, index, self._step_label(step), after))
            else:
                self._click(int(pos[0]), int(pos[1]))
                self._log("%s 第 %d 步：%s 点击后仍未选中（绿占比 %.2f），补点一次"
                          % (name, index, self._step_label(step), after))

    def _seq_claim_or_attack(self, name, index, step, item, templates):
        """同一帧同时识别 ClaimVictory 和 Attack 亮红。

        返回 claimed=已领奖并提前结束，hold=已长按继续后续步骤，stop=冷却返回。
        ClaimVictory 优先；未出现时按最后一帧的 Attack 红色状态决定长按或返回。
        """
        tpl_name = step.get("template") or "ClaimVictory"
        tpl = self._template_for_match(tpl_name)
        if tpl is None:
            tpl = templates.get(tpl_name)
        if tpl is None:
            self._log("找不到模板 %s.png，无法执行该步骤" % tpl_name)

        threshold = float(step.get("threshold", 0.85))
        region = step.get("region")
        if region and len(region) != 4:
            region = None
        attack_step = dict(step)
        attack_step["region"] = step.get("attack_region") or step.get("region")
        deadline = time.monotonic() + float(step.get("scan_timeout", 1.5))
        attack_hit = None
        while not self._stop_flag.is_set():
            frame = self._grab_checked(0.2)
            if frame is not None:
                if tpl is not None:
                    hit = match_one(frame, tpl, threshold, self._viewport.scales, region)
                    if hit is not None:
                        x, y = int(hit[1][0]), int(hit[1][1])
                        self._do_tap(step, x, y)
                        self._log(
                            "%s 第 %d 步：%s → 同帧识别到 %s，已点击 (%d, %d)"
                            % (name, index, self._step_label(step),
                               tpl_name, x, y))
                        self._early_claimed = True
                        self._disable_item(name)
                        return "claimed"
                attack_hit = self._detect_red_button(attack_step, frame=frame)
            if time.monotonic() >= deadline:
                break
            if not self._sleep(0.15):
                return "stop"

        if attack_hit is None:
            self._step_fail = "Attack 不亮（冷却中）"
            self._log("%s 第 %d 步：%s —— 没看到 ClaimVictory 且 Attack 不亮（冷却中），不走长按"
                      % (name, index, self._step_label(step)))
            self._leave_and_stop(name, step)
            return "stop"
        pos = step.get("pos") or attack_hit
        secs = float(item.get("press_seconds") or 3.0)
        self._device.long_press(int(pos[0]), int(pos[1]), secs)
        self._log("%s 第 %d 步：%s → 同帧未见 ClaimVictory，Attack 亮红，长按 (%d, %d) %.1f 秒"
                  % (name, index, self._step_label(step),
                     int(pos[0]), int(pos[1]), secs))
        return "hold"

    def _seq_locate_and_act(self, name, index, step, templates,
                            trigger_point):
        found = self._locate_step(step, templates, trigger_point)
        if found is not None:
            x = int(found[0]) + int(step.get("dx", 0))
            y = int(found[1]) + int(step.get("dy", 0))

        if found is None:
            self._step_fail = "第 %d 步超时未找到 %s" % (
                index, self._step_label(step))
            self._log("%s 第 %d 步超时未找到 %s，流程中止"
                         % (name, index, self._step_label(step)))
            # 该出现的面板/按钮一直不出现，也算一次「画面不动」的信号
            self._recovery.note_freeze_signal()
            return False

        self._do_tap(step, x, y)
        self._log("%s 第 %d 步：%s → 点击 (%d, %d)%s"
                     % (name, index, self._step_label(step), x, y,
                        self._tap_suffix(step)))
        return True

    def _leave_and_stop(self, name, step):
        """条件不满足时点底部返回按钮回主界面，然后结束本轮流程。"""
        else_pos = step.get("else_pos")
        if not else_pos:
            return
        self._click(int(else_pos[0]), int(else_pos[1]))
        self._log("%s 点返回按钮回主界面 (%d, %d)，本轮结束"
                  % (name, int(else_pos[0]), int(else_pos[1])))

    def _do_tap(self, step, x, y):
        """按 step["taps"] 决定点一次还是连点多次（游戏会吞掉瞬时单击）。"""
        tries = max(1, int(step.get("taps", 1) or 1))
        if tries > 1:
            self._device.tap_n(x, y, tries, float(step.get("tap_gap", 0.45)))
        else:
            self._click(x, y)

    def _tap_suffix(self, step):
        tries = max(1, int(step.get("taps", 1) or 1))
        return "（连点 %d 次）" % tries if tries > 1 else ""

    def _find_with_scroll(self, name, templates, step, scroll, per_try):
        found = self._find_template(name, templates, step, per_try)
        if found is None and scroll:
            found = self._scroll_look(name, templates, step, scroll, per_try)
        return found

    def _scroll_look(self, name, templates, step, scroll, per_try):
        """找不到目标模板：先拖回顶部，再一格一格往下找。

        拖动列只落在列表右侧留白（axis_x），避开卡片按钮和右边缘手势区。
        """
        tries = int(scroll.get("tries", 5))
        start = scroll.get("from") or [int(self._viewport.dev_w * 0.946), int(self._viewport.dev_h * 0.729)]
        end = scroll.get("to") or [int(self._viewport.dev_w * 0.946), int(self._viewport.dev_h * 0.406)]
        duration = float(scroll.get("duration", 0.35))
        wait = float(scroll.get("wait", 1.0))
        rewind = int(scroll.get("rewind", 4))

        for _ in range(rewind):
            self._device.drag(end, start, duration)
            if not self._sleep(wait * 0.6):
                return None

        for attempt in range(tries):
            found = self._find_template(name, templates, step, per_try)
            if found is not None:
                return found
            if self._stop_flag.is_set():
                return None
            self._log("没找到 %s，向下拖动列表重试（第 %d/%d 次）"
                         % (name, attempt + 1, tries))
            self._device.drag(start, end, duration)
            if not self._sleep(wait):
                return None

        return self._find_template(name, templates, step, per_try)

    def _detect_red_button(self, step, frame=None):
        """在 region 内找"亮红"按钮（可升级、买得起），返回该块中心坐标。

        不依赖模板：买不起的按钮是暗红（实测 R 均值 81、峰值 107），
        能买的按钮是亮红（R 均值 166、峰值 222），阈值 R>=130 即可分开。
        阈值、最小面积都可在步骤里覆盖（red_min / green_max / blue_max / min_area）。
        frame 传入时直接复用同一帧，避免重复截屏。
        """
        if frame is None:
            frame = self._grab_checked(0.1)
        if frame is None:
            return None
        region = step.get("region") or [0, 0, frame.shape[1], frame.shape[0]]
        crop, l, t = crop_region(frame, region)
        if crop is None:
            return None
        blue = crop[:, :, 0].astype(np.int16)
        green = crop[:, :, 1].astype(np.int16)
        red = crop[:, :, 2].astype(np.int16)
        mask = ((red >= int(step.get("red_min", 130)))
                & (green <= int(step.get("green_max", 80)))
                & (blue <= int(step.get("blue_max", 90)))).astype(np.uint8)
        kv = (self._viewport.kx + self._viewport.ky) / 2.0
        kernel = max(1, int(round(9 * kv)))
        if kernel % 2 == 0:
            kernel += 1
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                                np.ones((kernel, kernel), np.uint8))
        count, _, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
        min_area = int(step.get("min_area", 3500 * self._viewport.kx * self._viewport.ky))
        hits = []
        for i in range(1, count):
            area = int(stats[i][4])
            if area >= min_area:
                hits.append((int(cents[i][1]) + t, int(cents[i][0]) + l, area))
        if not hits:
            return None
        # 多行都可升级时取最上面那个，和手动从顶部往下买的习惯一致
        hits.sort(key=lambda h: h[0])
        return hits[0][1], hits[0][0]

    def _locate_step(self, step, templates, trigger_point):
        if step.get("pos"):
            pos = step["pos"]
            return int(pos[0]), int(pos[1])
        name = step.get("template")
        if not name:
            return trigger_point
        timeout = float(step.get("timeout", 3.0))
        scroll = step.get("scroll")
        if scroll:
            return self._find_with_scroll(name, templates, step, scroll, timeout)
        return self._find_template(name, templates, step, timeout)

    def _find_template(self, name, templates, step, timeout):
        tpl = self._template_for_match(name)
        if tpl is None:
            tpl = templates.get(name)
        if tpl is None:
            self._log("找不到模板 %s.png，无法执行该步骤" % name)
            return None

        threshold = float(step.get("threshold", 0.85))
        region = step.get("region")
        if region and len(region) != 4:
            region = None
        deadline = time.monotonic() + timeout
        while not self._stop_flag.is_set():
            frame = self._grab_checked(0.2)
            if frame is None:
                if self._stop_flag.is_set():
                    return None
                continue
            hit = match_one(frame, tpl, threshold, self._viewport.scales, region)
            if hit is not None:
                return hit[1]
            if time.monotonic() >= deadline:
                return None
            if not self._sleep(0.15):
                return None
        return None

    @staticmethod
    def _step_label(step):
        return step.get("desc") or step.get("template") or "目标"
