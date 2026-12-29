"""示例：视频抽帧存为图片序列（只依赖 OpenCV，无需 ffmpeg）。

运行: python examples/video_frames.py [视频路径] [输出目录]
"""

import sys

if not getattr(__spec__, "parent", None):  # 无包上下文（脚本直跑）时导入
    import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py
import vision_tools as vt


def main():
    input_file = sys.argv[1] if len(sys.argv) > 1 else "input.mp4"
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "frames"

    # 每 5 帧存一张，文件名对应原视频帧号（000000.jpg, 000005.jpg, ...）
    paths = vt.utils.video_to_frames(input_file, output_dir, step=5)
    if not paths:
        print("没有保存任何帧")
        return
    print(f"已保存 {len(paths)} 张: {paths[0]} ... {paths[-1]}")


if __name__ == "__main__":
    main()
