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

from pathlib import Path


class WecomError(RuntimeError):
    """pten 缺失、配置不全或企业微信接口调用失败。"""


def _import_pten():
    """惰性导入 pten 中用到的名字，未安装时给出可操作的提示。"""
    try:
        from pten.base_api import ApiException
        from pten.wwmessager import AppMsgSender, BotMsgSender
    except ImportError as e:
        raise WecomError(
            "发送企业微信消息需要 pten 库，请先安装（pip install pten）"
        ) from e
    return BotMsgSender, AppMsgSender, ApiException


def _as_id_list(value):
    """接收者配置值转列表：None 保持 None，字符串视为单个 ID，其余按列表转换。

    字符串必须包成单元素列表：pten 对接收者做 ``"|".join(ids)``，
    直接传字符串会被逐字符拆开。
    """
    if value is None:
        return None
    return [value] if isinstance(value, str) else list(value)


class WecomNotifier:
    """企业微信通知发送器，直接调用 pten 的 send_text / send_image 接口。

    :param config: ``vision_tools.yaml`` 中 ``wecom`` 段的 dict，可用键：
        ``sender``（bot/app，默认 bot）、``keys_filepath``（pten keys 文件路径）、
        ``webhook_key``（bot 模式，缺省读 pten keys [ww] 段）、
        ``touser`` / ``toparty`` / ``totag``（app 模式接收者，字符串或列表）、
        ``chatid``（app 模式群聊 ID，优先于前三者）；app 模式接收者全部
        缺省时由 pten 默认发全体成员（@all）
    :raises WecomError: pten 未安装或 sender 不合法
    """

    def __init__(self, config=None):
        cfg = config or {}
        self.sender_type = str(cfg.get("sender") or "bot").lower()
        if self.sender_type not in ("bot", "app"):
            raise WecomError(
                f"wecom.sender 只能是 bot 或 app，当前为: {self.sender_type}"
            )

        BotMsgSender, AppMsgSender, ApiException = _import_pten()
        self._api_exception = ApiException
        keys_filepath = cfg.get("keys_filepath") or None
        self._send_kwargs = {}
        try:
            if self.sender_type == "bot":
                # webhook_key 未配置（None）时由 pten 回退其 [ww] 段的默认值
                self._sender = BotMsgSender(
                    keys_filepath=keys_filepath,
                    webhook_key=cfg.get("webhook_key") or None,
                )
            else:
                self._sender = AppMsgSender(keys_filepath=keys_filepath)
                # 接收者全部缺省（空 kwargs）时由 pten 默认发全体成员（@all）
                for key in ("touser", "toparty", "totag"):
                    ids = _as_id_list(cfg.get(key))
                    if ids:
                        self._send_kwargs[key] = ids
                if cfg.get("chatid"):
                    self._send_kwargs["chatid"] = str(cfg["chatid"])
        except Exception as e:
            # pten 构造期错误（keys 文件缺失、[ww] 段缺键等）不经 _call 的包装，
            # 在此统一转 WecomError：裸异常会击穿 HTTP 层，前端只见断连
            raise WecomError(f"初始化企业微信发送器失败: {e}") from e

    def send_text(self, text):
        """发送纯文本消息。"""
        return self._call("send_text", text)

    def send_snapshot(self, image_path, caption=None):
        """发送截图图片消息；caption 非空时先发一条文本。

        :param image_path: 截图本地路径（企微图片限 JPG/PNG 且不超过 2MB）
        :return: 企业微信接口响应 dict
        :raises WecomError: 文件不存在或接口调用失败
        """
        path = Path(image_path)
        if not path.is_file():
            raise WecomError(f"截图文件不存在: {path}")
        if caption:
            self.send_text(caption)
        return self._call("send_image", str(path))

    def _call(self, method, *args):
        """调用 pten sender 方法；app 模式接收者参数随 _send_kwargs 附加，错误包装为 WecomError。"""
        try:
            return getattr(self._sender, method)(*args, **self._send_kwargs)
        except self._api_exception as e:
            raise WecomError(f"企业微信接口调用失败: {e}") from e
