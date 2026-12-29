"""示例引导：把仓库根插入 ``sys.path[0]``，让示例免安装直接运行（源码树优先于已安装的包）。

示例在顶部、``import vision_tools`` 之前写：

    if not getattr(__spec__, "parent", None):
        import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py

``python -m examples.xxx``时守卫不触发，也无需本模块。
"""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
