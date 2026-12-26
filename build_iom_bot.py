# -*- coding: utf-8 -*-
"""IOM-BOT v1.01 一键装依赖与打包脚本（兼容 RapidOCRLite 与标准 rapidocr + onnxruntime）。"""

import importlib.util
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(cmd, check=True):
    print(">>>", " ".join(str(c) for c in cmd))
    return subprocess.run(cmd, cwd=str(ROOT), check=check)


def main():
    os.chdir(ROOT)
    print("=" * 60)
    print("  IOM-BOT v1.01 一键安装依赖并打包 EXE")
    print(f"  当前目录: {ROOT}")
    print(f"  Python:   {sys.executable} ({sys.version.split()[0]})")
    print("=" * 60)
    print()

    if not (ROOT / "tools" / "pack_entry.py").is_file():
        print("[错误] 未找到 tools\\pack_entry.py，请把文件放到 IOM-BS-BOT 根目录再运行。")
        return 1
    if not (ROOT / "iom_bs" / "assets" / "app.ico").is_file():
        print("[错误] 未找到 iom_bs\\assets\\app.ico，请确认源码目录完整。")
        return 1

    # 1. 安装/校验依赖（加入 onnxruntime，确保标准 rapidocr 可正常推理）
    pkgs = [
        "PySide6-Essentials",
        "opencv-python",
        "numpy",
        "pillow",
        "rapidocr",
        "onnxruntime",
        "curl_cffi",
        "pyinstaller",
    ]
    print("[1/4] 正在校验/安装运行与打包依赖...")
    res = run(
        [sys.executable, "-m", "pip", "install", *pkgs, "-i", "https://pypi.tuna.tsinghua.edu.cn/simple"],
        check=False,
    )
    if res.returncode != 0:
        print("[提示] 清华源未完全成功，改用官方源重试...")
        res = run([sys.executable, "-m", "pip", "install", *pkgs], check=False)
        if res.returncode != 0:
            print("[错误] 依赖安装失败，请截图上方报错。")
            return 1

    # 2. 定位 rapidocr 目录并探测推理后端
    spec = importlib.util.find_spec("rapidocr")
    if not spec or not spec.submodule_search_locations:
        print("[错误] 无法定位 rapidocr 包目录。")
        return 1
    rapidocr_dir = Path(spec.submodule_search_locations[0])
    print(f"\n[2/4] 已定位 rapidocr 目录: {rapidocr_dir}")

    has_lite_dll = (rapidocr_dir / "rapidocrlite.dll").is_file()
    print(f"      推理后端: {'RapidOCRLite (rapidocrlite.dll)' if has_lite_dll else '标准 rapidocr + onnxruntime'}")

    # 优雅关闭旧 IOM-BOT.exe（不动模拟器）
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-Process -Name 'IOM-BOT' -ErrorAction SilentlyContinue | ForEach-Object { $_.CloseMainWindow() | Out-Null }",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1)

    # 3. 组装 PyInstaller 命令
    pyi_cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "IOM-BOT",
        "--icon",
        str(ROOT / "iom_bs" / "assets" / "app.ico"),
        "--add-data",
        f"{ROOT / 'iom_bs' / 'assets'};.",
        "--collect-all",
        "curl_cffi",
        "--paths",
        ".",
    ]

    for fname in ("rapidocrlite.dll", "config.yaml", "default_models.yaml"):
        fpath = rapidocr_dir / fname
        if fpath.is_file():
            pyi_cmd.extend(["--add-data", f"{fpath};rapidocr"])

    if not has_lite_dll:
        pyi_cmd.extend(["--collect-all", "onnxruntime"])

    pyi_cmd.append(str(ROOT / "tools" / "pack_entry.py"))

    print("\n[3/4] 正在打包 IOM-BOT.exe（预计 1~3 分钟，请勿关闭窗口）...")
    res = run(pyi_cmd, check=False)
    if res.returncode != 0:
        print("[错误] PyInstaller 打包失败，已保留 build\\ 和 dist\\ 供排障。")
        return 1

    # 4. 复制产物到根目录
    print("\n[4/4] 正在将 IOM-BOT.exe 与 _internal\\ 复制到项目根目录...")
    dist_dir = ROOT / "dist" / "IOM-BOT"
    try:
        shutil.copy2(dist_dir / "IOM-BOT.exe", ROOT / "IOM-BOT.exe")
    except Exception as exc:
        print(f"[错误] 复制 IOM-BOT.exe 失败：{exc}")
        return 1

    rc = subprocess.run(
        ["robocopy", str(dist_dir / "_internal"), str(ROOT / "_internal"), "/MIR", "/NFL", "/NDL", "/NJH", "/NJS"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode
    if rc >= 8:
        print(f"[错误] 同步 _internal\\ 失败（robocopy 返回码 {rc}）。")
        return 1

    # 清理过渡文件
    for folder in ("build", "dist"):
        shutil.rmtree(ROOT / folder, ignore_errors=True)
    spec_file = ROOT / "IOM-BOT.spec"
    if spec_file.is_file():
        spec_file.unlink(missing_ok=True)

    print("\n" + "=" * 60)
    print("  打包完成！")
    print("  根目录已生成: IOM-BOT.exe 与 _internal\\")
    print("  现在可以直接双击 IOM-BOT.exe 启动软件并调整设置了。")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
