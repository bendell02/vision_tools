"""视频文件处理：抽帧、转码 MP4、裁剪开头、烧录字幕、语音转字幕。

外部依赖分两类：

- **ffmpeg** 命令行工具（convert_to_mp4 / trim_start / burn_subtitle 需要）：
  系统级安装而非 pip（Windows: ``winget install ffmpeg``；Ubuntu:
  ``sudo apt install ffmpeg``）。调用前自动检测，缺失时抛 VideoError 并附安装提示
- **faster-whisper**（仅 video_to_srt 需要）：**可选依赖**，本模块惰性导入，
  未安装时仅在真正调用时报错，不影响 vision_tools 其他功能

抽帧（video_to_frames）只依赖 OpenCV，保存走 ``utils.image_io.imwrite``，
输出目录与中文路径均自动处理。
"""

import shutil
import subprocess
from pathlib import Path

import cv2

from ..logging_setup import logger
from .image_io import imwrite

# 抽帧存 jpg 的编码质量：视频本身有损压缩，95 足够且比 png 省空间
_JPEG_QUALITY_PARAMS = [cv2.IMWRITE_JPEG_QUALITY, 95]


class VideoError(RuntimeError):
    """ffmpeg/faster-whisper 缺失、视频无法打开或处理调用失败。"""


def _check_input(input_file):
    """校验输入文件存在并转为 Path。

    :raises FileNotFoundError: 文件不存在
    """
    path = Path(input_file)
    if not path.is_file():
        msg = f"输入文件不存在: {path}"
        raise FileNotFoundError(msg)
    return path


def _require_ffmpeg():
    """检查 ffmpeg 命令可用，缺失时给出可操作的安装提示。

    :raises VideoError: PATH 中找不到 ffmpeg
    """
    if shutil.which("ffmpeg") is None:
        msg = "未检测到 ffmpeg 命令，请先安装（Windows: winget install ffmpeg；Ubuntu: sudo apt install ffmpeg）"
        raise VideoError(msg)


def _run_ffmpeg(args):
    """执行 ffmpeg 命令（统一带 -y 覆盖已有输出），失败包装为 VideoError。

    :param args: ffmpeg 的参数列表（不含程序名与 -hide_banner/-nostats/-y 等默认选项），
        元素自动转 str
    :raises VideoError: ffmpeg 返回非零退出码，异常信息附 stderr 末尾摘要
    """
    # -hide_banner -nostats：stderr 只留警告/错误，避免长视频进度行刷屏并挤占报错摘要
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-y", *[str(a) for a in args]]
    logger.debug(f"执行: {' '.join(cmd)}")
    try:
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.CalledProcessError as e:
        tail = "\n".join((e.stderr or "").strip().splitlines()[-5:])
        msg = f"ffmpeg 执行失败（returncode={e.returncode}）:\n{tail}"
        raise VideoError(msg) from e


def convert_to_mp4(input_file, output_file, duration=None):
    """把视频转码为 H.264/AAC 编码的 MP4（libx264 + yuv420p，播放兼容性最好）。

    :param input_file: 输入视频路径（webm/mkv/avi/mov 等 ffmpeg 认识的格式均可）
    :param output_file: 输出 .mp4 路径（父目录不存在自动创建）
    :param duration: 只保留开头 N 秒，None 表示完整转码
    :return: 输出文件 Path
    :raises FileNotFoundError: 输入文件不存在
    :raises VideoError: ffmpeg 缺失或执行失败
    """
    src = _check_input(input_file)
    _require_ffmpeg()
    dst = Path(output_file)
    dst.parent.mkdir(parents=True, exist_ok=True)

    args = ["-i", src]
    if duration is not None:
        args += ["-t", duration]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", dst]

    logger.info(f"转码 MP4: {src} -> {dst}")
    _run_ffmpeg(args)
    return dst


def video_to_frames(
    input_file, output_dir, step=1, image_format="jpg", max_frames=None
):
    """将视频逐帧解析成图片，文件名对应视频中的原始帧号（000000.jpg, ...）。

    step>1 跳帧保存时文件名仍为原视频帧号；保存走 ``utils.imwrite``，
    输出目录不存在自动创建，中文路径可用。

    :param input_file: 输入视频路径
    :param output_dir: 图片保存目录
    :param step: 每隔 step 帧保存一张，1 表示逐帧保存
    :param image_format: 图片格式，"jpg" 或 "png"（视频本身有损压缩，默认 jpg 省空间）
    :param max_frames: 最多保存多少张，None 表示不限制（传值时必须 >= 1）
    :return: 保存的图片 Path 列表（按帧号升序）
    :raises FileNotFoundError: 输入文件不存在
    :raises ValueError: step、image_format 或 max_frames 不合法
    :raises VideoError: 视频无法打开
    """
    src = _check_input(input_file)
    if step < 1:
        msg = f"step 必须 >= 1，当前为: {step}"
        raise ValueError(msg)
    image_format = str(image_format).lower().lstrip(".")
    if image_format not in ("jpg", "jpeg", "png"):
        msg = f"不支持的图片格式: {image_format}（仅支持 jpg/jpeg/png）"
        raise ValueError(msg)
    if max_frames is not None and max_frames < 1:
        msg = f"max_frames 必须为 None 或 >= 1，当前为: {max_frames}"
        raise ValueError(msg)

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        cap.release()
        msg = f"无法打开视频: {src}"
        raise VideoError(msg)

    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    output_dir = Path(output_dir)
    info = f"抽帧: {src}（{total} 帧, {fps:.2f} fps, step={step}）-> {output_dir}"
    logger.info(info)

    params = _JPEG_QUALITY_PARAMS if image_format in ("jpg", "jpeg") else None
    saved = []
    frame_idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % step == 0:
                save_path = output_dir / f"{frame_idx:06d}.{image_format}"
                imwrite(save_path, frame, params)
                saved.append(save_path)
                if max_frames is not None and len(saved) >= max_frames:
                    break
            frame_idx += 1
    finally:
        cap.release()

    logger.info(f"抽帧完成: 共保存 {len(saved)} 张 -> {output_dir}")
    return saved


