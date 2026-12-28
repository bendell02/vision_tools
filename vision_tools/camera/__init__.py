"""相机采集模块：USB 相机取流、弹窗/网页预览、截图。

- USBCamera / list_cameras / CameraError: 采集核心（usb_camera）
- show_popup: cv2 弹窗预览（popup_viewer）
- CameraWebServer / serve_web: 网页预览服务（web_viewer，页面模板 static/index.html）

飞书/企业微信通知在 utils 模块（``vision_tools.utils.FeishuNotifier`` /
``vision_tools.utils.WecomNotifier``）。
"""

from .popup_viewer import show_popup
from .usb_camera import CameraError, USBCamera, list_cameras
from .web_viewer import CameraWebServer, serve_web

__all__ = [
    "CameraError",
    "CameraWebServer",
    "USBCamera",
    "list_cameras",
    "serve_web",
    "show_popup",
]
