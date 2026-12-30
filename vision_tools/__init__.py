"""vision_tools —— 基于 Python + OpenCV 的机器视觉工具库。

子模块:
    processing: 通用图像处理（灰度化、滤波、边缘检测、形态学、颜色空间转换、阈值分割等），规划中
    camera:     相机采集（USB 相机取流，预留工业相机 SDK 接口）
    utils:      通用工具（图像读写（支持中文路径）、视频处理（抽帧/转码/裁剪/字幕）、
                飞书/企业微信通知、结果可视化（规划中）等）

顶层接口:
    logger / setup_logging / DEFAULT_LOG_PATH: 包级日志（logging_setup），
    彩色控制台 + 轮转文件，import 即生效，配置与细节见 docs/logging.md
"""

# 日志先于子模块初始化，保证后续 import 与运行期的日志都进入统一 handler
from .logging_setup import DEFAULT_LOG_PATH, logger, setup_logging

from . import camera, processing, utils

__version__ = "0.1.2"

__all__ = [
    "DEFAULT_LOG_PATH",
    "__version__",
    "camera",
    "logger",
    "processing",
    "setup_logging",
    "utils",
]
