"""web_viewer 单元测试：假相机 + 本机临时端口起真实 HTTP 服务，遍历各接口。"""

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from conftest import UNAVAILABLE_INDEX, FakeCamera

from vision_tools.camera import CameraError, CameraWebServer, web_viewer
from vision_tools.camera.web_viewer import CameraManager
from vision_tools.utils import FeishuError, WecomError


@pytest.fixture
def server(monkeypatch, fake_cameras, tmp_path):
    """起一个系统分配端口的预览服务；相机探测固定返回 [0, 1]。"""
    monkeypatch.setattr(web_viewer, "list_cameras", lambda **kw: [0, 1])
    manager = CameraManager(
        index=0, snapshot_dir=str(tmp_path / "shots"), camera_factory=fake_cameras
    )
    srv = CameraWebServer(host="127.0.0.1", port=0, open_browser=False, manager=manager)
    # poll_interval 调小，缩短每个测试 teardown 时 shutdown 的等待
    thread = threading.Thread(
        target=srv.serve_forever, daemon=True, kwargs={"poll_interval": 0.05}
    )
    thread.start()
    yield srv
    srv.shutdown()
    thread.join(timeout=5)


def base(srv):
    return f"http://127.0.0.1:{srv.port}"


def _json_of(resp):
    return json.loads(resp.read().decode("utf-8"))


def get_json(url):
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, _json_of(resp)


