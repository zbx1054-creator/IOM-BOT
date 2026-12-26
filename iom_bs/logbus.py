# -*- coding: utf-8 -*-
"""日志总线：事件入队、归属标签、着色分类、写文件、跨天切文件。

分类/着色/过滤是与界面无关的纯规则（沿用 v1 main.py 口径），界面只消费
LogEntry；引擎线程调用 publish()，界面线程定时 drain()。
"""

from __future__ import annotations

import os
import re
import threading
import time
from collections import deque

from .config import ITEM_NAMES
from .contracts import LogEntry

# ---------------------------------------------------------------- 分类与着色规则


def is_gift_line(line):
    """活动脚本的 gift 拾取记录，日志里标红。"""
    return "gift" in line and "已拾取" in line


# 算「异常」的词表：只收真出错的信号，正常的「本轮跳过」和成功自动退回不算
WARN_WORDS = ("没能退回", "没进到活动页",
              "截不到图", "截不到画面", "超时未找到", "流程中止",
              "游戏没拉回来", "没搞定", "打不开",
              "没有 sequence 步骤", "没配点击坐标",
              "卡死", "没有变化", "强杀重开",
              "（文字未识别）", "引擎异常",
              "失败", "ADB 已断开", "没打开")


def is_card_hot_line(line):
    """card 里两种值得单独标红的：碎片凑满 (10/10)、挖到卡片 You found … Card!"""
    if "[card]" not in line:
        return False
    if "(10/10)" in line or "（10/10）" in line:
        return True
    return bool(re.search(r"You found\b.*\bCard\b", line))


def log_tag(line):
    """日志行的着色标签：gift 红 / card 未识别橙 / card 重要红底 / card 紫 /
    异常黄 / 换轮蓝 / 退页灰。"""
    if is_gift_line(line):
        return "gift"
    if "[card]" in line:
        if "文字未识别" in line:
            return "unread"
        return "hot" if is_card_hot_line(line) else "card"
    if any(word in line for word in WARN_WORDS):
        return "warn"
    if "轮结束" in line or "空档结束" in line or "执行间隔" in line:
        return "round"
    if "已回到主界面" in line or "退回主界面" in line:
        return "back"
    return None


def is_abnormal_entry(text):
    """统计/最近识别共用的异常口径：异常优先，正常跳过不算。"""
    raw = str(text or "")
    # 正常调度跳过（如「本轮跳过」「煤没满」「未识别到…本轮跳过」）归普通
    if "本轮跳过" in raw or "煤没满" in raw:
        return False
    if log_tag(raw) in ("warn", "unread"):
        return True
    return any(word in raw for word in WARN_WORDS)


def is_success_entry(text):
    """成功执行精确白名单；不使用宽泛的「成功」，不把普通结束语算成功。"""
    if is_abnormal_entry(text):
        return False
    raw = " ".join(str(text or "").split())
    if any(word in raw for word in ("本轮完成", "已领取胜利奖励", "已发射",
                                    "已拾取", "ADB 已连接", "截屏正常")):
        return True
    return bool(re.search(r"命中\s+.+?已点击", raw))


def classify_entry(raw, item=""):
    """单次分类原始日志：返回 (category, tag)。

    category 供 15 分钟统计：ok / warn / normal；tag 供着色与 chip 筛选。
    """
    text = str(raw or "")
    abnormal = is_abnormal_entry(text)
    category = "warn" if abnormal else ("ok" if is_success_entry(text) else "normal")
    return category, log_tag(text)


def line_matches_filter(line, kw, terms):
    """按已解析的关键词匹配日志行；kw 为空不过滤，多个词按 OR 处理。"""
    if not kw:
        return True
    low = line.lower()
    return any(term in low for term in terms)


# 日志页快捷过滤 chip，多个关键词用 | 连接（OR）
CHIP_FILTERS = {
    "card": "[card]",
    "gift": "gift",
    "warn": "|".join(WARN_WORDS),
}


def item_from_text(text):
    """按行首前缀推断归属脚本（引擎 _item_tag 与历史日志解析共用）；推断不出返回 ""。"""
    text = str(text or "")
    if text.startswith("[card]") or text.startswith("卡牌提示框"):
        return "Card"
    for name in ITEM_NAMES:
        if (text.startswith(name + " ") or text.startswith(name + "（")
                or text.startswith(name + "：") or text.startswith(name + ":")
                or text.startswith("在等 " + name + "：")
                or text.startswith("未识别到 " + name)):
            return name
    return ""


# ---------------------------------------------------------------- 日志总线


class LogBus:
    """线程安全日志总线：引擎线程 publish，界面线程 drain。

    - 写 logs\\run-YYYYMMDD.log，一行一刷；跨 0 点自动换文件并写切换行；
    - 内存队列保存最近待界面消费的 LogEntry（界面 drain 后清空）。
    """

    def __init__(self, log_dir: str):
        self.log_dir = log_dir
        self._lock = threading.Lock()
        self._queue: deque[LogEntry] = deque()
        self._log_file = ""
        self._log_fp = None
        try:
            os.makedirs(self.log_dir, exist_ok=True)
        except OSError:
            pass
        self._roll_log_file(first=True)

    def close(self):
        with self._lock:
            try:
                if self._log_fp is not None:
                    self._log_fp.close()
            except Exception:
                pass
            self._log_fp = None

    def _roll_log_file(self, first: bool = False):
        """按写入当天的日期换文件（调用方已持锁）。"""
        want = os.path.join(self.log_dir, "run-%s.log" % time.strftime("%Y%m%d"))
        if want == self._log_file and not first:
            return False
        old_name = os.path.basename(self._log_file) if self._log_file else ""
        self._log_file = want
        try:
            if self._log_fp is not None:
                self._log_fp.close()
        except Exception:
            pass
        self._log_fp = None
        switched = bool(old_name) and os.path.basename(want) != old_name
        try:
            fresh = not os.path.exists(want)
            self._log_fp = open(want, "a", encoding="utf-8")
            if not fresh:
                if switched:
                    self._log_fp.write("\n──────── 跨天续写 %s（上一份 %s）────────\n"
                                       % (time.strftime("%Y-%m-%d %H:%M:%S"), old_name))
            else:
                self._log_fp.write("\n──────── 本次启动 %s ────────\n"
                                   % time.strftime("%Y-%m-%d %H:%M:%S"))
            self._log_fp.flush()
        except Exception:
            self._log_fp = None
        return switched

    def publish(self, text: str, item: str = ""):
        """写入一条日志（引擎线程调用）：落盘 + 入队供界面消费。"""
        text = str(text or "")
        item = item or ""
        with self._lock:
            if self._roll_log_file():
                self._append_locked("日志已按日期切到 %s" % os.path.basename(self._log_file))
            self._append_locked(text, item)

    def _append_locked(self, text: str, item: str = ""):
        stamp_full = time.strftime("%Y-%m-%d %H:%M:%S")
        stamp = stamp_full[11:]
        line = "[%s] %s" % (stamp_full, text)
        category, tag = classify_entry(text, item)
        if self._log_fp is not None:
            try:
                self._log_fp.write(line + "\n")
                self._log_fp.flush()
            except Exception:
                pass
        self._queue.append(LogEntry(stamp=stamp, text=text, item=item, tag=tag,
                                    category=category, line=line))

    def drain(self) -> list[LogEntry]:
        """取走并清空当前待消费的日志（界面线程调用）。"""
        with self._lock:
            if not self._queue:
                return []
            out = list(self._queue)
            self._queue.clear()
            return out