"""wecom 单元测试：向 sys.modules 注入假 pten 模块，不联网、不依赖真实凭证。"""

import sys
import types
from typing import ClassVar

import pytest

from vision_tools.utils import WecomError, WecomNotifier


class FakeApiException(Exception):
    """替代 pten.base_api.ApiException。"""


class FakeSender:
    """bot/app 共用的假 sender：记录调用，模拟 pten 的 send_text/send_image。"""

    instances: ClassVar[list] = []

    def __init__(self, keys_filepath=None, webhook_key=None, **kwargs):
        self.keys_filepath = keys_filepath
        self.webhook_key = webhook_key
        self.calls = []
        FakeSender.instances.append(self)

    def send_text(self, content, **kwargs):
        self.calls.append(("send_text", content, kwargs))
        return {"errcode": 0}

    def send_image(self, image_path, **kwargs):
        self.calls.append(("send_image", image_path, kwargs))
        return {"errcode": 0}


@pytest.fixture
def fake_pten(monkeypatch):
    """拦截 wecom.py 的惰性导入，注入假 pten 子模块。"""
    FakeSender.instances = []

    wwmessager = types.ModuleType("pten.wwmessager")
    wwmessager.BotMsgSender = FakeSender
    wwmessager.AppMsgSender = FakeSender
    base_api = types.ModuleType("pten.base_api")
    base_api.ApiException = FakeApiException
    monkeypatch.setitem(sys.modules, "pten", types.ModuleType("pten"))
    monkeypatch.setitem(sys.modules, "pten.wwmessager", wwmessager)
    monkeypatch.setitem(sys.modules, "pten.base_api", base_api)


@pytest.fixture
def snapshot(tmp_path):
    path = tmp_path / "snap.png"
    path.write_bytes(b"fake png")
    return path


def test_bot_is_default_and_sends_image(fake_pten, snapshot):
    notifier = WecomNotifier()
    assert notifier.sender_type == "bot"
    resp = notifier.send_snapshot(snapshot)
    sender = FakeSender.instances[0]
    assert resp == {"errcode": 0}
    # 直接调用 pten 的 send_image，传字符串路径、无接收者参数
    assert sender.calls == [("send_image", str(snapshot), {})]


def test_caption_sends_text_first(fake_pten, snapshot):
    WecomNotifier().send_snapshot(snapshot, caption="测试截图")
    calls = FakeSender.instances[0].calls
    assert calls[0][:2] == ("send_text", "测试截图")
    assert calls[1][0] == "send_image"


def test_bot_keys_filepath_and_webhook_key_passed(fake_pten):
    WecomNotifier(
        {"sender": "bot", "keys_filepath": "D:/keys.ini", "webhook_key": "wk-123"}
    )
    sender = FakeSender.instances[0]
    assert sender.keys_filepath == "D:/keys.ini"
    assert sender.webhook_key == "wk-123"


def test_invalid_sender_raises(fake_pten):
    with pytest.raises(WecomError):
        WecomNotifier({"sender": "sms"})


def test_app_passes_receivers(fake_pten, snapshot):
    notifier = WecomNotifier(
        {
            "sender": "app",
            "touser": ["ZhangSan", "LiSi"],
            "toparty": ["研发部"],
            "totag": ["tag1"],
        }
    )
    notifier.send_snapshot(snapshot)
    _, path, kwargs = FakeSender.instances[0].calls[-1]
    assert path == str(snapshot)
    assert kwargs == {
        "touser": ["ZhangSan", "LiSi"],
        "toparty": ["研发部"],
        "totag": ["tag1"],
    }


def test_app_string_receiver_normalized_to_list(fake_pten):
    # 字符串按单个 ID 包成列表：pten 对接收者做 "|".join，直接传字符串会被逐字符拆开
    WecomNotifier({"sender": "app", "touser": "ZhangSan"}).send_text("hello")
    _, _, kwargs = FakeSender.instances[0].calls[-1]
    assert kwargs == {"touser": ["ZhangSan"]}


def test_app_chatid_passed(fake_pten):
    WecomNotifier({"sender": "app", "chatid": "wrkSFfCgAA"}).send_text("hello")
    _, _, kwargs = FakeSender.instances[0].calls[-1]
    assert kwargs == {"chatid": "wrkSFfCgAA"}


def test_app_without_receivers_sends_empty_kwargs(fake_pten):
    # 接收者全缺省时不传参数，由 pten 默认发全体成员（@all）
    WecomNotifier({"sender": "app"}).send_text("hello")
    _, _, kwargs = FakeSender.instances[0].calls[-1]
    assert kwargs == {}


def test_send_text(fake_pten):
    WecomNotifier().send_text("hello")
    assert FakeSender.instances[0].calls == [("send_text", "hello", {})]


def test_missing_file_raises(fake_pten, tmp_path):
    with pytest.raises(WecomError, match="不存在"):
        WecomNotifier().send_snapshot(tmp_path / "no_such.png")


def test_pten_api_error_wrapped_as_wecom_error(fake_pten, snapshot):
    notifier = WecomNotifier()
    sender = FakeSender.instances[0]

    def boom(*args, **kwargs):
        raise FakeApiException("errcode 93000: invalid webhook key")

    sender.send_image = boom
    with pytest.raises(WecomError, match="企业微信接口调用失败"):
        notifier.send_snapshot(snapshot)


def test_not_implemented_wrapped_with_upgrade_hint(fake_pten, snapshot):
    """pten 缺方法实现时抛裸 NotImplementedError，须包装为带升级提示的
    WecomError，避免击穿 HTTP 层。"""
    notifier = WecomNotifier()
    sender = FakeSender.instances[0]

    def boom(*args, **kwargs):
        raise NotImplementedError

    sender.send_image = boom
    with pytest.raises(WecomError, match="版本过旧.*send_image.*升级 pten"):
        notifier.send_snapshot(snapshot)


def test_missing_method_wrapped_with_upgrade_hint(fake_pten, snapshot, monkeypatch):
    """更旧的 pten 连 send_image 属性都没有，AttributeError 同样须包装为
    带升级提示的 WecomError，避免击穿 HTTP 层。"""
    notifier = WecomNotifier()
    monkeypatch.delattr(FakeSender, "send_image")
    with pytest.raises(WecomError, match="版本过旧.*send_image.*升级 pten"):
        notifier.send_snapshot(snapshot)


def test_missing_pten_raises_helpful_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "pten", None)
    monkeypatch.setitem(sys.modules, "pten.wwmessager", None)
    monkeypatch.setitem(sys.modules, "pten.base_api", None)
    with pytest.raises(WecomError, match="pten"):
        WecomNotifier()


def test_sender_init_error_wrapped_as_wecom_error(fake_pten, monkeypatch):
    """pten 构造期裸异常（如 keys 文件缺失）须包装为 WecomError。

    裸异常会击穿 HTTP 层的 except 链，连接无响应断开，前端只见 "Failed to fetch"。
    """

    def boom(**kwargs):
        raise FileNotFoundError("Can not find keys file, tried: pten_keys.ini")

    monkeypatch.setattr(sys.modules["pten.wwmessager"], "BotMsgSender", boom)
    with pytest.raises(WecomError, match="初始化企业微信发送器失败"):
        WecomNotifier()