def trim_start(src, seconds, dst=None, reencode=True):
    """裁掉视频开头 seconds 秒（即从 seconds 处开始保留）。

    :param src: 输入视频路径
    :param seconds: 要裁掉的开头秒数
    :param dst: 输出路径，默认在原文件名后加 ``_trimmed`` 后缀（父目录不存在自动创建）
    :param reencode: True 重新编码，裁剪点精确到帧但较慢；False 直接复制流，
        极快且无损，但裁剪点会对齐到最近的关键帧，可能有偏差
    :return: 输出文件 Path
    :raises FileNotFoundError: 输入文件不存在
    :raises VideoError: ffmpeg 缺失或执行失败
    """
    src = _check_input(src)
    _require_ffmpeg()
    # 重编码固定用 H.264/AAC，默认输出改 .mp4 容器（.webm 等容器装不下 H.264）；流复制保持原扩展名
    suffix = ".mp4" if reencode else src.suffix
    dst = Path(dst) if dst else src.with_name(f"{src.stem}_trimmed{suffix}")
    dst.parent.mkdir(parents=True, exist_ok=True)

    # -ss 放在 -i 前：快速定位（按关键帧跳转），配合重编码时裁剪点仍精确
    args = ["-ss", seconds, "-i", src]
    if reencode:
        args += ["-c:v", "libx264", "-c:a", "aac"]
    else:
        args += ["-c", "copy", "-avoid_negative_ts", "make_zero"]
    args.append(dst)

    logger.info(f"裁剪开头 {seconds}s: {src} -> {dst}")
    _run_ffmpeg(args)
    return dst


def burn_subtitle(video, srt, output=None, font="Arial", font_size=24):
    """把 SRT 字幕烧录进视频（硬字幕）：视频流重编码，音频流直接复制。

    :param video: 输入视频路径
    :param srt: SRT 字幕文件路径
    :param output: 输出路径，默认在原文件名后加 ``_sub`` 后缀（父目录不存在自动创建）
    :param font: 字幕字体名
    :param font_size: 字幕字号
    :return: 输出文件 Path
    :raises FileNotFoundError: 视频或字幕文件不存在
    :raises VideoError: ffmpeg 缺失或执行失败
    """
    video = _check_input(video)
    srt = _check_input(srt)
    _require_ffmpeg()
    output = Path(output) if output else video.with_name(f"{video.stem}_sub.mp4")
    output.parent.mkdir(parents=True, exist_ok=True)

    # ffmpeg 的 subtitles 滤镜对路径里的特殊字符敏感，冒号需转义（如 Windows 盘符 D:）
    srt_path = srt.as_posix().replace(":", r"\:")
    style = f"FontName={font},FontSize={font_size},Outline=1,Shadow=0"
    vf = f"subtitles='{srt_path}':force_style='{style}'"
    args = ["-i", video, "-vf", vf, "-c:a", "copy", output]

    logger.info(f"烧录字幕: {video} + {srt} -> {output}")
    _run_ffmpeg(args)
    return output


def _format_srt_time(t):
    """秒数转 SRT 时间戳格式 ``HH:MM:SS,mmm``（毫秒四舍五入）。"""
    total_ms = round(t * 1000)
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _import_whisper():
    """惰性导入 faster-whisper，未安装时给出可操作的提示。"""
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        msg = "语音转字幕需要 faster-whisper 库，请先安装（pip install faster-whisper）"
        raise VideoError(msg) from e
    return WhisperModel


def video_to_srt(
    video,
    srt="subs.srt",
    model_size_or_path="small",
    language=None,
    device="cpu",
    compute_type="int8",
):
    """语音识别生成 SRT 字幕（依赖可选库 faster-whisper，惰性导入）。

    首次运行会自动从 HuggingFace 下载模型；离线环境可把
    ``model_size_or_path`` 指向本地模型目录。

    :param video: 输入视频/音频路径（faster-whisper 支持的格式均可）
    :param srt: 输出 SRT 文件路径，父目录不存在自动创建
    :param model_size_or_path: 模型大小（tiny < base < small < medium < large-v3，
        越大越准但越慢）或本地模型目录路径
    :param language: 指定语言代码（如 "zh"），None 表示自动检测
    :param device: 推理设备，如 "cpu" / "cuda" / "auto"
    :param compute_type: 推理精度，如 "int8" / "float16" / "auto"
    :return: 输出 SRT 文件 Path
    :raises FileNotFoundError: 输入文件不存在
    :raises VideoError: faster-whisper 未安装
    """
    src = _check_input(video)
    WhisperModel = _import_whisper()
    model = WhisperModel(model_size_or_path, device=device, compute_type=compute_type)
    msg = f"语音转写: {src}（model={model_size_or_path}, device={device}, compute_type={compute_type}）"
    logger.info(msg)

    segments, info = model.transcribe(str(src), language=language)
    logger.info(f"识别语言: {info.language}")

    srt = Path(srt)
    blocks = [
        f"{i}\n{_format_srt_time(seg.start)} --> {_format_srt_time(seg.end)}\n{seg.text.strip()}"
        for i, seg in enumerate(segments, 1)
    ]
    content = ("\n\n".join(blocks) + "\n") if blocks else ""
    srt.parent.mkdir(parents=True, exist_ok=True)
    srt.write_text(content, encoding="utf-8")
    logger.info(f"字幕已保存: {srt}")
    return srt
