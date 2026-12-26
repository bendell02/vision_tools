# 视频处理（utils.video）

视频文件处理工具：抽帧（OpenCV）、转码 MP4 / 裁剪开头 / 烧录字幕（外部 ffmpeg 命令）、语音转字幕（可选库 faster-whisper）。代码位于 `vision_tools/utils/video.py`，通过 `vt.utils.*` 访问。

与 camera 模块的分工：camera 负责**实时采集**（相机取流），本模块负责**视频文件**的离线处理。

## 依赖

| 功能 | 依赖 | 安装 |
|---|---|---|
| 抽帧 `video_to_frames` | 仅 OpenCV | 随 `requirements.txt` |
| 转码/裁剪/烧字幕 | **ffmpeg** 系统命令 | Windows: `winget install ffmpeg`；Ubuntu: `sudo apt install ffmpeg` |
| 语音转字幕 `video_to_srt` | **faster-whisper**（可选依赖，惰性导入） | `pip install faster-whisper` 或 `pip install -e ".[video]"` |

ffmpeg 在每次调用前自动检测，缺失时抛 `VideoError` 并附安装提示；faster-whisper 未安装不影响其他功能，仅调用 `video_to_srt` 时报错。

## 快速开始

```python
import vision_tools as vt

# 1) 抽帧：每 10 帧存一张，文件名对应原视频帧号（000000.jpg, 000010.jpg, ...）
paths = vt.utils.video_to_frames("input.mp4", "frames", step=10)

# 2) 转码为 MP4（H.264/AAC），播放器/剪辑软件兼容性最好
vt.utils.convert_to_mp4("input.webm", "output.mp4")            # 完整转码
vt.utils.convert_to_mp4("input.webm", "output.mp4", duration=30)  # 只保留前 30 秒

# 3) 裁掉开头 13 秒（默认输出 input_trimmed.mp4）
vt.utils.trim_start("input.mp4", 13)

# 4) 语音转字幕 + 烧录（完整工作流）
srt = vt.utils.video_to_srt("input.mp4", "subs.srt", language="zh")
vt.utils.burn_subtitle("input.mp4", srt)                       # 默认输出 input_sub.mp4
```

对应示例脚本：`examples/video_frames.py`、`examples/video_subtitle.py`。

## API 参考

### VideoError — 视频处理异常

ffmpeg / faster-whisper 缺失、视频无法打开、ffmpeg 执行失败（异常信息附 stderr 末尾摘要）统一抛 `VideoError`；输入文件不存在抛 `FileNotFoundError`。

### video_to_frames — 抽帧存图

`video_to_frames(input_file, output_dir, step=1, image_format="jpg", max_frames=None)`：将视频逐帧解析成图片，返回保存的 Path 列表（按帧号升序）。

- 文件名对应**原视频帧号**（`000000.jpg`, `000001.jpg`, ...），`step>1` 跳帧时依然如此，便于按帧号回查
- `image_format` 支持 `jpg`（默认，质量 95）/ `png`；保存走 `utils.imwrite`，输出目录自动创建、**中文路径可用**
- `max_frames` 限制最多保存张数（须为 None 或 >= 1），达到后立即停止读取

### convert_to_mp4 — 转码 MP4

`convert_to_mp4(input_file, output_file, duration=None)`：任意 ffmpeg 可识别的输入格式（webm/mkv/avi/mov 等）转 H.264/AAC 编码的 MP4（`libx264` + `yuv420p`），返回输出 Path。`duration` 非 None 时只保留开头 N 秒。输出文件的父目录不存在时自动创建（`trim_start` / `burn_subtitle` 显式指定输出路径时同样如此）。

### trim_start — 裁剪开头

`trim_start(src, seconds, dst=None, reencode=True)`：裁掉视频开头 `seconds` 秒，`dst` 缺省为原文件名加 `_trimmed` 后缀，返回输出 Path。

- `reencode=True`（默认）：重新编码（libx264/aac），裁剪点精确到帧，但较慢
- `reencode=False`：直接复制流（`-c copy`），极快且无损，但裁剪点对齐到最近的关键帧，可能有偏差

### burn_subtitle — 烧录字幕

`burn_subtitle(video, srt, output=None, font="Arial", font_size=24)`：把 SRT 字幕烧录进视频（硬字幕），视频流重编码、音频流直接复制，`output` 缺省为原文件名加 `_sub` 后缀，返回输出 Path。字幕路径中的冒号（如 Windows 盘符）已自动按 ffmpeg 滤镜语法转义。

### video_to_srt — 语音转字幕

`video_to_srt(video, srt="subs.srt", model_size_or_path="small", language=None, device="cpu", compute_type="int8")`：用 faster-whisper 做语音识别，生成 SRT 字幕文件，返回输出 Path。

- `model_size_or_path`：模型大小 `tiny < base < small < medium < large-v3`（越大越准但越慢），或本地模型目录路径（离线环境）
- 首次运行自动从 HuggingFace 下载模型
- `language=None` 自动检测语言，指定 `"zh"` 可跳过检测直接按中文识别
- `device` / `compute_type`：推理设备与精度，默认 CPU + int8（无显卡环境的稳妥组合），有 NVIDIA 显卡可用 `device="cuda", compute_type="float16"` 提速
