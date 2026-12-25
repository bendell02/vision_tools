"""示例：弹窗预览相机视频（cv2.imshow）。

按键: q / ESC 退出；s 保存截图（目录默认 snapshots，可在 vision_tools.yaml 配置）。

运行: python examples/camera_popup.py [相机索引]
"""

import sys

import vision_tools as vt

if __name__ == "__main__":
    index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    vt.camera.show_popup(index, window=f"vision_tools - camera {index}")
