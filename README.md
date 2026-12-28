# vision_tools

[English](README.en.md) | 简体中文

一个基于 **Python + OpenCV** 的机器视觉工具库，聚焦**通用图像处理**与**相机采集**，为视觉项目开发提供开箱即用的常用功能封装。

> ⚠️ 项目处于早期开发阶段，目录结构与 API 可能会调整，欢迎参与共建。


## 📁 目录结构

```
vision_tools/
├── vision_tools/            # 源码包
│   ├── __init__.py
│   ├── config.py            # 配置加载（vision_tools.yaml）
│   ├── logging_setup.py     # 包级日志（彩色控制台 + 轮转文件）
│   ├── processing/          # 图像处理模块（开发中）
│   ├── camera/              # 相机采集（抓帧/弹窗/网页预览）
│   └── utils/               # 通用工具（中文路径图像读写、快照、视频处理、飞书/企微通知）
├── examples/                # 使用示例
├── tests/                   # 单元测试（不依赖真实相机与网络）
├── docs/                    # 文档
├── requirements.txt         # 运行时依赖列表
├── pyproject.toml           # 打包配置
├── vision_tools_example.yaml # 配置示例（复制为 vision_tools.yaml 使用；运行配置可能含密钥，已 gitignore）
└── README.md
```

## 🔧 环境要求

- Python >= 3.9
- OpenCV >= 4.5（`opencv-python`）
- NumPy、PyYAML
- 可选：[pten](https://gitee.com/bendell02/pten)（网页预览的"发送到飞书/企微"功能，本机源码安装）
- 可选：ffmpeg 系统命令（视频转码/裁剪/字幕烧录，`winget install ffmpeg` 或 `sudo apt install ffmpeg`）
- 可选：faster-whisper（视频语音转字幕，`pip install faster-whisper` 或 `pip install -e ".[video]"`）

## 🚀 安装

```bash
# 克隆仓库
git clone https://gitee.com/bendell02/vision_tools.git
cd vision_tools

# 安装运行时依赖
pip install -r requirements.txt

# 以可编辑模式安装（便于开发调试）
pip install -e .

# 需要运行测试时，安装开发依赖（含 pytest）
pip install -e ".[dev]"

# 可选：视频语音转字幕所需的 faster-whisper
pip install -e ".[video]"

# 复制配置示例为运行配置，按需修改（vision_tools.yaml 可能含密钥，已被 .gitignore）
cp vision_tools_example.yaml vision_tools.yaml
```

## 📖 快速开始

相机模块：

```python
import vision_tools as vt

# 枚举可用相机
print(vt.camera.list_cameras())        # 如 [0]

# 打开 USB 相机抓取一帧，保存截图（支持中文路径）
with vt.camera.USBCamera(index=0, width=1280, height=720) as cam:
    cam.warmup()                           # 丢弃开头几帧，等自动曝光稳定
    frame = cam.grab()
    vt.utils.save_snapshot(frame, "snapshots")

# 弹窗预览：q/ESC 退出，s 截图
vt.camera.show_popup(0)

# 网页预览：视频流 + 相机下拉框 + 截图按钮 + 发送到飞书/企微按钮
vt.camera.serve_web(index=0)
```

视频处理（抽帧只依赖 OpenCV；转码/裁剪/字幕烧录需系统 ffmpeg；语音转字幕需 faster-whisper）：

```python
import vision_tools as vt

# 抽帧：每 10 帧存一张，文件名对应原视频帧号（000000.jpg, 000010.jpg, ...）
paths = vt.utils.video_to_frames("input.mp4", "frames", step=10)

# 转码为 MP4（H.264/AAC）/ 裁掉开头 13 秒
vt.utils.convert_to_mp4("input.webm", "output.mp4")
vt.utils.trim_start("input.mp4", 13)                # 默认输出 input_trimmed.mp4

# 语音转字幕并烧录进视频
srt = vt.utils.video_to_srt("input.mp4", language="zh")
vt.utils.burn_subtitle("input.mp4", srt)            # 默认输出 input_sub.mp4
```

日志系统（import 即生效：彩色控制台 + 轮转文件 `vision_tools.log`）：

```python
import vision_tools as vt

vt.logger.info("hello vision_tools")         # 直接用包级 logger
vt.setup_logging("logs/app.log", debug=True) # 自定义路径 / 放开 DEBUG
```

更多用法与飞书/企微配置见 [docs/camera.md](docs/camera.md)，视频处理详见 [docs/video.md](docs/video.md)，日志系统详见 [docs/logging.md](docs/logging.md)。

## 🤝 贡献

欢迎提交 Issue 和 Pull Request：

1. Fork 本仓库并创建特性分支（`git checkout -b feat/xxx`）
2. 提交更改（遵循 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/) 规范）
3. 确保新增功能附带单元测试且全部通过
4. 发起 Pull Request 并说明改动内容

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源。
