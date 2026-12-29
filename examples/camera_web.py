"""示例：网页方式预览相机视频。

自动打开 http://127.0.0.1:8000（地址/端口见 vision_tools.yaml 的 camera.web 段），
页面功能：
- MJPEG 视频流显示
- 可用相机下拉框（支持切换）
- 截图按钮（保存到 camera.snapshot_dir）
- 发送到飞书按钮（需安装 pten 并配置 feishu 段，见 docs/camera.md）
- 发送到企微按钮（需安装 pten 并配置 wecom 段，见 docs/camera.md）

运行: python examples/camera_web.py [相机索引]
"""

import sys

if not getattr(__spec__, "parent", None):  # 无包上下文（脚本直跑）时导入
    import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py
import vision_tools as vt

if __name__ == "__main__":
    index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    vt.camera.serve_web(index=index)
