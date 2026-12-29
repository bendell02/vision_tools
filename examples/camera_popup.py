"""示例：弹窗预览相机视频（cv2.imshow）。

按键: q / ESC 退出；s 保存截图（目录默认 snapshots，可在 vision_tools.yaml 配置）。

运行: python examples/camera_popup.py [相机索引]
"""

import sys

if not getattr(__spec__, "parent", None):  # 无包上下文（脚本直跑）时导入
    import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py
import vision_tools as vt

if __name__ == "__main__":
    index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    vt.camera.show_popup(index, window=f"vision_tools - camera {index}")
