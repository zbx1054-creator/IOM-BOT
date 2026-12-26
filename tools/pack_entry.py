# -*- coding: utf-8 -*-
"""打包入口：PyInstaller 从静态 import 收集整个 iom_bs 包。

源码运行用 `python -m iom_bs`；打包版入口由本文件进入 `iom_bs.__main__.main`。
"""

import os
import sys

# 本文件在 tools\ 下，把项目根目录加进 sys.path 才能 import iom_bs
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from iom_bs.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())