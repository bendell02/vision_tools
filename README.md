# vision_tools

[English](README.en.md) | 简体中文

一个基于 **Python + OpenCV** 的机器视觉工具库，聚焦**通用图像处理**与**相机采集**，为视觉项目开发提供开箱即用的常用功能封装。

> ⚠️ 项目处于早期开发阶段，目录结构与 API 可能会调整，欢迎参与共建。

## ✨ 功能规划

| 模块 | 说明 | 状态 |
| --- | --- | --- |
| `processing` | 通用图像处理：灰度化、滤波降噪、边缘检测、形态学操作、颜色空间转换、阈值分割等 | 🚧 开发中 |
| `camera` | 相机采集：USB 相机取流、工业相机 SDK 封装、图像抓取与录制 | 📋 规划中 |
| `utils` | 通用工具：图像读写（支持中文路径）、结果可视化、尺寸/类型转换等 | 🚧 开发中 |

## 📁 目录结构

```
vision_tools/
├── vision_tools/            # 源码包
│   ├── __init__.py
│   ├── processing/          # 图像处理模块
│   ├── camera/              # 相机采集模块
│   └── utils/               # 通用工具
├── examples/                # 使用示例
├── tests/                   # 单元测试
├── docs/                    # 文档
├── requirements.txt         # 依赖列表
├── pyproject.toml           # 打包配置
└── README.md
```

## 🔧 环境要求

- Python >= 3.9
- OpenCV >= 4.5（`opencv-contrib-python`）
- NumPy

## 🚀 安装

```bash
# 克隆仓库
git clone https://gitee.com/bendell02/vision_tools.git
cd vision_tools

# 安装依赖
pip install -r requirements.txt

# 以可编辑模式安装（便于开发调试）
pip install -e .
```

## 📖 快速开始

以下为规划中的 API 示例（代码实现后生效）：

```python
import vision_tools as vt

# 图像处理：读取（支持中文路径）→ 灰度化 → 边缘检测
img = vt.utils.imread("图片/demo.png")
gray = vt.processing.to_gray(img)
edges = vt.processing.canny(gray, low=50, high=150)

# 相机采集：打开 USB 相机并抓取一帧
with vt.camera.USBCamera(index=0, width=1280, height=720) as cam:
    frame = cam.grab()
```

## 🤝 贡献

欢迎提交 Issue 和 Pull Request：

1. Fork 本仓库并创建特性分支（`git checkout -b feat/xxx`）
2. 提交更改（遵循 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/) 规范）
3. 确保新增功能附带单元测试且全部通过
4. 发起 Pull Request 并说明改动内容

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源。
