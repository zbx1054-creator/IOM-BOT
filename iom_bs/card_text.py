# -*- coding: utf-8 -*-
"""卡牌提示框文本解析与句式模板库。"""

import difflib
import re

def repair_card_drone_text(text, names):
    """Drone 升级句按「读到过的名字」重建，修 `Cha n Drone is` 这种拆字漏字。

    Drone 不止 Chain / Void / Prism，后面还会出现别的名字，所以名字不能写死；
    names 是运行时学到的名字集合（历史 card-shots 文件名 + 本次读对的句子）。
    只有名字模糊匹配得上才重建，匹配不上就返回 None —— 宁可记半句并提示缺字，
    也不猜一个可能不存在的名字。读不到结尾感叹号（裁剪被切）同样不重建。
    """
    t = (text or "").strip()
    upper = t.upper()
    if "DRONE" not in upper or "GRADE" not in upper or not names:
        return None
    m = re.search(r"Grade\s*([0-9]{1,4})\s*[!.,]", t, re.IGNORECASE)
    if not m:
        return None
    grade = m.group(1)
    letters = re.sub(r"[^A-Za-z]", "", t[:upper.find("DRONE")]).lower()
    if len(letters) < 2:
        return None
    best, score = "", 0.0
    for name in names:
        ratio = difflib.SequenceMatcher(None, letters, name.lower()).ratio()
        if ratio > score:
            best, score = name, ratio
    if score < 0.6:
        return None
    return "%s Drone is now Grade %s!" % (best, grade)


# ---------- 卡牌提示框句式解析 ----------
# 句式模板固定在代码里（见下方 DEFAULT_CARD_PATTERNS）；
# 读出来只做空白整理和句首裁剪，再按模板匹配，这里只做字段合法性校验和规范整句重建。
# 解析不通过就判「读取失败」去重读/记未识别，而不是把带垃圾的串写进日志。


def normalize_card_text(text):
    """OCR 出来的句子做空白整理和句首裁剪，再交给句式解析。"""
    t = re.sub(r"\s+", " ", (text or "").strip())
    m = re.search(r"(?:You found\b|You hit\b|Got:|You can now purchase\b)", t, re.IGNORECASE)
    if m and m.start() > 0:
        t = t[m.start():]          # 框上沿紧贴计时条时，句首会粘上 ld21h 这类杂字
    t = re.sub(r"(?:\s*!){2,}", "!", t)   # 游戏稀有提示会写 !!! / ! !，统一成单个 ! 再匹配模板
    return t.strip("'\"`´‘’“”|_~ \t")


def _card_roll_num(s):
    """校验 Rolled on 里的数值，返回 (规范文本, 数值)；支持整数、科学计数法和 k/m/b 后缀。"""
    s = (s or "").strip()
    if re.fullmatch(r"\d{1,12}", s):
        v = int(s)
        return str(v), v
    if re.fullmatch(r"\d+(?:\.\d+)?[eE]\d{1,3}", s):
        try:
            v = float(s)
        except ValueError:
            return None
        if v != v or v in (float("inf"), float("-inf")):
            return None
        return s.lower(), v
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kKmMbB])", s)
    if m:
        try:
            v = float(m.group(1)) * {"k": 1e3, "m": 1e6, "b": 1e9}[m.group(2).lower()]
        except ValueError:
            return None
        if v != v or v in (float("inf"), float("-inf")):
            return None
        return s.lower(), v
    return None


def _card_letter_count(s):
    return len(re.findall(r"[A-Za-z]", s or ""))


_CARD_BODY_RE = re.compile(r"[A-Za-z0-9 .'\-&]+")


def _card_clean_body(body):
    """去掉名字体里 OCR 误拆出的孤立单字母碎片（I / r 等，a/x 保留）。"""
    parts = (body or "").strip().split()
    return " ".join(
        p for p in parts
        if not (len(p) == 1 and p.isalpha()
                and p.lower() not in _CARD_SINGLE_LETTER_WORDS))


