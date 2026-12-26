"""图像读写工具：绕过 cv2.imread/imwrite 在 Windows 下不支持中文路径的问题。

实现方式：读用 ``np.fromfile`` + ``cv2.imdecode``，写用 ``cv2.imencode`` + ``ndarray.tofile``。
"""

from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

# 截图默认保存目录：save_snapshot 的默认值，也是各预览模块缺省配置的兜底
DEFAULT_SNAPSHOT_DIR = "snapshots"


def imread(path, flags=cv2.IMREAD_COLOR):
    """读取图像，支持中文路径。

    :param path: 图像文件路径
    :param flags: cv2 读取标志，默认 IMREAD_COLOR
    :return: BGR ndarray；文件存在但无法解码时返回 None
    :raises FileNotFoundError: 文件不存在
    """
    data = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(data, flags)


def imwrite(path, img, params=None):
    """保存图像，支持中文路径；父目录不存在时自动创建。

    :param path: 目标文件路径，扩展名决定编码格式（无扩展名时按 .png 处理）
    :param img: BGR ndarray
    :param params: cv2 编码参数列表（如 ``[cv2.IMWRITE_JPEG_QUALITY, 95]``），
        None 表示用编码器默认值
    :return: True
    :raises OSError: 编码失败
    """
    path = Path(path)
    ext = path.suffix or ".png"
    ok, buf = cv2.imencode(ext, img, params or [])
    if not ok:
        raise OSError(f"图像编码失败: {ext}")
    path.parent.mkdir(parents=True, exist_ok=True)
    buf.tofile(str(path))
    return True


def save_snapshot(img, snapshot_dir=DEFAULT_SNAPSHOT_DIR):
    """把帧保存为带时间戳的快照文件，返回文件 Path。

    文件名形如 ``snap_20260101_120000_123.png``（毫秒精度降低同秒冲突）。
    """
    # 文件名取本地 naive 时间即可，刻意不传 tz
    name = datetime.now().strftime("snap_%Y%m%d_%H%M%S_%f")[:-3] + ".png"  # noqa: DTZ005
    path = Path(snapshot_dir) / name
    imwrite(path, img)
    return path
