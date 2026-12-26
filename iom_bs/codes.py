# -*- coding: utf-8 -*-
"""Wiki 兑换码：抓 Reward Codes 表、提示文案分类、本地状态读写。

网络只走 MediaWiki API（curl_cffi 模拟 Chrome 指纹，绕开 Cloudflare 校验）；
解析只认 == Reward Codes == 小节，绝不碰 Misc. Codes / Easter Eggs
（其中 NNMM 会扣宝石、UNASSIGNALLARCH 会重置技能点）。
"""

from __future__ import annotations

import json
import os
import re
import time

from .config import (
    CODES_INTERVAL_DEFAULT_HOURS, CODES_INTERVAL_MAX_HOURS,
    CODES_INTERVAL_MIN_HOURS, CODES_STATE_PATH,
)

CODES_API_URL = (
    "https://shminer.miraheze.org/w/api.php"
    "?action=parse&page=Codes&prop=wikitext&format=json&formatversion=2"
)
CODES_FETCH_TIMEOUT = 20.0
CODES_RETRY_SECONDS = 30 * 60          # 抓取/网络/账号/输入异常后的重试间隔
CODES_MAX_INVALID_ATTEMPTS = 3         # 同一码无效/输入失败上限，超过标 failed
CODES_STATE_VERSION = 1

# 码的最终状态：不再进游戏；condition / pending / invalid 下一轮重试
TERMINAL_STATUSES = ("redeemed", "already", "founder", "unknown", "failed")


