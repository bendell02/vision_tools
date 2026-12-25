"""config 单元测试：vision_tools.yaml 查找与解析。"""

import pytest

from vision_tools import config
from vision_tools.config import find_config_path, get_section, load_config

YAML_TEXT = """
camera:
  web:
    host: 0.0.0.0
    port: 9000
  snapshot_dir: shots
feishu:
  sender: bot
"""


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """隔离查找链：CWD 与仓库根都指向空临时目录，避免读到真实配置。"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "_REPO_ROOT", tmp_path / "repo")
    return tmp_path


def test_missing_config_returns_empty_dict(isolated):
    assert load_config() == {}
    assert find_config_path() is None


def test_explicit_missing_file_raises(isolated, tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "no_such.yaml")


def test_load_from_cwd(isolated, tmp_path):
    (tmp_path / "vision_tools.yaml").write_text(YAML_TEXT, encoding="utf-8")
    cfg = load_config()
    assert cfg["camera"]["web"]["port"] == 9000
    assert cfg["feishu"]["sender"] == "bot"


def test_repo_root_fallback(isolated, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "vision_tools.yaml").write_text(YAML_TEXT, encoding="utf-8")
    assert find_config_path() == repo / "vision_tools.yaml"
    assert load_config()["camera"]["snapshot_dir"] == "shots"


def test_cwd_takes_priority_over_repo_root(isolated, tmp_path):
    (tmp_path / "vision_tools.yaml").write_text(
        "camera: {web: {port: 1}}", encoding="utf-8"
    )
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "vision_tools.yaml").write_text(
        "camera: {web: {port: 2}}", encoding="utf-8"
    )
    assert load_config()["camera"]["web"]["port"] == 1


def test_explicit_path_overrides_all(isolated, tmp_path):
    other = tmp_path / "other.yaml"
    other.write_text("feishu: {sender: app}", encoding="utf-8")
    assert load_config(other)["feishu"]["sender"] == "app"


def test_empty_or_non_dict_yaml_returns_empty(isolated, tmp_path):
    (tmp_path / "vision_tools.yaml").write_text("# 只有注释\n", encoding="utf-8")
    assert load_config() == {}


def test_get_section(isolated):
    assert get_section({}, "x") == {}
    assert get_section({"x": 5}, "x") == {}  # 类型不是 dict 时按缺失处理
    assert get_section({"x": {"a": 1}}, "x") == {"a": 1}
