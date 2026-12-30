"""usb_camera 单元测试：替换 cv2.VideoCapture 为假实现，不依赖真实相机。"""

import cv2
import pytest
from conftest import make_frame

from vision_tools.camera import CameraError, USBCamera, list_cameras, usb_camera


@pytest.fixture
def fake_system(monkeypatch):
    """伪造 usb_camera.platform.system，测试平台分支。"""

    def _fake(name):
        monkeypatch.setattr(usb_camera.platform, "system", lambda: name)

    return _fake


class FakeCap:
    """记录属性设置与释放调用的假 VideoCapture。

    :param fourcc_default: 驱动默认像素格式，预置到 props（供回读断言）
    :param fourcc_reject: 驱动拒绝的 fourcc 集合，对其 set 返回 False
        且不改变当前格式
    """

    def __init__(
        self,
        index,
        backend=None,
        opened=True,
        read_ok=True,
        fourcc_default=None,
        fourcc_reject=(),
    ):
        self.index = index
        self.backend = backend
        self.props = {}
        self.set_order = []  # set() 调用过的属性顺序，供「先格式后分辨率」断言
        self.released = False
        self.opened = opened
        self.read_ok = read_ok
        self.reads = 0  # read() 调用计数（含失败），供 warmup 断言
        if fourcc_default is not None:
            self.props[cv2.CAP_PROP_FOURCC] = cv2.VideoWriter_fourcc(*fourcc_default)
        self._fourcc_reject = {cv2.VideoWriter_fourcc(*f) for f in fourcc_reject}

    def isOpened(self):
        return self.opened and not self.released

    def set(self, prop, value):
        self.set_order.append(prop)
        if prop == cv2.CAP_PROP_FOURCC and int(value) in self._fourcc_reject:
            return False  # 驱动拒绝，保持原格式
        self.props[prop] = value
        return True

    def get(self, prop):
        # USBCamera 打开时的日志会读 width/height/fps 属性
        return self.props.get(prop, 0)

    def read(self):
        self.reads += 1
        if not self.opened or self.released or not self.read_ok:
            return False, None
        return True, make_frame()

    def release(self):
        self.released = True


def patch_video_capture(monkeypatch, opened_indices=(0,), read_ok=True, **kwargs):
    """替换 cv2.VideoCapture，返回创建过的 FakeCap 列表；kwargs 透传给 FakeCap。"""
    created = []

    def fake(index, backend=None):
        opened = index in opened_indices
        cap = FakeCap(index, backend, opened=opened, read_ok=read_ok, **kwargs)
        created.append(cap)
        return cap

    monkeypatch.setattr(cv2, "VideoCapture", fake)
    return created


def test_grab_returns_frame(monkeypatch):
    patch_video_capture(monkeypatch, opened_indices=(0,))
    with USBCamera(0) as cam:
        frame = cam.grab()
    assert frame.shape == (48, 64, 3)


def test_open_failure_raises(monkeypatch):
    patch_video_capture(monkeypatch, opened_indices=())
    with pytest.raises(CameraError):
        USBCamera(3)


def test_resolution_and_fps_are_set(monkeypatch):
    created = patch_video_capture(monkeypatch)
    cam = USBCamera(0, width=1280, height=720, fps=30)
    assert created[0].props[cv2.CAP_PROP_FRAME_WIDTH] == 1280
    assert created[0].props[cv2.CAP_PROP_FRAME_HEIGHT] == 720
    assert created[0].props[cv2.CAP_PROP_FPS] == 30
    cam.release()


def test_context_manager_releases(monkeypatch):
    created = patch_video_capture(monkeypatch)
    with USBCamera(0):
        pass
    assert created[0].released is True


def test_grab_after_release_raises(monkeypatch):
    patch_video_capture(monkeypatch)
    cam = USBCamera(0)
    cam.release()
    with pytest.raises(CameraError):
        cam.grab()


def test_grab_read_failure_raises(monkeypatch):
    patch_video_capture(monkeypatch, opened_indices=(0,), read_ok=False)
    with USBCamera(0) as cam, pytest.raises(CameraError):
        cam.grab()


