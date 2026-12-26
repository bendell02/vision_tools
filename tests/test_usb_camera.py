"""usb_camera 单元测试：替换 cv2.VideoCapture 为假实现，不依赖真实相机。"""

import cv2
import pytest
from conftest import make_frame

from vision_tools.camera import CameraError, USBCamera, list_cameras


class FakeCap:
    """记录属性设置与释放调用的假 VideoCapture。"""

    def __init__(self, index, backend=None, opened=True, read_ok=True):
        self.index = index
        self.backend = backend
        self.props = {}
        self.released = False
        self.opened = opened
        self.read_ok = read_ok
        self.reads = 0  # read() 调用计数（含失败），供 warmup 断言

    def isOpened(self):
        return self.opened and not self.released

    def set(self, prop, value):
        self.props[prop] = value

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


def patch_video_capture(monkeypatch, opened_indices=(0,), read_ok=True):
    """替换 cv2.VideoCapture，返回创建过的 FakeCap 列表。"""
    created = []

    def fake(index, backend=None):
        cap = FakeCap(index, backend, opened=index in opened_indices, read_ok=read_ok)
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
