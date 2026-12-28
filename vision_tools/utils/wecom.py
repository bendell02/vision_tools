"""企业微信通知：基于 pten 发送文本与截图消息。

pten 是**可选依赖**（本机安装，不在 requirements.txt 中），本模块惰性导入，
未安装时仅在真正发送时报错，不影响 vision_tools 其他功能。

两种发送方式（配置 ``wecom.sender``），均支持发送截图图片
（企微图片消息限 JPG/PNG 且不超过 2MB，由 pten 校验）：

- ``bot``：群机器人 webhook 发到群聊（凭证：pten keys [ww] 段 webhook_key，
  也可由配置 ``wecom.webhook_key`` 直接指定）
- ``app``：自建应用发给指定接收者（touser/toparty/totag 或 chatid，
  接收者全部缺省时默认发全体成员；凭证：[ww] 段 corpid/app_secret/app_agentid）

发送失败（含 pten 的 ApiException/ValidationError）统一包装为 WecomError。
配置示例见仓库根目录 ``vision_tools_example.yaml`` 的 ``wecom`` 段
（复制为 ``vision_tools.yaml`` 使用；运行配置已 gitignore）。
"""

from ._pten_notifier import PtenNotifier


class WecomError(RuntimeError):
    """pten 缺失、配置不全或企业微信接口调用失败。"""


def _as_id_list(value):
    """接收者配置值转列表：None 保持 None，字符串视为单个 ID，其余按列表转换。

    字符串必须包成单元素列表：pten 对接收者做 ``"|".join(ids)``，
    直接传字符串会被逐字符拆开。
    """
    if value is None:
        return None
    return [value] if isinstance(value, str) else list(value)


class WecomNotifier(PtenNotifier):
    """企业微信通知发送器，直接调用 pten 的 send_text / send_image 接口。

    :param config: ``vision_tools.yaml`` 中 ``wecom`` 段的 dict，可用键：
        ``sender``（bot/app，默认 bot）、``keys_filepath``（pten keys 文件路径）、
        ``webhook_key``（bot 模式，缺省读 pten keys [ww] 段）、
        ``touser`` / ``toparty`` / ``totag``（app 模式接收者，字符串或列表）、
        ``chatid``（app 模式群聊 ID，优先于前三者）；app 模式接收者全部
        缺省时由 pten 默认发全体成员（@all）
    :raises WecomError: pten 未安装或 sender 不合法
    """

    error_class = WecomError
    channel_name = "企业微信"
    config_section = "wecom"

    def _import_pten(self):
        """惰性导入 pten 中用到的名字，未安装时给出可操作的提示。"""
        try:
            from pten.base_api import ApiException
            from pten.wwmessager import AppMsgSender, BotMsgSender
        except ImportError as e:
            msg = "发送企业微信消息需要 pten 库，请先安装（pip install pten）"
            raise WecomError(msg) from e
        return BotMsgSender, AppMsgSender, ApiException

    def _build_sender(self, bot_cls, app_cls, cfg):
        keys_filepath = cfg.get("keys_filepath") or None
        if self.sender_type == "bot":
            # webhook_key 未配置（None）时由 pten 回退其 [ww] 段的默认值
            sender = bot_cls(
                keys_filepath=keys_filepath,
                webhook_key=cfg.get("webhook_key") or None,
            )
            return sender, {}
        sender = app_cls(keys_filepath=keys_filepath)
        send_kwargs = {}
        # 接收者全部缺省（空 kwargs）时由 pten 默认发全体成员（@all）
        for key in ("touser", "toparty", "totag"):
            ids = _as_id_list(cfg.get(key))
            if ids:
                send_kwargs[key] = ids
        if cfg.get("chatid"):
            send_kwargs["chatid"] = str(cfg["chatid"])
        return sender, send_kwargs