def test_read_is_alias_of_grab(monkeypatch):
    patch_video_capture(monkeypatch)
    with USBCamera(0) as cam:
        assert cam.read().shape == (48, 64, 3)


def test_warmup_discards_frames(monkeypatch):
    created = patch_video_capture(monkeypatch)
    with USBCamera(0) as cam:
        cam.warmup(frames=5)
        cam.grab()
    # 预热丢弃 5 帧 + 正式抓取 1 帧
    assert created[0].reads == 6


def test_warmup_propagates_camera_error(monkeypatch):
    patch_video_capture(monkeypatch, opened_indices=(0,), read_ok=False)
    with USBCamera(0) as cam, pytest.raises(CameraError):
        cam.warmup()


def test_list_cameras_filters_unavailable(monkeypatch):
    created = patch_video_capture(monkeypatch, opened_indices=(0, 2))
    assert list_cameras(max_index=4) == [0, 2]
    assert all(cap.released for cap in created)  # 探测过的设备都已释放


def test_list_cameras_verify_removes_unreadable(monkeypatch):
    patch_video_capture(monkeypatch, opened_indices=(0,), read_ok=False)
    assert list_cameras(max_index=2, verify=True) == []


def test_list_cameras_no_verify_keeps_opened(monkeypatch):
    patch_video_capture(monkeypatch, opened_indices=(1,), read_ok=False)
    assert list_cameras(max_index=2, verify=False) == [1]


def test_list_cameras_exclude_skips_probing(monkeypatch):
    created = patch_video_capture(monkeypatch, opened_indices=(0, 1, 2))
    assert list_cameras(max_index=3, exclude={1}) == [0, 2]
    # 被排除的索引连 VideoCapture 都不应构造（避免干扰使用中的设备）
    assert [cap.index for cap in created] == [0, 2]


def test_linux_prefers_mjpg(monkeypatch, fake_system):
    """Linux 缺省尝试 MJPG：部分 UVC 相机 YUYV 模式不出流（回归）。"""
    created = patch_video_capture(monkeypatch)
    fake_system("Linux")
    cam = USBCamera(0)
    assert created[0].props[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"MJPG")
    assert cam.fourcc == "MJPG"  # 回读确认实际协商格式
    cam.release()


def test_non_linux_keeps_driver_default_format(monkeypatch, fake_system):
    created = patch_video_capture(monkeypatch)
    fake_system("Windows")
    cam = USBCamera(0)
    assert cv2.CAP_PROP_FOURCC not in created[0].props
    cam.release()


def test_explicit_fourcc_applies_on_all_platforms(monkeypatch, fake_system):
    """显式传 fourcc 时任何平台都直接设置。"""
    created = patch_video_capture(monkeypatch)
    fake_system("Windows")
    cam = USBCamera(0, fourcc="YUYV")
    assert created[0].props[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"YUYV")
    assert cam.fourcc == "YUYV"
    cam.release()


def test_fourcc_set_before_resolution(monkeypatch, fake_system):
    """格式先于分辨率设置：部分驱动设完分辨率再改格式会把分辨率重置。"""
    created = patch_video_capture(monkeypatch)
    fake_system("Linux")
    cam = USBCamera(0, width=1280, height=720, fps=30)
    order = created[0].set_order
    assert order.index(cv2.CAP_PROP_FOURCC) < order.index(cv2.CAP_PROP_FRAME_WIDTH)
    assert order.index(cv2.CAP_PROP_FOURCC) < order.index(cv2.CAP_PROP_FRAME_HEIGHT)
    cam.release()


def test_invalid_fourcc_raises_before_open(monkeypatch):
    """非法 fourcc 在打开相机前抛 ValueError，不占用设备。"""
    created = patch_video_capture(monkeypatch)
    with pytest.raises(ValueError):
        USBCamera(0, fourcc="MJP")
    with pytest.raises(ValueError):
        USBCamera(0, fourcc=1234)
    assert created == []  # VideoCapture 根本不应被构造


