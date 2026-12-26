"""USB 相机采集：USBCamera 上下文管理器与 list_cameras 枚举。"""

import platform

import cv2

from ..logging_setup import logger


class CameraError(RuntimeError):
    """相机打开或读帧失败。"""


def default_backend():
    """返回当前平台的默认 cv2 采集后端。

    Windows 优先 DSHOW：默认的 MSMF 打开慢，枚举探测时还容易出现
    「能打开但读不到帧」的幽灵设备。
    """
    return cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY


class USBCamera:
    """USB 相机封装，构造时即打开，支持上下文管理器。

    用法::

        with USBCamera(index=0, width=1280, height=720) as cam:
            frame = cam.grab()

    :param index: 相机设备索引（cv2.VideoCapture 的 index）
    :param width: 期望帧宽，None 表示用相机默认值
    :param height: 期望帧高
    :param fps: 期望帧率
    :param backend: cv2 采集后端，缺省按平台选择（Windows 用 DSHOW）
    :raises CameraError: 相机无法打开
    """

    def __init__(self, index=0, width=None, height=None, fps=None, backend=None):
        self.index = index
        self._backend = default_backend() if backend is None else backend
        self._cap = cv2.VideoCapture(self.index, self._backend)
        if not self._cap.isOpened():
            self._cap.release()
            raise CameraError(f"无法打开相机 index={self.index}")
        if width:
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        if height:
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if fps:
            self._cap.set(cv2.CAP_PROP_FPS, fps)
        msg = f"已打开相机 index={self.index}: {self.width}x{self.height}@{self.fps:.1f}fps"
        logger.info(msg)

    def grab(self):
        """抓取一帧，返回 BGR ndarray。

        :raises CameraError: 相机已释放或读帧失败
        """
        if self._cap is None:
            raise CameraError(f"相机 index={self.index} 已释放")
        ok, frame = self._cap.read()
        if not ok or frame is None:
            raise CameraError(f"相机 index={self.index} 读取帧失败")
        return frame

    # grab 的别名，贴合 cv2 习惯
    read = grab

    def warmup(self, frames=10):
        """丢弃开头若干帧，等待相机自动曝光/白平衡稳定。

        USB 相机刚打开时前几帧曝光往往不稳定（偏暗/偏亮、偏色），
        单帧抓取场景建议先 warmup 再 grab；持续取流的场景会自然预热。

        :param frames: 丢弃的帧数，默认 10
        :raises CameraError: 相机已释放或读帧失败
        """
        for _ in range(frames):
            self.grab()

    @property
    def is_opened(self):
        return self._cap is not None and self._cap.isOpened()

    def _get_prop(self, prop, default):
        return self._cap.get(prop) if self._cap is not None else default

    @property
    def width(self):
        return int(self._get_prop(cv2.CAP_PROP_FRAME_WIDTH, 0))

    @property
    def height(self):
        return int(self._get_prop(cv2.CAP_PROP_FRAME_HEIGHT, 0))

    @property
    def fps(self):
        return self._get_prop(cv2.CAP_PROP_FPS, 0.0)

    def release(self):
        """释放相机；重复调用安全。"""
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            logger.debug(f"已释放相机 index={self.index}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()

    def __repr__(self):
        state = "opened" if self.is_opened else "closed"
        return f"<USBCamera index={self.index} {state}>"


def list_cameras(max_index=5, backend=None, verify=True, exclude=()):
    """探测可用相机，返回设备索引列表（升序）。

    :param max_index: 探测的最大索引（不含），默认 0..4
    :param backend: cv2 采集后端，缺省按平台选择
    :param verify: True 时每个索引试读一帧，剔除「能打开但读不到帧」的设备
    :param exclude: 跳过探测的索引集合。**使用中的相机务必排除**：
        在不少 Windows 相机驱动上，重复打开被占用的设备会干扰活动采集流
        （正在推流的读取被挂起，画面卡死）
    """
    backend = default_backend() if backend is None else backend
    exclude = set(exclude)
    found = []
    for index in range(max_index):
        if index in exclude:
            continue
        cap = cv2.VideoCapture(index, backend)
        try:
            if not cap.isOpened():
                continue
            if verify:
                ok, _ = cap.read()
                if not ok:
                    continue
            found.append(index)
        finally:
            cap.release()
    logger.debug(f"探测到可用相机: {found}")
    return found
