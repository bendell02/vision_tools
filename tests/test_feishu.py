"""feishu 单元测试：向 sys.modules 注入假 pten 模块，不联网、不依赖真实凭证。"""

import sys
import types
from typing import ClassVar

import pytest

from vision_tools.utils import FeishuError, FeishuNotifier


class FakeApiException(Exception):
    """替代 pten.base_api.ApiException。"""


class FakeSender:
    """bot/app 共用的假 sender：记录调用，模拟 pten 的 send_text/send_image。"""

    instances: ClassVar[list] = []

    def __init__(self, keys_filepath=None, **kwargs):
        self.keys_filepath = keys_filepath
        self.calls = []
        FakeSender.instances.append(self)

    def send_text(self, content, **kwargs):
        self.calls.append(("send_text", content, kwargs))
        return {"code": 0}

    def send_image(self, image_path, **kwargs):
        self.calls.append(("send_image", image_path, kwargs))
        return {"code": 0}


@pytest.fixture
def fake_pten(monkeypatch):
    """拦截 feishu.py 的惰性导入，注入假 pten 子模块。"""
    FakeSender.instances = []

    fs_messager = types.ModuleType("pten.fs_messager")
    fs_messager.FsBotMsgSender = FakeSender
    fs_messager.FsAppMsgSender = FakeSender
    base_api = types.ModuleType("pten.base_api")
    base_api.ApiException = FakeApiException
    monkeypatch.setitem(sys.modules, "pten", types.ModuleType("pten"))
    monkeypatch.setitem(sys.modules, "pten.fs_messager", fs_messager)
    monkeypatch.setitem(sys.modules, "pten.base_api", base_api)


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / "snap.png"
    path.write_bytes(b"fake png")
    return path


def test_bot_is_default_and_sends_image(fake_pten, snapshot):
    notifier = FeishuNotifier()
    assert notifier.sender_type == "bot"
    resp = notifier.send_snapshot(snapshot)
    sender = FakeSender.instances[0]
    assert resp == {"code": 0}
    # 直接调用 pten 的 send_image，传字符串路径、无接收者参数
    assert sender.calls == [("send_image", str(snapshot), {})]


def test_caption_sends_text_first(fake_pten, snapshot):
    FeishuNotifier().send_snapshot(snapshot, caption="测试截图")
    calls = FakeSender.instances[0].calls
    assert calls[0][:2] == ("send_text", "测试截图")
    assert calls[1][0] == "send_image"


def test_keys_filepath_passed(fake_pten):
    FeishuNotifier({"sender": "bot", "keys_filepath": "D:/keys.ini"})
    assert FakeSender.instances[0].keys_filepath == "D:/keys.ini"


def test_invalid_sender_raises(fake_pten):
    with pytest.raises(FeishuError):
        FeishuNotifier({"sender": "sms"})


def test_app_passes_receive_id(fake_pten, snapshot):
    notifier = FeishuNotifier(
        {"sender": "app", "receive_id": "oc_x", "receive_id_type": "chat_id"}
    )
    notifier.send_snapshot(snapshot)
    _, path, kwargs = FakeSender.instances[0].calls[-1]
    assert path == str(snapshot)
    assert kwargs == {"receive_id": "oc_x", "receive_id_type": "chat_id"}


def test_app_receive_id_defaults_to_none(fake_pten, snapshot):
    # 未配置时传 None，由 pten 回退其 [fs] 段的默认接收者
    FeishuNotifier({"sender": "app"}).send_snapshot(snapshot)
    _, _, kwargs = FakeSender.instances[0].calls[-1]
    assert kwargs == {"receive_id": None, "receive_id_type": None}


def test_send_text(fake_pten):
    FeishuNotifier().send_text("hello")
    assert FakeSender.instances[0].calls == [("send_text", "hello", {})]


def test_missing_file_raises(fake_pten, tmp_path):
    with pytest.raises(FeishuError, match="不存在"):
        FeishuNotifier().send_snapshot(tmp_path / "no_such.png")


def test_pten_api_error_wrapped_as_feishu_error(fake_pten, snapshot):
    notifier = FeishuNotifier()
    sender = FakeSender.instances[0]

    def boom(*args, **kwargs):
        raise FakeApiException("errcode 9499: webhook 失效")

    sender.send_image = boom
    with pytest.raises(FeishuError, match="飞书接口调用失败"):
        notifier.send_snapshot(snapshot)


def test_not_implemented_wrapped_with_upgrade_hint(fake_pten, snapshot):
    """旧版 pten 未实现 send_image 时抛裸 NotImplementedError，须包装为
    带升级提示的 FeishuError，避免击穿 HTTP 层。"""
    notifier = FeishuNotifier()
    sender = FakeSender.instances[0]

    def boom(*args, **kwargs):
        raise NotImplementedError

    sender.send_image = boom
    with pytest.raises(FeishuError, match="版本过旧.*send_image.*升级 pten"):
        notifier.send_snapshot(snapshot)


def test_missing_method_wrapped_with_upgrade_hint(fake_pten, snapshot, monkeypatch):
    """更旧的 pten 连 send_image 属性都没有，AttributeError 同样须包装为
    带升级提示的 FeishuError，避免击穿 HTTP 层。"""
    notifier = FeishuNotifier()
    monkeypatch.delattr(FakeSender, "send_image")
    with pytest.raises(FeishuError, match="版本过旧.*send_image.*升级 pten"):
        notifier.send_snapshot(snapshot)


def test_missing_pten_raises_helpful_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "pten", None)
    monkeypatch.setitem(sys.modules, "pten.fs_messager", None)
    monkeypatch.setitem(sys.modules, "pten.base_api", None)
    with pytest.raises(FeishuError, match="pten"):
        FeishuNotifier()


def test_sender_init_error_wrapped_as_feishu_error(fake_pten, monkeypatch):
    """pten 构造期裸异常（如 keys 文件缺失）须包装为 FeishuError。

    裸异常会击穿 HTTP 层的 except 链，连接无响应断开，前端只见 "Failed to fetch"。
    """

    def boom(**kwargs):
        raise FileNotFoundError("Can not find keys file, tried: pten_keys.ini")

    monkeypatch.setattr(sys.modules["pten.fs_messager"], "FsBotMsgSender", boom)
    with pytest.raises(FeishuError, match="初始化飞书发送器失败"):
        FeishuNotifier()
