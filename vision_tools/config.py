"""配置加载：vision_tools.yaml。

查找顺序：
1. 显式传入的路径（文件不存在时报错，不回退）
2. 当前工作目录 ``./vision_tools.yaml``
3. 仓库根目录（包目录的上一级，便于从源码树任意位置运行）

均未命中时返回空 dict，各模块使用内置默认值。
"""

from pathlib import Path

import yaml

DEFAULT_CONFIG_FILENAME = "vision_tools.yaml"

# 仓库根目录：<repo>/vision_tools/config.py → parent.parent
_REPO_ROOT = Path(__file__).resolve().parent.parent


def find_config_path(explicit=None):
    """按查找顺序解析配置文件路径，返回 Path；未找到返回 None。

    :param explicit: 显式路径；指定但文件不存在时抛 FileNotFoundError
    """
    if explicit is not None:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"配置文件不存在: {path}")
        return path

    for base in (Path.cwd(), _REPO_ROOT):
        candidate = base / DEFAULT_CONFIG_FILENAME
        if candidate.is_file():
            return candidate
    return None


def load_config(path=None):
    """加载配置并返回 dict；无配置文件时返回 {}。"""
    config_path = find_config_path(path)
    if config_path is None:
        return {}
    with open(config_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}


def get_section(cfg, name):
    """安全读取子段：缺失或类型不是 dict 时返回 {}。"""
    section = cfg.get(name)
    return section if isinstance(section, dict) else {}