def post_json(url, payload=None):
    data = json.dumps(payload if payload is not None else {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, _json_of(resp)


def post_expect_error(url, payload=None):
    """POST 并期望 HTTP 错误码，返回 (code, 响应 JSON)。"""
    try:
        return post_json(url, payload)
    except urllib.error.HTTPError as e:
        return e.code, _json_of(e)


# -- CameraManager（不经 HTTP）--


def test_manager_switch_releases_old_camera(fake_cameras):
    manager = CameraManager(index=0, camera_factory=fake_cameras)
    manager.frame()
    old = fake_cameras.created[0]

    manager.switch(1)
    assert old.released is True
    assert manager.index == 1

    manager.frame()
    assert [cam.index for cam in fake_cameras.created] == [0, 1]
    manager.close()
    assert fake_cameras.created[-1].released is True


def test_manager_snapshot_saves_file(fake_cameras, tmp_path):
    manager = CameraManager(
        index=0, snapshot_dir=str(tmp_path / "s"), camera_factory=fake_cameras
    )
    path = manager.snapshot()
    assert path.is_file() and path.stat().st_size > 0
    manager.close()


def test_manager_reopens_camera_after_repeated_errors():
    """连续读帧失败达到阈值后释放相机并重新打开（设备自愈）。"""
    created = []

    def factory(index=0, **kwargs):
        cam = FakeCamera(index, fail_grab=True)
        created.append(cam)
        return cam

    manager = CameraManager(index=0, camera_factory=factory)
    for _ in range(CameraManager.REOPEN_AFTER_ERRORS + 2):
        with pytest.raises(CameraError):
            manager.frame()
    assert len(created) >= 2  # 失败达到阈值后重新构造过相机
    assert created[0].released is True
    manager.close()


def test_manager_close_prevents_reopen(fake_cameras):
    """close() 后 frame() 须抛错而不重开相机：残留流线程若重开，
    解释器退出时 cv2 会 abort（回归）。"""
    manager = CameraManager(index=0, camera_factory=fake_cameras)
    manager.frame()
    manager.close()
    with pytest.raises(CameraError):
        manager.frame()
    assert len(fake_cameras.created) == 1  # 未重新构造相机


def test_manager_switch_after_close_raises(fake_cameras):
    """close() 后 switch() 须抛错而非静默成功（与 frame() 同口径）。"""
    manager = CameraManager(index=0, camera_factory=fake_cameras)
    manager.close()
    with pytest.raises(CameraError):
        manager.switch(1)


# -- HTTP 接口 --


def test_index_page_has_ui_elements(server):
    with urllib.request.urlopen(base(server) + "/", timeout=10) as resp:
        html = resp.read().decode("utf-8")
    for needle in (
        '<select id="cameras"',
        "/stream",
        "截图",
        "发送到飞书",
        "发送到企微",
    ):
        assert needle in html


def test_api_cameras_includes_current(server):
    status, data = get_json(base(server) + "/api/cameras")
    assert status == 200
    assert data == {"cameras": [0, 1], "current": 0}


def test_api_cameras_skips_probing_in_use_camera(server, monkeypatch):
    """使用中的相机不参与探测：重复打开被占用设备会干扰活动视频流。"""
    calls = []

    def fake_list(**kwargs):
        calls.append(kwargs)
        return [1]

    monkeypatch.setattr(web_viewer, "list_cameras", fake_list)
    post_json(base(server) + "/api/snapshot")  # 让 manager 先打开相机 0
    _, data = get_json(base(server) + "/api/cameras")
    assert calls[-1] == {"exclude": {0}}
    # 使用中的 0 无条件保留在列表里
    assert data == {"cameras": [0, 1], "current": 0}


def test_api_select_switches_lazily(server, fake_cameras):
    status, data = post_json(base(server) + "/api/select", {"index": 1})
    assert (status, data) == (200, {"ok": True, "index": 1})
    assert server.manager.index == 1
    assert fake_cameras.created == []  # 切换不立即打开相机

    post_json(base(server) + "/api/snapshot")
    assert [cam.index for cam in fake_cameras.created] == [1]


def test_api_select_invalid_index_400(server):
    status, data = post_expect_error(base(server) + "/api/select", {"index": "abc"})
    assert status == 400
    assert "index" in data["error"]


def test_json_array_body_returns_400(server):
    """合法 JSON 但非 dict 的请求体按缺少参数处理（400），而非未捕获异常断连。"""
    status, data = post_expect_error(base(server) + "/api/select", [1, 2])
    assert status == 400
    assert "index" in data["error"]


def test_api_snapshot_saves_png(server):
    status, data = post_json(base(server) + "/api/snapshot")
    assert status == 200 and data["ok"] is True
    path = Path(data["path"])
    assert path.is_file() and path.stat().st_size > 0
    assert path.name.startswith("snap_")


def test_camera_unavailable_returns_503(server):
    post_json(base(server) + "/api/select", {"index": UNAVAILABLE_INDEX})
    status, data = post_expect_error(base(server) + "/api/snapshot")
    assert status == 503
    assert str(UNAVAILABLE_INDEX) in data["error"]


def test_stream_returns_mjpeg(server):
    with urllib.request.urlopen(base(server) + "/stream", timeout=10) as resp:
        assert resp.headers["Content-Type"].startswith("multipart/x-mixed-replace")
        head = resp.read(64)
    assert head.startswith(b"--frame")
    assert b"Content-Type: image/jpeg" in head


def test_stream_logs_warning_on_frame_failure(server, monkeypatch, caplog):
    """流读帧失败须打 WARNING：此前静默，「网页无画面」无从排查（回归）。"""
    monkeypatch.setattr(web_viewer, "_STREAM_MAX_ERRORS", 3)
    post_json(base(server) + "/api/select", {"index": UNAVAILABLE_INDEX})
    with urllib.request.urlopen(base(server) + "/stream", timeout=10) as resp:
        assert resp.read() == b""  # 失败 3 次后结束流，期间未发出任何帧
    assert "视频流读帧失败" in caplog.text


def test_stream_exits_quietly_after_manager_close(server, caplog):
    """服务正常关停后残留流线程须立即静默退出，不误报「读帧失败」（回归）。"""

    def read_stream():
        with urllib.request.urlopen(base(server) + "/stream", timeout=10) as resp:
            while resp.read(4096):
                pass

    t = threading.Thread(target=read_stream, daemon=True)
    t.start()
    time.sleep(0.2)  # 先让流正常出帧，模拟停服时页面还开着
    server.manager.close()
    t.join(timeout=5)
    assert not t.is_alive(), "manager.close() 后流线程未及时退出"
    assert "读帧失败" not in caplog.text


def test_api_feishu_ok(server, monkeypatch):
    sent = {}

    class FakeNotifier:
        def __init__(self, cfg):
            sent["cfg"] = cfg

        def send_snapshot(self, image_path, caption=None):
            sent["path"] = str(image_path)
            sent["caption"] = caption
            return {"code": 0}

    monkeypatch.setattr(web_viewer, "FeishuNotifier", FakeNotifier)
    status, data = post_json(base(server) + "/api/feishu")
    assert status == 200 and data["ok"] is True
    assert Path(data["path"]).is_file()  # 发送前先本地保存
    assert sent["path"] == data["path"]  # 发送的就是保存的截图文件
    assert "index=0" in sent["caption"]


def test_api_feishu_error_returns_502(server, monkeypatch):
    class BadNotifier:
        def __init__(self, cfg):
            pass

        def send_snapshot(self, image_path, caption=None):
            raise FeishuError("需要 pten 库才能发送飞书消息")

    monkeypatch.setattr(web_viewer, "FeishuNotifier", BadNotifier)
    status, data = post_expect_error(base(server) + "/api/feishu")
    assert status == 502
    assert "pten" in data["error"]


def test_api_wecom_ok(server, monkeypatch):
    sent = {}

    class FakeNotifier:
        def __init__(self, cfg):
            sent["cfg"] = cfg

        def send_snapshot(self, image_path, caption=None):
            sent["path"] = str(image_path)
            sent["caption"] = caption
            return {"errcode": 0}

    monkeypatch.setattr(web_viewer, "WecomNotifier", FakeNotifier)
    status, data = post_json(base(server) + "/api/wecom")
    assert status == 200 and data["ok"] is True
    assert Path(data["path"]).is_file()  # 发送前先本地保存
    assert sent["path"] == data["path"]  # 发送的就是保存的截图文件
    assert "index=0" in sent["caption"]


def test_api_wecom_error_returns_502(server, monkeypatch):
    class BadNotifier:
        def __init__(self, cfg):
            pass

        def send_snapshot(self, image_path, caption=None):
            raise WecomError("需要 pten 库才能发送企业微信消息")

    monkeypatch.setattr(web_viewer, "WecomNotifier", BadNotifier)
    status, data = post_expect_error(base(server) + "/api/wecom")
    assert status == 502
    assert "pten" in data["error"]


def test_unexpected_handler_error_returns_500(server, monkeypatch):
    """裸异常（非 CameraError/FeishuError/WecomError）须返回 500 JSON 而非断开连接。

    断连时前端 fetch 只能看到 "Failed to fetch"，无从排查（回归测试）。
    """

    class BoomNotifier:
        def __init__(self, cfg):
            raise RuntimeError("boom")

    monkeypatch.setattr(web_viewer, "WecomNotifier", BoomNotifier)
    status, data = post_expect_error(base(server) + "/api/wecom")
    assert status == 500
    assert "boom" in data["error"]


def test_unknown_get_path_404(server):
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        urllib.request.urlopen(base(server) + "/nope", timeout=10)
    assert excinfo.value.code == 404


def test_shutdown_without_serve_forever_returns(fake_cameras):
    """未启动 serve_forever 时调用 shutdown/上下文管理器退出不得挂死。

    BaseServer.shutdown() 阻塞等待服务循环退出，循环从未运行时将永久等待，
    故 shutdown() 必须跳过它（死锁修复的回归测试）。
    """
    manager = CameraManager(index=0, camera_factory=fake_cameras)
    srv = CameraWebServer(host="127.0.0.1", port=0, open_browser=False, manager=manager)
    done = threading.Event()

    def stop():
        srv.shutdown()
        done.set()

    threading.Thread(target=stop, daemon=True).start()
    assert done.wait(timeout=5), "shutdown() 未启动 serve_forever 时未返回（挂死）"
