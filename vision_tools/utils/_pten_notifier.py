"""飞书/企业微信通知发送器的公共骨架（内部模块，不在 utils/__init__.py 再导出）。

两渠道结构一致：bot/app 校验、pten 惰性导入、构造期与调用期错误包装、
send_text / send_snapshot 流程；渠道差异由子类以钩子提供：

- ``_import_pten()``：返回 (bot 发送类, app 发送类, pten ApiException)
- ``_build_sender(bot_cls, app_cls, cfg)``：构造 pten sender，返回 (sender, send_kwargs)
"""

from pathlib import Path


class PtenNotifier:
    """pten 渠道通知发送器基类，直接调用 pten 的 send_text / send_image 接口。

    子类须覆写 ``error_class`` / ``channel_name`` / ``config_section`` 与两个钩子。

    :param config: ``vision_tools.yaml`` 对应渠道段的 dict，公共键：
        ``sender``（bot/app，默认 bot）、``keys_filepath``（pten keys 文件路径），
        渠道特有键由子类 ``_build_sender`` 消费
    :raises RuntimeError: pten 未安装或 sender 不合法（实际抛出子类 error_class）
    """

    # 渠道错误类（RuntimeError 子类）、渠道中文名、配置段名——由子类覆写
    error_class = RuntimeError
    channel_name = ""
    config_section = ""

    def __init__(self, config=None):
        cfg = config or {}
        self.sender_type = str(cfg.get("sender") or "bot").lower()
        if self.sender_type not in ("bot", "app"):
            msg = f"{self.config_section}.sender 只能是 bot 或 app，当前为: {self.sender_type}"
            raise self.error_class(msg)

        bot_cls, app_cls, self._api_exception = self._import_pten()
        try:
            self._sender, self._send_kwargs = self._build_sender(bot_cls, app_cls, cfg)
        except self.error_class:
            # 子类已按渠道错误抛出（如配置校验），保持原消息不再套一层
            raise
        except Exception as e:
            # pten 构造期错误（keys 文件缺失、凭证段缺键等）不经 _call 的包装，
            # 在此统一转渠道错误：裸异常会击穿 HTTP 层，前端只见断连
            raise self.error_class(f"初始化{self.channel_name}发送器失败: {e}") from e

    def _import_pten(self):
        """惰性导入 pten，返回 (bot 发送类, app 发送类, ApiException)；未安装抛 error_class。"""
        raise NotImplementedError

    def _build_sender(self, bot_cls, app_cls, cfg):
        """按 sender_type 构造 pten sender，返回 (sender, send_kwargs)；bot 模式 send_kwargs 为空。"""
        raise NotImplementedError

    def send_text(self, text):
        """发送纯文本消息。"""
        return self._call("send_text", text)

    def send_snapshot(self, image_path, caption=None):
        """发送截图图片消息；caption 非空时先发一条文本。

        :param image_path: 截图本地路径（格式与大小限制由 pten 按渠道校验，见子类模块 docstring）
        :return: 渠道接口响应 dict
        :raises RuntimeError: 文件不存在或接口调用失败（实际抛出子类 error_class）
        """
        path = Path(image_path)
        if not path.is_file():
            raise self.error_class(f"截图文件不存在: {path}")
        if caption:
            self.send_text(caption)
        return self._call("send_image", str(path))

    def _call(self, method, *args):
        """调用 pten sender 方法；app 模式接收者参数随 _send_kwargs 附加，错误包装为 error_class。"""
        try:
            return getattr(self._sender, method)(*args, **self._send_kwargs)
        except self._api_exception as e:
            raise self.error_class(f"{self.channel_name}接口调用失败: {e}") from e
        except (NotImplementedError, AttributeError) as e:
            # 旧版 pten 缺方法实现抛裸 NotImplementedError，更旧的连方法属性都没有
            msg = f"当前安装的 pten 版本过旧，未实现{self.channel_name} {method}，请升级 pten"
            raise self.error_class(msg) from e
