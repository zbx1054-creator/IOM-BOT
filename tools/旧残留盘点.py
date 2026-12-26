# -*- coding: utf-8 -*-
"""旧残留只读盘点（开发期工具，运行时不依赖）。

只报告不改文件，列出疑似旧残留供人工确认：
1. config.json 里没有任何源码字符串读取的配置键；
2. templates\\ 下没有被源码引用的模板，以及源码引用了但不存在的模板；
3. 源码里定义了但没有任何引用的函数 / 方法 / 类 / 模块级常量；
4. 旧版残留：旧软件名、旧 GUI 依赖、旧快捷键等；
5. 文档疑似过时点：不存在的模板名、漏写的脚本、对不上的数量。

用法：py -3.14 tools\\旧残留盘点.py
"""
import ast
import io
import json
import re
import tokenize
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "iom_bs"
TPL_DIR = ROOT / "templates"
CONFIG_PATH = ROOT / "config.json"
DOCS = [ROOT / "README.md", ROOT / "使用说明.md", ROOT / "docs" / "技术说明.md"]
# 目录整体加载、文件名是数据键（字模）的目录，不做单文件引用检查
WHOLESALE_TPL_DIRS = {"digits", "LootbugCounterDigits", "essence"}
IMG_EXTS = (".png", ".jpg", ".jpeg", ".bmp")
# Qt 事件/虚函数重写：子类实现、由框架回调，不算无人引用
QT_OVERRIDES = {
    "paintEvent", "resizeEvent", "moveEvent", "closeEvent", "showEvent",
    "hideEvent", "enterEvent", "leaveEvent", "changeEvent", "eventFilter",
    "mousePressEvent", "mouseMoveEvent", "mouseReleaseEvent",
    "mouseDoubleClickEvent", "keyPressEvent", "keyReleaseEvent",
    "contextMenuEvent", "wheelEvent", "dragEnterEvent", "dragMoveEvent",
    "dropEvent", "sizeHint", "minimumSizeHint", "hasHeightForWidth",
    "heightForWidth", "focusInEvent", "focusOutEvent",
}
# 旧版残留关键词（新源码里出现算疑似没清干净）
LEGACY_WORDS = (
    "IdleObeliskMiner", "Idle Obelisk Miner 助手", "customtkinter",
    "pystray", "tkinter", "hotkey", "F9", "F10", "F11",
)


def load_sources():
    return {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
            for p in sorted(SRC_DIR.rglob("*.py"))}