def test_auto_mjpg_rejected_falls_back_to_driver_default(monkeypatch, fake_system):
    """设备拒绝 MJPG 时回落驱动默认格式（回读确认），不抛异常。"""
    patch_video_capture(monkeypatch, fourcc_default="YUYV", fourcc_reject=("MJPG",))
    fake_system("Linux")
    with USBCamera(0) as cam:
        assert cam.fourcc == "YUYV"


def test_explicit_fourcc_rejected_falls_back_to_driver_default(
    monkeypatch, fake_system
):
    """显式指定的格式设备不支持时同样回落驱动默认（打 WARNING）。"""
    patch_video_capture(monkeypatch, fourcc_default="YUYV", fourcc_reject=("MJPG",))
    fake_system("Windows")
    with USBCamera(0, fourcc="MJPG") as cam:
        assert cam.fourcc == "YUYV"


def test_unreported_fourcc_not_warned_as_unsupported(monkeypatch, caplog, fake_system):
    """驱动不上报 FOURCC（回读为空）时无从确认生效与否，不得误报「不支持」（回归）。"""
    patch_video_capture(monkeypatch, fourcc_reject=("MJPG",))
    fake_system("Windows")
    with USBCamera(0, fourcc="MJPG") as cam:
        assert cam.fourcc == ""
    assert "不支持" not in caplog.text


def test_fourcc_property_empty_after_release(monkeypatch):
    patch_video_capture(monkeypatch)
    cam = USBCamera(0)
    cam.release()
    assert cam.fourcc == ""


def test_list_cameras_linux_enumerates_dev_video_nodes(
    monkeypatch, tmp_path, fake_system
):
    """Linux 缺省枚举 /dev/video*：不漏高索引相机，忽略非数字后缀节点。"""
    for name in ("video0", "video8", "video16", "videoX", "loop0"):
        (tmp_path / name).touch()
    monkeypatch.setattr(usb_camera, "_DEV_DIR", tmp_path)
    fake_system("Linux")
    created = patch_video_capture(monkeypatch, opened_indices=(8, 16))
    assert list_cameras() == [8, 16]
    # 枚举到的索引按升序全部探测（含打不开的 0）
    assert [cap.index for cap in created] == [0, 8, 16]


def test_list_cameras_non_linux_default_probes_range(monkeypatch, fake_system):
    fake_system("Darwin")
    created = patch_video_capture(monkeypatch, opened_indices=(0, 4))
    assert list_cameras() == [0, 4]
    assert len(created) == 5  # 默认探测 0..4


def test_list_cameras_explicit_max_index_overrides_enumeration(
    monkeypatch, tmp_path, fake_system
):
    """显式传 max_index 时所有平台都按 0..max_index-1 探测。"""
    (tmp_path / "video8").touch()
    monkeypatch.setattr(usb_camera, "_DEV_DIR", tmp_path)
    fake_system("Linux")
    created = patch_video_capture(monkeypatch, opened_indices=(0, 1))
    assert list_cameras(max_index=2) == [0, 1]
    assert [cap.index for cap in created] == [0, 1]


def test_list_cameras_linux_probes_with_mjpg(monkeypatch, fake_system):
    """探测与 USBCamera 用同一格式设置，避免误剔除「YUYV 坏但 MJPG 正常」的相机。"""
    created = patch_video_capture(monkeypatch, opened_indices=(0,))
    fake_system("Linux")
    assert list_cameras(max_index=1) == [0]
    assert created[0].props[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"MJPG")


def test_list_cameras_explicit_fourcc(monkeypatch, fake_system):
    """探测格式跟随 fourcc 参数，与 USBCamera(fourcc=...) 用法保持一致。"""
    created = patch_video_capture(monkeypatch, opened_indices=(0,))
    fake_system("Darwin")
    assert list_cameras(max_index=1, fourcc="YUYV") == [0]
    assert created[0].props[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"YUYV")


def test_list_cameras_invalid_fourcc_raises_before_probing(monkeypatch):
    created = patch_video_capture(monkeypatch)
    with pytest.raises(ValueError):
        list_cameras(max_index=1, fourcc="YUY")
    assert created == []  # 探测开始前即校验，不打开任何设备
