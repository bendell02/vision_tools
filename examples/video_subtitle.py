"""示例：ffmpeg 视频处理工作流——转码、裁剪、语音转字幕并烧录。

依赖: 系统 ffmpeg 命令；语音转字幕另需 pip install faster-whisper。
运行: python examples/video_subtitle.py [视频路径]
"""

import sys
from pathlib import Path

if not getattr(__spec__, "parent", None):  # 无包上下文（脚本直跑）时导入
    import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py
import vision_tools as vt


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "input.mp4")

    # 1) 转码为 MP4（H.264/AAC），播放器/剪辑软件兼容性最好
    mp4 = vt.utils.convert_to_mp4(src, src.with_name(f"{src.stem}_converted.mp4"))
    print(f"转码完成: {mp4}")

    # 2) 裁掉开头 5 秒（重编码，裁剪点精确到帧）
    trimmed = vt.utils.trim_start(mp4, 5)
    print(f"裁剪完成: {trimmed}")

    # 3) 语音转字幕（首次运行自动下载 whisper 模型，离线可指向本地模型目录）
    srt = vt.utils.video_to_srt(
        trimmed, "subs.srt", model_size_or_path="small", language="zh"
    )
    print(f"字幕生成: {srt}")

    # 4) 把字幕烧录进视频
    output = vt.utils.burn_subtitle(trimmed, srt)
    print(f"烧录完成: {output}")


if __name__ == "__main__":
    main()
