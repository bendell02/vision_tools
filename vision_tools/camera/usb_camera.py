"""USB 相机采集：USBCamera 上下文管理器与 list_cameras 枚举。"""

import platform
from pathlib import Path

import cv2

from ..logging_setup import logger

# Linux 相机设备节点目录（/dev/video*），抽成常量便于测试替换
_DEV_DIR = Path("/dev")


class CameraError(RuntimeError):
    """相机打开或读帧失败。"""


def default_backend():
    """返回当前平台的默认 cv2 采集后端。

    Windows 优先 DSHOW：默认的 MSMF 打开慢，枚举探测时还容易出现
    「能打开但读不到帧」的幽灵设备。
    """
    return cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY


def _fourcc_int(fourcc):
    """校验并把 4 字符 fourcc 字符串（如 "MJPG"）转为 cv2 整数编码。

    :raises ValueError: fourcc 不是 4 字符字符串
    """
    if not isinstance(fourcc, str) or len(fourcc) != 4:
        raise ValueError(f'fourcc 须为 4 字符字符串（如 "MJPG"/"YUYV"）: {fourcc!r}')
    return cv2.VideoWriter_fourcc(*fourcc)


def _fourcc_str(code):
    """把 cv2 整数 fourcc 编码转回 4 字符串；0（未知/未上报）返回空串。"""
    code = int(code)
    if code == 0:
        return ""
    return "".join(chr((code >> (8 * i)) & 0xFF) for i in range(4))


def _apply_fourcc(cap, index, fourcc=None):
    """设置像素格式，回读确认实际协商结果（set() 返回值跨 OpenCV 版本不可靠）。

    fourcc 为 None 时仅 Linux 尝试 MJPG——不少 UVC 相机的 YUYV 模式固件有
    缺陷（声称支持但不出流，read() 阻塞约 10 秒才失败），MJPG 是 UVC 标配
    且带宽更低；其他平台留在驱动默认格式。显式传入时所有平台直接设置。
    设备不支持时回落驱动默认：显式指定未生效打 WARNING、自动回落打 DEBUG。
    USBCamera 与 list_cameras 共用，保证探测与实际使用是同一套格式设置。
    """
    explicit = fourcc is not None
    if not explicit:
        if platform.system() != "Linux":
            return
        fourcc = "MJPG"
    cap.set(cv2.CAP_PROP_FOURCC, _fourcc_int(fourcc))
    actual = _fourcc_str(cap.get(cv2.CAP_PROP_FOURCC))
    if actual == fourcc:
        logger.debug(f"相机 index={index} 像素格式已设为 {fourcc}")
    elif not actual:
        # 驱动不上报 FOURCC（如部分 OpenCV 版本的 MSMF），无法区分拒绝还是生效
        logger.debug(
            f"相机 index={index} 驱动未上报像素格式，无法确认 {fourcc} 是否生效"
        )
    else:
        log = logger.warning if explicit else logger.debug
        log(f"相机 index={index} 不支持 {fourcc}，回落驱动默认格式（{actual}）")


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
    :param fourcc: 像素格式，4 字符串（如 ``"MJPG"`` / ``"YUYV"``，区分
        大小写）。缺省 None：Linux 自动尝试 MJPG，其他平台用驱动默认
        格式；显式传入时所有平台直接设置，设备不支持则回落驱动默认并打
        WARNING。实际协商结果见 :attr:`fourcc` 属性
    :raises CameraError: 相机无法打开
    :raises ValueError: fourcc 不是 4 字符字符串（打开相机前即校验）
    """

    def __init__(
        self, index=0, width=None, height=None, fps=None, backend=None, fourcc=None
    ):
        self.index = index
        if fourcc is not None:
            _fourcc_int(fourcc)  # fail fast：非法 fourcc 在打开相机前就报错
        self._backend = default_backend() if backend is None else backend
        self._cap = cv2.VideoCapture(self.index, self._backend)
        if not self._cap.isOpened():
            self._cap.release()
            raise CameraError(f"无法打开相机 index={self.index}")
        # 先设格式再设分辨率/帧率：部分驱动后改格式会重置分辨率
        _apply_fourcc(self._cap, self.index, fourcc)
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

    @property
    def fourcc(self):
        """实际协商到的像素格式（4 字符串）；已释放或驱动未上报时为空串。"""
        return _fourcc_str(self._get_prop(cv2.CAP_PROP_FOURCC, 0))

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


def _candidate_indices(max_index=None):
    """生成待探测的候选设备索引（升序）。

    max_index 未指定时：Linux 枚举 /dev/video* 实际存在的节点（不漏高
    索引相机、不探测不存在的索引），其他平台探测 0..4。
    """
    if max_index is not None:
        return list(range(max_index))
    if platform.system() == "Linux":
        indices = set()
        for path in _DEV_DIR.glob("video*"):
            suffix = path.name[len("video") :]
            if suffix.isdecimal():
                indices.add(int(suffix))
        return sorted(indices)
    return list(range(5))


def list_cameras(max_index=None, backend=None, verify=True, exclude=(), fourcc=None):
    """探测可用相机，返回设备索引列表（升序）。

    :param max_index: 探测的最大索引（不含）。缺省 None：Linux 枚举
        /dev/video* 实际存在的节点，其他平台探测 0..4
    :param backend: cv2 采集后端，缺省按平台选择
    :param verify: True 时每个索引试读一帧，剔除「能打开但读不到帧」的
        设备（含相机附带的 metadata 节点）。探测与 USBCamera 用同一格式
        设置，避免误剔除「YUYV 坏但 MJPG 正常」的相机；仍不出流的坏设备
        每帧要等约 10 秒 V4L2 超时，探测会变慢
    :param exclude: 跳过探测的索引集合。**使用中的相机务必排除**：
        在不少 Windows 相机驱动上，重复打开被占用的设备会干扰活动采集流
        （正在推流的读取被挂起，画面卡死）
    :param fourcc: 探测用像素格式，缺省与 USBCamera 一致；用
        ``USBCamera(fourcc=...)`` 显式指定时也应传同一值，保证「探测
        能读」与「实际使用」一致
    :raises ValueError: fourcc 不是 4 字符字符串（探测开始前即校验）
    """
    if fourcc is not None:
        _fourcc_int(fourcc)  # fail fast：避免探测到一半才报错
    backend = default_backend() if backend is None else backend
    exclude = set(exclude)
    found = []
    for index in _candidate_indices(max_index):
        if index in exclude:
            continue
        cap = cv2.VideoCapture(index, backend)
        try:
            if not cap.isOpened():
                continue
            _apply_fourcc(cap, index, fourcc)
            if verify:
                ok, _ = cap.read()
                if not ok:
                    continue
            found.append(index)
        finally:
            cap.release()
    logger.debug(f"探测到可用相机: {found}")
    return found
