"""logging_setup 单元测试：默认配置、setup_logging 幂等/回退/级别、yaml log 段集成。"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from types import SimpleNamespace

import pytest

from vision_tools import DEFAULT_LOG_PATH, logging_setup, logger, setup_logging


def file_handlers():
    return [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]


def current_file_path():
    """本模块文件 handler 实际写入的绝对路径（无文件 handler 时返回 None）。"""
    handler = logging_setup._file_handler
    return handler.baseFilename if handler is not None else None


@pytest.fixture
def restore_logging(isolated_config):
    """快照并还原日志全局状态（文件 handler 与级别）；配置查找已由 isolated_config 隔离。"""
    saved_handler = logging_setup._file_handler
    saved_level = logger.level
    yield
    # 测试期间换入的 handler 移除并关闭，换回原来的（delay=True，重新挂载不落文件）
    handler = logging_setup._file_handler
    if handler is not saved_handler:
        if handler is not None:
            logger.removeHandler(handler)
            handler.close()
        logging_setup._file_handler = saved_handler
        if saved_handler is not None:
            logger.addHandler(saved_handler)
    logger.setLevel(saved_level)


def test_package_logger_defaults(restore_logging):
    assert logger.name == "vision_tools"
    assert DEFAULT_LOG_PATH == "vision_tools.log"
    # import 即附加控制台 handler 与唯一一个轮转文件 handler
    assert any(type(h) is logging.StreamHandler for h in logger.handlers)
    assert len(file_handlers()) == 1


def warning_record():
    """构造一条 WARNING 记录，供控制台格式测试共用。"""
    return logging.LogRecord(
        "vision_tools", logging.WARNING, "f.py", 3, "警告消息", (), None
    )


def test_console_formatter_is_colored(restore_logging, monkeypatch):
    # 伪造 tty：pytest 把 sys.stderr 换成捕获流（isatty 恒为 False），不伪造走不到着色分支
    monkeypatch.setattr(sys, "stderr", SimpleNamespace(isatty=lambda: True))
    console = next(h for h in logger.handlers if type(h) is logging.StreamHandler)
    assert isinstance(console.formatter, logging_setup.ColoredFormatter)
    text = console.formatter.format(warning_record())
    assert text.startswith(logging_setup.LogColors.WARNING)
    assert text.endswith(logging_setup.LogColors.RESET)
    assert "警告消息" in text


def test_console_formatter_plain_when_redirected(restore_logging, monkeypatch):
    # 重定向到文件/管道（非 tty）时退化为纯文本，不混入 ANSI 转义码
    monkeypatch.setattr(sys, "stderr", SimpleNamespace(isatty=lambda: False))
    console = next(h for h in logger.handlers if type(h) is logging.StreamHandler)
    text = console.formatter.format(warning_record())
    assert "\033[" not in text
    assert "警告消息" in text


def test_setup_logging_switches_file_path(restore_logging, tmp_path):
    target = tmp_path / "logs" / "app.log"
    setup_logging(str(target))
    handlers = file_handlers()
    assert len(handlers) == 1
    handler = handlers[0]
    assert handler.baseFilename == os.path.abspath(str(target))
    # 轮转参数：单文件 30MB、保留 3 个备份、显式 UTF-8
    assert handler.maxBytes == 30 * 1024 * 1024
    assert handler.backupCount == 3
    assert handler.encoding == "utf-8"
    # 父目录自动创建；delay=True 首次写入前不落文件
    assert target.parent.is_dir()
    assert not target.exists()


def test_setup_logging_idempotent(restore_logging, tmp_path):
    target = str(tmp_path / "app.log")
    setup_logging(target)
    count = len(logger.handlers)
    setup_logging(target)
    assert len(logger.handlers) == count
    assert len(file_handlers()) == 1


def test_setup_logging_keeps_user_file_handler(restore_logging, tmp_path):
    # 使用方自行追加的同类型 handler 不被 setup_logging 移除
    user_handler = RotatingFileHandler(
        str(tmp_path / "user.log"), delay=True, encoding="utf-8"
    )
    logger.addHandler(user_handler)
    try:
        setup_logging(str(tmp_path / "switched.log"))
        assert user_handler in logger.handlers
        assert current_file_path() == os.path.abspath(str(tmp_path / "switched.log"))
    finally:
        logger.removeHandler(user_handler)
        user_handler.close()


def test_setup_logging_debug_toggle(restore_logging, tmp_path):
    target = str(tmp_path / "app.log")
    setup_logging(log_path=target, debug=False)
    assert logger.level == logging.INFO
    setup_logging(log_path=target, debug=True)
    assert logger.level == logging.DEBUG
    # 路径未变 + debug=None（缺省）：级别不动、不重复配置 handler
    count = len(logger.handlers)
    setup_logging(log_path=target)
    assert logger.level == logging.DEBUG
    assert len(logger.handlers) == count


def test_log_file_written_utf8(restore_logging, tmp_path):
    target = tmp_path / "app.log"
    setup_logging(str(target))
    logger.info("中文日志内容")
    text = target.read_text(encoding="utf-8")
    assert "中文日志内容" in text
    assert "INFO" in text
    # 格式带 文件名:行号:函数名
    assert "test_log_file_written_utf8" in text


def test_invalid_path_falls_back_to_default(restore_logging, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("不是目录", encoding="utf-8")
    setup_logging(str(blocker / "sub" / "app.log"))
    # 目录无法创建时回退默认路径（CWD 已隔离到 tmp_path），保证日志不丢
    assert len(file_handlers()) == 1
    assert current_file_path() == os.path.abspath(DEFAULT_LOG_PATH)


def test_apply_config_logging_from_yaml(restore_logging, tmp_path):
    yaml_text = "log:\n  path: logs/from_yaml.log\n  debug: true\n"
    (tmp_path / "vision_tools.yaml").write_text(yaml_text, encoding="utf-8")
    logging_setup._apply_config_logging()
    expected = os.path.abspath(str(tmp_path / "logs" / "from_yaml.log"))
    assert current_file_path() == expected
    assert logger.level == logging.DEBUG


def test_apply_config_logging_without_log_section(restore_logging, tmp_path):
    (tmp_path / "vision_tools.yaml").write_text(
        "camera: {web: {port: 1}}\n", encoding="utf-8"
    )
    logging_setup._apply_config_logging()
    # 无 log 段时回默认值：vision_tools.log（相对 CWD）+ INFO
    assert current_file_path() == os.path.abspath(DEFAULT_LOG_PATH)
    assert logger.level == logging.INFO


def test_apply_config_logging_broken_yaml_keeps_current(restore_logging, tmp_path):
    # 先切到 tmp 下的日志，坏配置触发的告警不写仓库根默认日志
    setup_logging(str(tmp_path / "current.log"))
    (tmp_path / "vision_tools.yaml").write_text("log: [未闭合\n", encoding="utf-8")
    before = current_file_path()
    logging_setup._apply_config_logging()  # 只告警不抛出，不阻断 import
    assert current_file_path() == before