def _card_canon_from_groups(kind, vals, text):
    """按模板捕获到的字段做合法性校验并重建规范整句；非内置类型原样返回 text。"""
    try:
        if kind == "drone":
            if len(vals) < 2 or vals[0] is None or vals[1] is None:
                return None
            name = vals[0].strip()
            grade = int(vals[1])
            if not (1 <= grade <= 9999) or _card_letter_count(name) < 2:
                return None
            return "%s Drone is now Grade %d!" % (name, grade)
        if kind in ("got", "found"):
            if len(vals) < 3 or any(v is None for v in vals[:3]):
                return None
            body = _card_clean_body(vals[0])
            if not _CARD_BODY_RE.fullmatch(body):
                return None
            st = "Infernal" if kind == "got" else "Polychrome"
            n, tot = int(vals[1]), int(vals[2])
            if tot != 10 or not (1 <= n <= 10) or _card_letter_count(body) < 2:
                return None
            tail = ""
            if len(vals) >= 5 and vals[3] is not None and vals[4] is not None:
                ra, rb = _card_roll_num(vals[3]), _card_roll_num(vals[4])
                if not ra or not rb or rb[1] < 1:
                    return None
                tail = " Rolled on: %s/%s" % (ra[0], rb[0])
            if kind == "got":
                return "Got: %s %s Shard! (%d/%d)%s" % (body, st, n, tot, tail)
            return "You found a %s %s Shard! (%d/%d)%s" % (body, st, n, tot, tail)
        if kind == "card":
            if not vals or vals[0] is None:
                return None
            body = _card_clean_body(vals[0])
            if not _CARD_BODY_RE.fullmatch(body) or _card_letter_count(body) < 2:
                return None
            return "You found the %s Card!" % body
        if kind == "level":
            if len(vals) < 4 or any(v is None for v in vals[:4]):
                return None
            what = vals[0].strip()
            lv = int(vals[1])
            ra, rb = _card_roll_num(vals[2]), _card_roll_num(vals[3])
            if not ra or not rb or rb[1] < 1 or not (1 <= lv <= 999) or _card_letter_count(what) < 2:
                return None
            lucky = (vals[4] if len(vals) > 4 and vals[4] else "").strip()
            tail = ""
            if lucky:
                low = re.sub(r"\s+", " ", lucky).strip().rstrip("!").strip().lower()
                tails = {
                    "very lucky": " Very lucky!",
                    "lucky": " Lucky!",
                    "unlucky": " Unlucky!",
                    "wow": " Wow!",
                    "hacks": " Hacks!",
                    "top 0.01%": " Top 0.01%!",
                    "ouch": " Ouch",
                }
                if low not in tails:
                    return None
                tail = tails[low]
            return "%s Level %d! Rolled on: %s/%s%s" % (what, lv, ra[0], rb[0], tail)
        if kind == "jackpot":
            if len(vals) == 2:
                if any(v is None for v in vals[:2]):
                    return None
                reward = vals[1].strip()
                if _card_letter_count(reward) < 2:
                    return None
                return "You hit the 1 in %s Founder Jackpot for a %s!" % (
                    vals[0], reward)
            if len(vals) < 3 or any(v is None for v in vals[:3]):
                return None
            reward = vals[2].strip()
            if _card_letter_count(reward) < 2:
                return None
            return "You hit the 1 in %s Founder Jackpot for %sx %s!" % (
                vals[0], vals[1], reward)
        if kind == "relic":
            if len(vals) < 2 or vals[0] is None or vals[1] is None:
                return None
            title = vals[0].strip()
            if _card_letter_count(title) < 2:
                return None
            return "%s! +%s Relics!" % (title, vals[1])
    except (ValueError, TypeError, IndexError):
        return None
    return text


def parse_card_text(text):
    """把一句提示框文字解析成 (规范整句, 类型)；解析不了返回 None。

    模板固定在代码里的 DEFAULT_CARD_PATTERNS；
    规范整句用于写日志和截图文件名，字段值做合法性校验：n/10 在 1~10 之间、
    分数分母非 0、等级在规定范围；带多余尾巴/缺字段的串都过不了。
    """
    t = normalize_card_text(text)
    if not t:
        return None
    for kind, pat in load_card_patterns():
        m = pat.match(t)
        if not m:
            continue
        canon = _card_canon_from_groups(kind, m.groups(), t)
        if canon is None:
            continue
        return canon, kind
    return None


# ---------- 句式解析通过后的结构校验（不依赖词库） ----------
# 1. Tier 后面必须紧跟 1~4 的数字（`Tier Common` 这种漏了数字的直接作废）；
# 2. 句子里不能出现单字母碎片（`Rune e` 这种 OCR 残字），常见的 a / x 除外；
# 3. 科学计数法数字（如 8.19e5）和带 k/m/b 后缀的数值（如 170k、1.38m）
#    整段跳过，不把其中的 e5/k/m 当成单词。
_CARD_SINGLE_LETTER_WORDS = {"a", "x"}


def card_structure_check(canon, kind):
    """结构校验：返回 (是否通过, 拦截原因)。"""
    if kind in ("got", "found", "card") and re.search(r"\bTier(?:\b|\d)", canon):
        tm = re.search(r"\bTier\s*(\d+)", canon)
        if not tm:
            return False, "Tier 后缺数字：%s" % canon
        if tm.group(1) not in ("1", "2", "3", "4"):
            return False, "Tier 后数字不在 1~4：%s" % canon
    word_src = re.sub(
        r"(?<![A-Za-z0-9])\d+(?:\.\d+)?(?:[eE]\d{1,3}|[kKmMbB])(?![A-Za-z0-9])",
        " ", canon)
    for w in re.findall(r"[A-Za-z][A-Za-z0-9']*", word_src):
        low = w.lower()
        if len(low) == 1 and low not in _CARD_SINGLE_LETTER_WORDS:
            return False, "单字母碎片：%s" % w
    return True, ""