def clamp_interval_hours(value) -> int:
    """把检查间隔（小时）规范到 1–24，非法值回默认 6。"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return CODES_INTERVAL_DEFAULT_HOURS
    return max(CODES_INTERVAL_MIN_HOURS, min(CODES_INTERVAL_MAX_HOURS, n))


# ---------------------------------------------------------------- 抓取与解析


def fetch_wikitext(timeout: float = CODES_FETCH_TIMEOUT) -> str:
    """请求 MediaWiki API 取 Codes 页 wikitext；失败抛异常由调用方兜底。"""
    from curl_cffi import requests

    resp = requests.get(CODES_API_URL, impersonate="chrome", timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError("wiki 返回 HTTP %d" % resp.status_code)
    data = resp.json()
    wikitext = ((data.get("parse") or {}).get("wikitext") or "")
    if not wikitext.strip():
        raise RuntimeError("wiki wikitext 为空")
    return wikitext


def _clean_wiki(text: str) -> str:
    """把奖励/条件单元格里的 wiki 标记清成可读纯文本。"""
    text = str(text or "")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<ref[^>]*/>", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"\{\{CollapsedDescription\|.*?\}\}", "", text,
                  flags=re.S | re.I)
    text = re.sub(r"\[\[File:[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\{\{Gems\|(\d+)\}\}", r"\1 Gems", text, flags=re.I)
    text = re.sub(r"\{\{[^}]*\}\}", "", text)
    text = re.sub(r"'''?", "", text)
    return " ".join(text.split()).strip()


def parse_reward_codes(wikitext: str) -> list[dict]:
    """只解析 == Reward Codes == 小节里的表格，返回码记录列表（保持原顺序）。

    每条：{"code", "reward", "requires"（无则空串）, "cloud_required"}。
    """
    text = str(wikitext or "")
    m = re.search(
        r"(?m)^==\s*Reward Codes\s*==\s*$(.*?)(?=^==\s*[^=].*?==\s*$|\Z)",
        text, flags=re.S)
    if not m:
        return []
    section = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S)
    out, seen = [], set()
    for line in section.splitlines():
        row = line.strip()
        if not row.startswith("|") or "{{Code|" not in row:
            continue
        cells = [cell.strip() for cell in row[1:].split("||")]
        if len(cells) < 2:
            continue
        cm = re.search(r"\{\{\s*Code\s*\|\s*([^}|]+?)\s*\}\}", cells[0])
        if not cm:
            continue
        code = cm.group(1).strip().upper()
        if not re.fullmatch(r"[A-Z]+", code) or code in seen:
            continue
        seen.add(code)
        requires = _clean_wiki(cells[2]) if len(cells) > 2 else ""
        if requires.upper() in ("NA", "N/A", "NONE", "-"):
            requires = ""
        cloud = len(cells) > 3 and _clean_wiki(cells[3]).lower() == "yes"
        out.append({
            "code": code,
            "reward": _clean_wiki(cells[1]),
            "requires": requires,
            "cloud_required": cloud,
        })
    return out


# ---------------------------------------------------------------- 提示文案分类


def classify_message(raw: str) -> str:
    """把游戏内提交兑换码后的提示文案归类。

    返回：empty / checking / success / invalid / already / founder / world /
    account / network / unknown。unknown 覆盖 wiki 说的「重复兑换随机梗句」
    等无法归类的正常回复，调用方按已处理记录。
    """
    text = " ".join(str(raw or "").upper().split())
    if not text:
        return "empty"
    if "CLAIMED CODE" in text:
        return "success"
    if "INVALID ENTRY" in text or "INVALIDENTRY" in text:
        return "invalid"
    if ("CHECKBOX ACCOUNT" in text or "MAKE ONE IN THE CLOUD" in text
            or "CODE HISTORY COULD NOT BE LOADED" in text
            or "FAILED TO CHECK CODES" in text
            or ("CHECKBOX" in text and "CLOUD" in text)):
        return "account"
    if ("CONNECTION TO SERVER LOST" in text
            or "PLEASE WAIT A MOMENT" in text
            or ("CONNECTION" in text and "SERVER" in text)):
        return "network"
    if ("ALREADY CLAIMED" in text or "ALREADY USED" in text
            or "YOU ALREADY CLAIMED" in text or "NO DOUBLE DIPPING" in text
            or "DOUBLE DIPPING" in text or "ONE PACK PER CUSTOMER" in text
            or "THX AGAIN FOR THE SUPPORT" in text
            or "YOU ENTER CODES HERE" in text
            or ("RUNECRAFT" in text and "XP" in text)
            or "NICE TRY" in text):
        return "already"
    if ("MUST BE A FOUNDER" in text or "REQUIRES FOUNDER" in text
            or "FOUNDER TIER" in text):
        return "founder"
    if "MUST HAVE REACHED WORLD" in text or "MUST REACH WORLD" in text:
        return "world"
    if "CHECKING CODE" in text or "CHECKING..." in text or text == "CHECKING":
        return "checking"
    return "unknown"


# ---------------------------------------------------------------- 本地状态文件


def default_codes_state() -> dict:
    return {
        "version": CODES_STATE_VERSION,
        "last_check_at": 0.0,
        "next_check_at": 0.0,
        "codes": {},
    }


def load_codes_state(path: str = CODES_STATE_PATH):
    """读状态文件，返回 (state, ok)；文件不存在算空状态 ok=True，损坏返回 ok=False。"""
    if not os.path.isfile(path):
        return default_codes_state(), True
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict) or not isinstance(raw.get("codes"), dict):
            raise ValueError("结构不符")
    except (OSError, ValueError):
        return default_codes_state(), False
    state = default_codes_state()
    for key in ("last_check_at", "next_check_at"):
        value = raw.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            state[key] = float(value)
    codes = {}
    for code, entry in raw["codes"].items():
        if not isinstance(code, str) or not isinstance(entry, dict):
            continue
        clean = dict(entry)
        clean["status"] = str(clean.get("status") or "pending")
        try:
            clean["attempts"] = max(0, int(clean.get("attempts") or 0))
        except (TypeError, ValueError):
            clean["attempts"] = 0
        codes[code.upper()] = clean
    state["codes"] = codes
    return state, True


def save_codes_state(state: dict, path: str = CODES_STATE_PATH) -> bool:
    """临时文件 + fsync + os.replace 原子写盘；失败返回 False。"""
    tmp = path + ".tmp"
    try:
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def select_candidates(codes: list[dict], state: dict) -> list[dict]:
    """按状态文件筛出待处理的 Reward Codes（保持 wiki 原顺序）。"""
    entries = (state or {}).get("codes") or {}
    out = []
    for item in codes or []:
        code = item.get("code") or ""
        entry = entries.get(code) or {}
        status = str(entry.get("status") or "")
        if status in TERMINAL_STATUSES:
            continue
        if (status == "invalid"
                and int(entry.get("attempts") or 0) >= CODES_MAX_INVALID_ATTEMPTS):
            continue
        out.append(item)
    return out


def format_clock(epoch: float) -> str:
    return time.strftime("%m-%d %H:%M", time.localtime(epoch))