def walk_dict_paths(obj, prefix=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield prefix + (k,), v
            yield from walk_dict_paths(v, prefix + (k,))
    elif isinstance(obj, list):
        for v in obj:
            if isinstance(v, (dict, list)):
                yield from walk_dict_paths(v, prefix + ("[]",))


def check_config_keys(cfg, src_text):
    out = []
    for path, _ in walk_dict_paths(cfg):
        key = path[-1]
        if key == "[]":
            continue
        if len(path) == 3 and path[0] == "scripts" and path[1] == "items":
            continue  # 脚本名是 items 的键，由 ITEM_NAMES 校验
        k = re.escape(key)
        pattern = (
            rf'\.get\(\s*["\']{k}["\']'
            rf'|\.{k}\b'
            rf'|\[\s*["\']{k}["\']\s*\]'
            rf'|["\']{k}["\']\s+in\s+'
            rf'|\bsetdefault\(\s*["\']{k}["\']'
        )
        if not re.search(pattern, src_text):
            out.append(".".join(path))
    return sorted(set(out))


def all_template_files():
    return [p for p in TPL_DIR.rglob("*") if p.is_file() and p.suffix.lower() in IMG_EXTS]


def check_templates(src_text, cfg_text):
    corpus = src_text + "\n" + cfg_text
    unused = []
    for p in sorted(all_template_files()):
        rel = p.relative_to(TPL_DIR)
        if rel.parts[0] in WHOLESALE_TPL_DIRS:
            continue
        stem = p.stem
        if stem in corpus:
            continue
        # 「Bauble（G）」这类金色版由形状名 + 后缀拼出，检查形状名与后缀即可
        base = re.sub(r"[（(]G[）)]$", "", stem)
        if base != stem and base in corpus and "（G）" in corpus:
            continue
        unused.append(str(rel))
    existing_stems = {p.stem for p in all_template_files()}
    missing = []
    for m in re.finditer(r'["\']([^"\'\n]+)\.(?:png|jpg|jpeg|bmp)["\']', src_text):
        stem = os_path_basename(m.group(1))
        if stem not in existing_stems:
            missing.append("%s.png" % stem)
    return unused, sorted(set(missing))


def os_path_basename(path):
    return re.split(r"[\\/]", path)[-1]


def token_name_counts(sources):
    counts = Counter()
    for text in sources.values():
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.NAME:
                counts[tok.string] += 1
    return counts


def _is_protocol(node):
    return any("Protocol" in ast.unparse(base) for base in node.bases)


def check_dead_code(sources):
    counts = token_name_counts(sources)
    out = []
    for fname, text in sources.items():
        tree = ast.parse(text, filename=fname)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and _is_protocol(node):
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = node.name
                if name.startswith("__") or name == "main" or name in QT_OVERRIDES:
                    continue
                if counts[name] <= 1:
                    out.append(f"{fname}:{node.lineno} 函数/方法 {name}")
            elif isinstance(node, ast.ClassDef):
                if counts[node.name] <= 1:
                    out.append(f"{fname}:{node.lineno} 类 {node.name}")
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (isinstance(target, ast.Name) and target.id.isupper()
                            and counts[target.id] <= 1):
                        out.append(f"{fname}:{node.lineno} 常量 {target.id}")
    return out


def check_legacy(sources):
    out = []
    for fname, text in sources.items():
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for word in LEGACY_WORDS:
                if word in line:
                    out.append(f"{fname}:{lineno} 疑似旧版残留「{word}」：{line.strip()[:80]}")
    return out


def check_docs(sources, cfg):
    out = []
    m = re.search(r"ITEM_NAMES\s*=\s*\[([^\]]+)\]",
                  sources.get("iom_bs\\config.py", sources.get("iom_bs/config.py", "")), re.S)
    item_names = re.findall(r'"([^"]+)"', m.group(1)) if m else []
    actual_py = len(list(SRC_DIR.rglob("*.py")))
    tpl_names = {p.name for p in all_template_files()}
    for doc in DOCS:
        if not doc.is_file():
            out.append(f"{doc.relative_to(ROOT)} 不存在")
            continue
        text = doc.read_text(encoding="utf-8")
        rel = doc.relative_to(ROOT)
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.startswith("| v"):  # 版本历史行允许提到已删除的旧名字
                continue
            for name in re.findall(r"[A-Za-z0-9_&（）()][A-Za-z0-9_&（）() \-]*\.png", line):
                name = name.strip()
                if name in tpl_names or (ROOT / "docs" / name).exists() or (ROOT / name).exists():
                    continue
                out.append(f"{rel}:{lineno} 提到的模板不存在：{name}")
        for name in item_names:
            if name not in text:
                out.append(f"{rel} 没有提到脚本：{name}")
        for num in re.findall(r"(\d+)\s*个可配置子脚本", text):
            if int(num) != len(item_names):
                out.append(f"{rel} 写的子脚本数 {num}，实际 {len(item_names)}")
        for num in re.findall(r"(\d+)\s*个运行时", text):
            if int(num) != actual_py:
                out.append(f"{rel} 写的运行时源码数 {num}，实际 {actual_py}")
    return out


def print_section(title, items):
    print(f"\n## {title}（{len(items)}）")
    if not items:
        print("  （未发现）")
    for it in items:
        print(f"  - {it}")


def main():
    sources = load_sources()
    src_text = "\n".join(sources.values())
    cfg_text = CONFIG_PATH.read_text(encoding="utf-8") if CONFIG_PATH.is_file() else "{}"
    cfg = json.loads(cfg_text)

    print_section("配置键疑似无人读取", check_config_keys(cfg, src_text))
    unused_tpl, missing_tpl = check_templates(src_text, cfg_text)
    print_section("模板疑似无人引用", unused_tpl)
    print_section("源码引用了不存在的模板", missing_tpl)
    print_section("源码疑似未使用的函数 / 方法 / 类 / 常量", check_dead_code(sources))
    print_section("旧版残留（旧名称 / 旧依赖 / 旧快捷键）", check_legacy(sources))
    print_section("文档疑似过时点", check_docs(sources, cfg))
    print("\n只读盘点完成，未修改任何文件。")


if __name__ == "__main__":
    main()