# ---------- 卡牌提示框句式模板（内置在代码里） ----------
# 每条一句「类型 | 模板」，固定在 DEFAULT_CARD_PATTERNS。
# 模板占位符：{num}=数字、{rnum}=整数/科学计数法/带 k/m/b 后缀数值、{amt}=带逗号的数字、{name}=名字、{word}=单个词、{text}=任意短语；
# 可选片段写 [ ... ]（可嵌套）；二选一写 {Infernal|Polychrome} 这种形式。
# 内置类型（drone/got/found/card/level/jackpot/quest/Gifts/UltraStonks/LegendaryFish/PetSkin）的字段校验和规范整句重建在代码里；
# 对不上任何模板的句子不写正式日志，留给「文字未识别 + 截图」流程。
_CARD_PATTERNS_CACHE = []
_CARD_TEMPLATE_PLACEHOLDERS = {
    "num": r"\d{1,9}",
    "rnum": r"(?:\d+(?:\.\d+)?[eE]\d{1,3}|\d+(?:\.\d+)?[kKmMbB]|\d{1,12})",
    "amt": r"[\d,]+",
    "name": r"[A-Za-z][A-Za-z0-9 .'-]{0,30}?",
    "word": r"[A-Za-z][A-Za-z0-9']*",
    "text": r".+?",
}
_CARD_TEMPLATE_PUNCT = "!?:;,./()+-"
DEFAULT_CARD_PATTERNS = (
    "drone | {name} Drone is now Grade {num}!\n"
    "got | Got: {text} Infernal Shard! ({num}/{num})[ Rolled[ on][:] {rnum}/{rnum}]\n"
    "found | You found [a ]{text} Poly[chrome] Shard! ({num}/{num})[ Rolled[ on][:] {rnum}/{rnum}]\n"
    "card | You found the {text} Card!\n"
    "level | {name} Level {num}! Rolled on: {rnum}/{rnum}[ {Very Lucky!|Lucky!|Unlucky!|Wow!|Hacks!|Top 0.01%!|Ouch}]\n"
    "jackpot | You hit the 1 in {num} Founder Jackpot for {num}x {name}!\n"
    "jackpot | You hit the 1 in {num} Founder Jackpot for a {name}!\n"
    "quest | {name} Pet Quest Rank Up! ({num}/{num})\n"
    "Gifts | You got 100 Gifts from a Freebie! Nice!\n"
    "UltraStonks | Ultra Stonks! +{amt} {Gems|Relics|Item Chests}!\n"
    "LegendaryFish | You Found A Legendary Fish: {name}\n"
    "PetSkin | You can now purchase the {name} Pet [Quest ]Skin!\n"
)


def _compile_card_template(template):
    """把模板串编译成正则（每个占位符/二选一都留一个捕获组）；非法模板返回 None。"""
    tpl = (template or "").strip()
    if not tpl:
        return None
    pos = 0

    def parse_block(stop):
        nonlocal pos
        out = []
        while pos < len(tpl):
            ch = tpl[pos]
            if stop and ch == stop:
                pos += 1
                return "".join(out)
            if ch == "[":
                pos += 1
                inner = parse_block("]")
                if inner is None:
                    return None
                out.append("(?:" + inner + ")?")
            elif ch == "]":
                return None
            elif ch == "{":
                end = tpl.find("}", pos + 1)
                if end < 0:
                    return None
                body = tpl[pos + 1:end].strip()
                pos = end + 1
                if "|" in body:
                    alts = []
                    for alt in body.split("|"):
                        words = alt.strip().split()
                        if words:
                            alts.append(r"\s+".join(re.escape(w) for w in words))
                    if not alts:
                        return None
                    out.append("(" + "|".join(alts) + ")")
                else:
                    key = body.lower()
                    if key not in _CARD_TEMPLATE_PLACEHOLDERS:
                        return None
                    out.append("(" + _CARD_TEMPLATE_PLACEHOLDERS[key] + ")")
            elif ch.isspace():
                while pos < len(tpl) and tpl[pos].isspace():
                    pos += 1
                out.append(r"\s+")
            elif ch in _CARD_TEMPLATE_PUNCT:
                pos += 1
                out.append(r"\s*" + re.escape(ch) + r"\s*")
            else:
                out.append(re.escape(ch))
                pos += 1
        if stop:
            return None
        return "".join(out)

    body = parse_block(None)
    if body is None:
        return None
    try:
        return re.compile("^" + body + "$", re.IGNORECASE)
    except re.error:
        return None


def load_card_patterns():
    """返回 [(kind, compiled)]；句式模板固定在代码里，首次调用时编译并缓存。"""
    if _CARD_PATTERNS_CACHE:
        return _CARD_PATTERNS_CACHE
    for line in DEFAULT_CARD_PATTERNS.splitlines():
        s = line.strip()
        if not s or "|" not in s:
            continue
        kind, tpl = [x.strip() for x in s.split("|", 1)]
        if not kind or not tpl:
            continue
        pat = _compile_card_template(tpl)
        if pat is not None:
            _CARD_PATTERNS_CACHE.append((kind, pat))
    return _CARD_PATTERNS_CACHE
