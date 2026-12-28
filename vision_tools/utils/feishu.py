"""飞书通知：基于 pten 发送文本与截图消息。

pten 是**可选依赖**（本机安装，不在 requirements.txt 中），本模块惰性导入，
未安装时仅在真正发送时报错，不影响 vision_tools 其他功能。

两种发送方式（配置 ``feishu.sender``），均支持发送截图图片
（JPEG/PNG/BMP/WEBP 等，不超过 10MB，由 pten 校验）：

- ``bot``：群自定义机器人 webhook 发到群聊；图片上传由 pten 以应用身份完成
  （需 pten keys 的 [fs] 段配置 app_id/app_secret）
- ``app``：自建应用直接发给指定接收者（receive_id）

发送失败（含 pten 的 ApiException/ValidationError）统一包装为 FeishuError。
配置示例见仓库根目录 ``vision_tools_example.yaml`` 的 ``feishu`` 段
（复制为 ``vision_tools.yaml`` 使用；运行配置已 gitignore）。
"""

from ._pten_notifier import PtenNotifier


class FeishuError(RuntimeError):
    """pten 缺失、配置不全或飞书接口调用失败。"""


class FeishuNotifier(PtenNotifier):
    """飞书通知发送器，直接调用 pten 的 send_text / send_image 接口。

    :param config: ``vision_tools.yaml`` 中 ``feishu`` 段的 dict，可用键：
        ``sender``（bot/app，默认 bot）、``keys_filepath``（pten keys 文件路径）、
        ``receive_id`` / ``receive_id_type``（app 模式接收者，缺省由 pten
        回退其 [fs] 段配置）
    :raises FeishuError: pten 未安装或 sender 不合法
    """

    error_class = FeishuError
    channel_name = "飞书"
    config_section = "feishu"

    def _import_pten(self):
        """惰性导入 pten 中用到的名字，未安装时给出可操作的提示。"""
        try:
            from pten.base_api import ApiException
            from pten.fs_messager import FsAppMsgSender, FsBotMsgSender
        except ImportError as e:
            msg = "发送飞书消息需要 pten 库，请先安装（pip install pten）"
            raise FeishuError(msg) from e
        return FsBotMsgSender, FsAppMsgSender, ApiException

    def _build_sender(self, bot_cls, app_cls, cfg):
        keys_filepath = cfg.get("keys_filepath") or None
        if self.sender_type == "bot":
            return bot_cls(keys_filepath=keys_filepath), {}
        sender = app_cls(keys_filepath=keys_filepath)
        # 接收者未配置（None）时由 pten 回退其 [fs] 段的默认值
        send_kwargs = {
            "receive_id": cfg.get("receive_id"),
            "receive_id_type": cfg.get("receive_id_type"),
        }
        return sender, send_kwargs
