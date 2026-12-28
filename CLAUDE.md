# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目现状

vision_tools 是一个基于 Python + OpenCV 的机器视觉工具库，聚焦**通用图像处理**与**相机采集**。camera、utils（含飞书/企业微信通知、视频处理）与包级日志系统（logging_setup）已实现并有单元测试；processing 尚未实现（规划中）。测试全部 mock，不依赖真实相机、ffmpeg、whisper 模型与网络。

## 规划架构

- 技术栈：Python >= 3.9、`opencv-python` >= 4.5、NumPy
- 版本号以 `vision_tools/__init__.py` 的 `__version__` 为唯一来源，`pyproject.toml` 动态读取
- 源码包 `vision_tools/`，包含三个子模块：
  - `processing/` — 图像处理（灰度化、滤波、边缘检测、形态学、颜色空间转换、阈值分割），规划中
  - `camera/` — 相机采集与预览（抓帧/弹窗/网页 MJPEG），接口与配置详见 docs/camera.md
  - `utils/` — 中文路径图像读写、快照、视频处理（抽帧/转码/裁剪/字幕，依赖外部 ffmpeg 命令与可选 faster-whisper）、飞书/企业微信通知（可选依赖 pten）
- 包顶层模块：`config.py`（vision_tools.yaml 加载）、`logging_setup.py`（包级日志 `logger` / `setup_logging`，彩色控制台 + 轮转文件，import 即生效，详见 docs/logging.md）
- 顶层目录：`examples/`（示例）、`tests/`（单元测试）、`docs/`（文档）
- 配置文件使用为 `vision_tools.yaml`

## 命令

```bash
pip install -r requirements.txt          # 安装运行时依赖（pytest 不在其中）
pip install -e ".[dev]"                  # 开发安装：可编辑模式 + pytest 等开发依赖
pytest                                   # 运行全部测试
pytest tests/test_xxx.py::test_name      # 运行单个测试
```

## 约定

- 双语 README 必须同步：`README.md`（中文）与 `README.en.md`（英文）内容一一对应，修改任一方时同步更新另一方
- 提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/)（如 `feat:`、`doc:`）
- 导入/导出遵循「对外保留汇总、对内直连文件」：
  - 子包 `__init__.py` 再导出公共接口，维护 `__all__` 与 docstring 来源标注（标注每个名字定义在哪个文件）；这是对外唯一稳定 API，文件结构属于实现细节，拆分/改名文件不得影响使用方
  - 新增公共名字时同步三处：定义文件、`__init__.py` 的 import 与 `__all__`、`__init__.py` docstring 来源标注
  - 包内部跨模块引用一律直连定义文件（如 `from ..utils.image_io import save_snapshot`），不走包级门面
  - tests/examples/docs 对公共接口用包级导入（tests 借此验证导出表没写漏）；不在 `__all__` 里的内部实现（如 `CameraManager`）直连定义文件导入
