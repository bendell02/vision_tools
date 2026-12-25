"""通用工具模块：图像读写（支持中文路径）、快照保存、飞书通知、结果可视化（规划中）等。

- imread / imwrite / save_snapshot / DEFAULT_SNAPSHOT_DIR: 图像读写与快照（image_io）
- FeishuNotifier / FeishuError: 飞书通知（feishu，依赖可选库 pten，惰性导入）
"""

from .feishu import FeishuError, FeishuNotifier
from .image_io import DEFAULT_SNAPSHOT_DIR, imread, imwrite, save_snapshot

__all__ = [
    "DEFAULT_SNAPSHOT_DIR",
    "FeishuError",
    "FeishuNotifier",
    "imread",
    "imwrite",
    "save_snapshot",
]
