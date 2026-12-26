"""包级日志：彩色控制台 + 轮转文件，import 即生效（仿 pten 的日志系统）。

对外接口（由包级 ``__init__.py`` 再导出）：

- ``logger``: 全包共用的标准 logging logger（名字即包名 ``vision_tools``），
  包内部模块直连本文件导入（``from ..logging_setup import logger``）
- ``setup_logging(log_path=None, debug=None)``: 运行时切换日志文件路径 / 级别，幂等
- ``DEFAULT_LOG_PATH``: 默认日志文件名 ``vision_tools.log``（相对 CWD）

``import vision_tools`` 时按默认值初始化，并读取 ``vision_tools.yaml`` 的
``log`` 段（``path`` / ``debug``）调整路径与级别；日志初始化绝不能阻断
import，任何异常都只告警并回退（最差退化为仅控制台输出）。
默认值与行为细节详见 docs/logging.md。
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from .config import get_section, load_config

# 包级 logger：名字取包名而非本模块名，方便使用方 logging.getLogger("vision_tools") 接管
_PACKAGE_NAME = __name__.split(".")[0]
logger = logging.getLogger(_PACKAGE_NAME)
logger.setLevel(logging.INFO)

# 默认日志文件名跟随包名，避免硬编码；相对 CWD 解析
DEFAULT_LOG_PATH = _PACKAGE_NAME + ".log"
# 本模块创建的文件 handler；使用方自行追加的 handler 不受 setup_logging 影响
_file_handler = None


class LogColors:
    DEBUG = "\033[96m"
    INFO = "\033[92m"
    WARNING = "\033[93m"
    ERROR = "\033[91m"
    CRITICAL = "\033[41m\033[97m"
    RESET = "\033[0m"


class ColoredFormatter(logging.Formatter):
    # 级别→颜色映射为类常量，避免每条日志重建字典
    _LEVEL_COLORS = {
        logging.DEBUG: LogColors.DEBUG,
        logging.INFO: LogColors.INFO,
        logging.WARNING: LogColors.WARNING,
        logging.ERROR: LogColors.ERROR,
        logging.CRITICAL: LogColors.CRITICAL,
    }

    def format(self, record):
        text = super().format(record)
        # 输出被重定向到文件/管道（非 tty）时不着色，避免混入 ANSI 转义码
        if not sys.stderr.isatty():
            return text
        color = self._LEVEL_COLORS.get(record.levelno, LogColors.RESET)
        return f"{color}{text}{LogColors.RESET}"


_LOG_FORMAT = (
    "%(asctime)s | %(levelname)s | %(filename)s:%(lineno)d:%(funcName)s | %(message)s"
)

_MAX_BYTES = 30 * 1024 * 1024  # 30MB
_BACKUP_COUNT = 3
# delay=True：延迟到首次写入才创建文件，避免 import 阶段落下空的默认 vision_tools.log
# encoding="utf-8"：显式指定 UTF-8，避免在中文 Windows 上回退到 cp936(GBK) 导致日志中文乱码
_FILE_HANDLER_KWARGS = dict(
    maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, delay=True, encoding="utf-8"
)


def _ensure_log_dir(path):
    """确保日志文件所在目录存在；目录无法创建时抛出异常交由调用方回退。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _set_file_handler(path):
    """把本模块的文件 handler 切换为写入指定绝对路径；目录不可用时回退默认路径。

    先建新 handler、成功后才换下旧的：极端失败场景下旧 handler 仍在，日志不断流；
    只换下本模块创建的 handler，使用方自行追加的不受影响。
    """
    global _file_handler
    try:
        _ensure_log_dir(path)
    except Exception:
        # 路径不可用（目录无法创建、无权限等）时回退到默认路径，保证日志不丢
        path = os.path.abspath(DEFAULT_LOG_PATH)
        _ensure_log_dir(path)
    # delay=True 下构造 handler 不碰文件系统，成功构造后下面的换入换出不会中途失败
    fh = RotatingFileHandler(path, **_FILE_HANDLER_KWARGS)
    fh.setFormatter(logging.Formatter(_LOG_FORMAT))
    old, _file_handler = _file_handler, fh
    logger.addHandler(fh)
    if old is not None:
        logger.removeHandler(old)
        try:
            old.close()
        except Exception:
            pass


def setup_logging(log_path=None, debug=None):
    """配置日志文件 handler 与日志级别。

    :param log_path: 显式指定的日志文件路径。为空时使用默认值
        ``vision_tools.log``（相对 CWD）；目录不存在时自动创建，
        路径不可用时回退默认值
    :param debug: True 放开 DEBUG 级别，False 恢复 INFO，None（缺省）不调整。
        yaml ``log.debug`` 按此传入，否则调试日志被 INFO 级别挡掉
    """
    # 级别调整放在路径判重之前：路径未变时 debug 开关也要生效
    if debug is True:
        logger.setLevel(logging.DEBUG)
    elif debug is False:
        logger.setLevel(logging.INFO)
    target_abs = os.path.abspath(log_path or DEFAULT_LOG_PATH)
    if _file_handler is not None and target_abs == _file_handler.baseFilename:
        return  # 已是该路径，跳过重复配置
    _set_file_handler(target_abs)


def _apply_config_logging():
    """按 ``vision_tools.yaml`` 的 ``log`` 段（path / debug）初始化日志。

    配置文件缺失属正常情况（用默认值）；YAML 非法等异常只告警不抛出，
    保证 import vision_tools 不被日志配置阻断。
    """
    try:
        cfg = get_section(load_config(), "log")
        setup_logging(log_path=cfg.get("path"), debug=cfg.get("debug"))
    except Exception as e:
        msg = f"读取日志配置失败，使用默认日志设置: {e}"
        logger.warning(msg)


# import 即生效：console handler 不碰文件系统、始终附加；文件 handler 初始化
# 任何异常都只告警不外抛（最差退化为仅控制台输出），绝不阻断 import vision_tools
_console_handler = logging.StreamHandler()
_console_handler.setFormatter(ColoredFormatter(_LOG_FORMAT))
logger.addHandler(_console_handler)
try:
    setup_logging()
except Exception as e:
    msg = f"文件日志初始化失败，仅保留控制台输出: {e}"
    logger.warning(msg)
_apply_config_logging()
