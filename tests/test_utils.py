"""utils.image_io 单元测试：中文路径读写、编码参数与快照保存。"""

import cv2
import numpy as np
import pytest

from vision_tools.utils import imread, imwrite, save_snapshot


def test_imwrite_imread_roundtrip_chinese_path(tmp_path, frame):
    path = tmp_path / "子目录" / "测试图片.png"
    assert imwrite(path, frame) is True
    loaded = imread(path)
    assert loaded is not None
    assert np.array_equal(loaded, frame)  # PNG 无损，应完全一致


def test_imwrite_creates_parent_dirs(tmp_path, frame):
    path = tmp_path / "a" / "b" / "img.png"
    imwrite(path, frame)
    assert path.is_file()


def test_imwrite_without_extension_encodes_png(tmp_path, frame):
    path = tmp_path / "无扩展名"
    imwrite(path, frame)
    loaded = imread(path)
    assert np.array_equal(loaded, frame)


def test_imwrite_with_jpeg_params(tmp_path):
    rng = np.random.default_rng(0)
    noise = rng.integers(0, 256, (48, 64, 3), dtype=np.uint8)  # 噪声图让质量差异可测
    high = tmp_path / "high.jpg"
    low = tmp_path / "low.jpg"
    imwrite(high, noise, [cv2.IMWRITE_JPEG_QUALITY, 95])
    imwrite(low, noise, [cv2.IMWRITE_JPEG_QUALITY, 10])
    assert low.stat().st_size < high.stat().st_size  # params 确实传到了编码器
    assert imread(high) is not None


def test_imread_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        imread(tmp_path / "不存在.png")


def test_imread_undecodable_returns_none(tmp_path):
    path = tmp_path / "garbage.png"
    path.write_bytes(b"not an image")
    assert imread(path) is None


def test_save_snapshot_creates_timestamped_file(tmp_path, frame):
    shots = tmp_path / "shots"
    path = save_snapshot(frame, shots)
    assert path.is_file()
    assert path.parent == shots
    assert path.name.startswith("snap_")
    assert path.suffix == ".png"
    assert np.array_equal(imread(path), frame)
