"""弹窗预览：基于 cv2.imshow 显示相机视频。

按键：``q`` / ``ESC`` 退出；``s`` 保存截图到 snapshot_dir。
"""

import time

import cv2

from ..config import get_section, load_config
from ..logging_setup import logger
from ..utils.image_io import DEFAULT_SNAPSHOT_DIR, save_snapshot
from .usb_camera import CameraError, USBCamera


def show_popup(camera=0, window="vision_tools camera", snapshot_dir=None, max_fps=30.0):
    """弹窗显示相机视频，阻塞直到用户按键退出。

    :param camera: 设备索引，或已打开的相机实例（需提供 grab()，由调用方负责释放）
    :param window: 窗口标题
    :param snapshot_dir: 截图保存目录；缺省读配置 ``camera.snapshot_dir``，再缺省 ``snapshots``
    :param max_fps: 显示帧率上限，None 表示不限制
    """
    own_camera = not hasattr(camera, "grab")
    cam = USBCamera(camera) if own_camera else camera
    if snapshot_dir is None:
        cfg = get_section(load_config(), "camera")
        snapshot_dir = cfg.get("snapshot_dir") or DEFAULT_SNAPSHOT_DIR

    interval = 1.0 / max_fps if max_fps else 0.0
    cv2.namedWindow(window)
    try:
        while True:
            started = time.perf_counter()
            try:
                frame = cam.grab()
            except CameraError as e:
                logger.error(f"相机读取失败，退出预览: {e}")
                break
            cv2.imshow(window, frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):  # q / ESC
                break
            if key == ord("s"):
                path = save_snapshot(frame, snapshot_dir)
                logger.info(f"截图已保存: {path.resolve()}")

            if interval:
                rest = interval - (time.perf_counter() - started)
                if rest > 0:
                    time.sleep(rest)
    finally:
        cv2.destroyWindow(window)
        if own_camera:
            cam.release()
