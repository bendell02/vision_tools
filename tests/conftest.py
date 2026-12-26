"""测试公共夹具：日志与配置隔离、假相机与测试帧，单元测试不依赖真实硬件。"""

import numpy as np
import pytest

from vision_tools import config, setup_logging
from vision_tools.camera import CameraError

# 约定：索引 999 表示「不存在的相机」，构造时抛 CameraError
UNAVAILABLE_INDEX = 999


@pytest.fixture(autouse=True, scope="session")
def package_log_to_tmp(tmp_path_factory):
    """整个测试会话把包文件日志切到临时目录，避免仓库根落下 vision_tools.log。"""
    setup_logging(str(tmp_path_factory.mktemp("logs") / "tests.log"))
    yield


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """隔离配置查找链：CWD 与仓库根都指向空临时目录，避免读到真实配置。"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "_REPO_ROOT", tmp_path / "repo")
    return tmp_path


def make_frame(width=64, height=48, value=128):
    """生成纯色 BGR 测试帧。"""
    return np.full((height, width, 3), value, dtype=np.uint8)


@pytest.fixture
def frame():
    return make_frame()


class FakeCamera:
    """模拟 USBCamera 接口的假相机。
    fail_grab=True 时 grab 恒抛 CameraError。"""

    def __init__(self, index=0, fail_grab=False, **kwargs):
        if index == UNAVAILABLE_INDEX:
            raise CameraError(f"无法打开相机 index={index}")
        self.index = index
        self.fail_grab = fail_grab
        self.released = False

    def grab(self):
        if self.fail_grab:
            raise CameraError("读取帧失败")
        if self.released:
            raise CameraError(f"假相机 index={self.index} 已释放")
        return make_frame()

    def release(self):
        self.released = True


@pytest.fixture
def fake_cameras():
    """假相机工厂：记录创建过的实例（factory.created）。"""
    created = []

    def factory(index=0, **kwargs):
        cam = FakeCamera(index, **kwargs)
        created.append(cam)
        return cam

    factory.created = created
    return factory
