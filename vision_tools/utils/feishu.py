"""飞书通知：基于 pten 发送文本与截图消息。

pten 是**可选依赖**（本机安装，不在 requirements.txt 中），本模块惰性导入，
未安装时仅在真正发送时报错，不影响 vision_tools 其他功能。

两种发送方式（配置 ``feishu.sender``），均支持发送截图图片：

- ``bot``：群自定义机器人 webhook 发到群聊；图片上传由 pten 以应用身份完成
  （需 pten keys 的 [fs] 段配置 app_id/app_secret）
- ``app``：自建应用直接发给指定接收者（receive_id）

发送失败（含 pten 的 ApiException/ValidationError）统一包装为 FeishuError。
配置示例见仓库根目录 ``vision_tools_example.yaml`` 的 ``feishu`` 段
（复制为 ``vision_tools.yaml`` 使用；运行配置已 gitignore）。
"""

from pathlib import Path


class FeishuError(RuntimeError):
    """pten 缺失、配置不全或飞书接口调用失败。"""


def _import_pten():
    """惰性导入 pten 中用到的名字，未安装时给出可操作的提示。"""
    try:
        from pten.base_api import ApiException
        from pten.fs_messager import FsAppMsgSender, FsBotMsgSender
    except ImportError as e:
        raise FeishuError(
            "发送飞书消息需要 pten 库，请先安装（pip install pten）"
        ) from e
    return FsBotMsgSender, FsAppMsgSender, ApiException


class FeishuNotifier:
    """飞书通知发送器，直接调用 pten 的 send_text / send_image 接口。

    :param config: ``vision_tools.yaml`` 中 ``feishu`` 段的 dict，可用键：
        ``sender``（bot/app，默认 bot）、``keys_filepath``（pten keys 文件路径）、
        ``receive_id`` / ``receive_id_type``（app 模式接收者，缺省由 pten
        回退其 [fs] 段配置）
    :raises FeishuError: pten 未安装或 sender 不合法
    """

    def __init__(self, config=None):
        cfg = config or {}
        self.sender_type = str(cfg.get("sender") or "bot").lower()
        if self.sender_type not in ("bot", "app"):
            raise FeishuError(
                f"feishu.sender 只能是 bot 或 app，当前为: {self.sender_type}"
            )

        FsBotMsgSender, FsAppMsgSender, ApiException = _import_pten()
        self._api_exception = ApiException
        keys_filepath = cfg.get("keys_filepath") or None
        self._send_kwargs = {}
        try:
            if self.sender_type == "bot":
                self._sender = FsBotMsgSender(keys_filepath=keys_filepath)
            else:
                self._sender = FsAppMsgSender(keys_filepath=keys_filepath)
                # 接收者未配置（None）时由 pten 回退其 [fs] 段的默认值
                self._send_kwargs = {
                    "receive_id": cfg.get("receive_id"),
                    "receive_id_type": cfg.get("receive_id_type"),
                }
        except Exception as e:
            # pten 构造期错误（keys 文件缺失、[fs] 段缺键等）不经 _call 的包装，
            # 在此统一转 FeishuError：裸异常会击穿 HTTP 层，前端只见断连
            raise FeishuError(f"初始化飞书发送器失败: {e}") from e

    def send_text(self, text):
        """发送纯文本消息。"""
        return self._call("send_text", text)

    def send_snapshot(self, image_path, caption=None):
        """发送截图图片消息；caption 非空时先发一条文本。

        :param image_path: 截图本地路径（JPEG/PNG/BMP/WEBP 等，不超过 10MB）
        :return: 飞书接口响应 dict
        :raises FeishuError: 文件不存在或接口调用失败
        """
        path = Path(image_path)
        if not path.is_file():
            raise FeishuError(f"截图文件不存在: {path}")
        if caption:
            self.send_text(caption)
        return self._call("send_image", str(path))

    def _call(self, method, *args):
        """调用 pten sender 方法；app 模式接收者参数随 _send_kwargs 附加，错误包装为 FeishuError。"""
        try:
            return getattr(self._sender, method)(*args, **self._send_kwargs)
        except self._api_exception as e:
            raise FeishuError(f"飞书接口调用失败: {e}") from e
