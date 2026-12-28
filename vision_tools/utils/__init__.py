"""通用工具模块：图像读写（支持中文路径）、快照保存、视频处理、飞书/企业微信通知、结果可视化（规划中）等。

- imread / imwrite / save_snapshot / DEFAULT_SNAPSHOT_DIR: 图像读写与快照（image_io）
- video_to_frames / convert_to_mp4 / trim_start / burn_subtitle / video_to_srt / VideoError:
  视频抽帧、转码、裁剪、字幕烧录与语音转字幕（video，依赖外部 ffmpeg 命令；
  video_to_srt 另依赖可选库 faster-whisper，惰性导入）
- FeishuNotifier / FeishuError: 飞书通知（feishu，依赖可选库 pten，惰性导入）
- WecomNotifier / WecomError: 企业微信通知（wecom，依赖可选库 pten，惰性导入）
"""

from .feishu import FeishuError, FeishuNotifier
from .image_io import DEFAULT_SNAPSHOT_DIR, imread, imwrite, save_snapshot
from .video import (
    VideoError,
    burn_subtitle,
    convert_to_mp4,
    trim_start,
    video_to_frames,
    video_to_srt,
)
from .wecom import WecomError, WecomNotifier

__all__ = [
    "DEFAULT_SNAPSHOT_DIR",
    "FeishuError",
    "FeishuNotifier",
    "VideoError",
    "WecomError",
    "WecomNotifier",
    "burn_subtitle",
    "convert_to_mp4",
    "imread",
    "imwrite",
    "save_snapshot",
    "trim_start",
    "video_to_frames",
    "video_to_srt",
]
