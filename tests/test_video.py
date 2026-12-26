"""utils.video 单元测试：假 ffmpeg（拦截 subprocess.run）、假 VideoCapture、假 faster-whisper，
不依赖真实 ffmpeg 命令、视频文件与 whisper 模型。"""

import shutil
import subprocess
import sys
from types import SimpleNamespace

import cv2
import pytest
from conftest import make_frame

from vision_tools.utils import (
    VideoError,
    burn_subtitle,
    convert_to_mp4,
    trim_start,
    video_to_frames,
    video_to_srt,
)
from vision_tools.utils.video import _format_srt_time


@pytest.fixture
def src_video(tmp_path):
    """假的输入视频文件（内容无关紧要，ffmpeg/whisper 均被 mock）。"""
    path = tmp_path / "输入视频.webm"
    path.write_bytes(b"fake video")
    return path


@pytest.fixture
def fake_ffmpeg(monkeypatch):
    """假装系统装有 ffmpeg 并拦截 subprocess.run，返回记录到的命令列表。"""
    monkeypatch.setattr(
        shutil,
        "which",
        lambda name: "C:/ffmpeg/bin/ffmpeg.exe" if name == "ffmpeg" else None,
    )
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append([str(c) for c in cmd])
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


# ---------- convert_to_mp4 ----------


def test_convert_to_mp4_cmd(fake_ffmpeg, src_video, tmp_path):
    out = tmp_path / "out.mp4"
    result = convert_to_mp4(src_video, out)
    assert result == out

    cmd = fake_ffmpeg[0]
    assert cmd[0] == "ffmpeg"
    assert "-hide_banner" in cmd and "-nostats" in cmd  # 进度统计不进 stderr
    assert "-y" in cmd
    assert cmd[cmd.index("-i") + 1] == str(src_video)
    assert cmd[-1] == str(out)
    assert "libx264" in cmd and "yuv420p" in cmd and "aac" in cmd
    assert "-t" not in cmd  # 未指定 duration 时不截断


def test_convert_to_mp4_with_duration(fake_ffmpeg, src_video, tmp_path):
    convert_to_mp4(src_video, tmp_path / "out.mp4", duration=30)
    cmd = fake_ffmpeg[0]
    assert cmd[cmd.index("-t") + 1] == "30"


def test_convert_to_mp4_creates_output_parent(fake_ffmpeg, src_video, tmp_path):
    out = tmp_path / "尚不存在" / "out.mp4"
    convert_to_mp4(src_video, out)
    assert out.parent.is_dir()  # 输出父目录应自动创建


def test_convert_to_mp4_missing_input(fake_ffmpeg, tmp_path):
    with pytest.raises(FileNotFoundError):
        convert_to_mp4(tmp_path / "不存在.mp4", tmp_path / "out.mp4")


def test_ffmpeg_absent_raises(monkeypatch, src_video, tmp_path):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(VideoError, match="ffmpeg"):
        convert_to_mp4(src_video, tmp_path / "out.mp4")


def test_ffmpeg_failure_wraps_stderr(monkeypatch, src_video, tmp_path):
    monkeypatch.setattr(shutil, "which", lambda name: "ffmpeg")
    stderr = "噪声行\n" * 10 + "Invalid data found when processing input"

    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, output="", stderr=stderr)

    monkeypatch.setattr(subprocess, "run", fake_run)
    # 报错应包含 stderr 末尾摘要，而不是整段输出
    with pytest.raises(VideoError, match="Invalid data"):
        convert_to_mp4(src_video, tmp_path / "out.mp4")


# ---------- trim_start ----------


def test_trim_start_default_dst_and_reencode(fake_ffmpeg, src_video):
    out = trim_start(src_video, 13)
    assert out == src_video.with_name("输入视频_trimmed.mp4")

    cmd = fake_ffmpeg[0]
    assert cmd[cmd.index("-ss") + 1] == "13"
    assert cmd.index("-ss") < cmd.index("-i")  # 快速定位：-ss 在 -i 之前
    assert "libx264" in cmd and "aac" in cmd


def test_trim_start_stream_copy(fake_ffmpeg, src_video, tmp_path):
    dst = tmp_path / "d.mp4"
    trim_start(src_video, 2.5, dst=dst, reencode=False)
    cmd = fake_ffmpeg[0]
    assert cmd[cmd.index("-ss") + 1] == "2.5"
    assert cmd[cmd.index("-c") + 1] == "copy"
    assert cmd[cmd.index("-avoid_negative_ts") + 1] == "make_zero"
    assert cmd[-1] == str(dst)


# ---------- burn_subtitle ----------


def test_burn_subtitle_default_output_and_style(fake_ffmpeg, src_video, tmp_path):
    srt = tmp_path / "subs.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n你好\n", encoding="utf-8")

    out = burn_subtitle(src_video, srt)
    assert out == src_video.with_name("输入视频_sub.mp4")

    cmd = fake_ffmpeg[0]
    vf = cmd[cmd.index("-vf") + 1]
    assert vf.startswith("subtitles=")
    assert "FontName=Arial" in vf and "FontSize=24" in vf
    assert cmd[cmd.index("-c:a") + 1] == "copy"  # 音频直接复制


def test_burn_subtitle_escapes_path_colons(fake_ffmpeg, src_video, tmp_path):
    srt = tmp_path / "subs.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n", encoding="utf-8")

    burn_subtitle(
        src_video, srt, output=tmp_path / "o.mp4", font="SimHei", font_size=32
    )
    cmd = fake_ffmpeg[0]
    vf = cmd[cmd.index("-vf") + 1]
    # 滤镜里的字幕路径应完成冒号转义（Windows 盘符 D: -> D\:）
    assert srt.as_posix().replace(":", r"\:") in vf
    assert "FontName=SimHei" in vf and "FontSize=32" in vf


# ---------- video_to_frames ----------


class FakeVideoCapture:
    """按序回放固定帧数的假 VideoCapture。"""

    def __init__(self, path, n_frames=10, opened=True, fps=30.0):
        self.path = path
        self.n_frames = n_frames
        self.opened = opened
        self.fps = fps
        self.released = False
        self._idx = 0

    def isOpened(self):
        return self.opened

    def get(self, prop):
        if prop == cv2.CAP_PROP_FPS:
            return self.fps
        if prop == cv2.CAP_PROP_FRAME_COUNT:
            return self.n_frames
        return 0

    def read(self):
        if not self.opened or self._idx >= self.n_frames:
            return False, None
        self._idx += 1
        return True, make_frame(value=self._idx)

    def release(self):
        self.released = True


def patch_capture(monkeypatch, **kwargs):
    """替换 cv2.VideoCapture，返回创建过的假实例列表。"""
    created = []

    def fake(path):
        cap = FakeVideoCapture(path, **kwargs)
        created.append(cap)
        return cap

    monkeypatch.setattr(cv2, "VideoCapture", fake)
    return created


def test_video_to_frames_step_keeps_original_index(monkeypatch, src_video, tmp_path):
    patch_capture(monkeypatch, n_frames=10)
    out_dir = tmp_path / "帧目录"  # 中文输出目录
    saved = video_to_frames(src_video, out_dir, step=3)
    assert [p.name for p in saved] == [
        "000000.jpg",
        "000003.jpg",
        "000006.jpg",
        "000009.jpg",
    ]
    assert all(p.is_file() for p in saved)  # 真实编码写盘（imwrite 支持中文路径）


def test_video_to_frames_max_frames_and_png(monkeypatch, src_video, tmp_path):
    created = patch_capture(monkeypatch, n_frames=10)
    saved = video_to_frames(
        src_video, tmp_path / "f", max_frames=2, image_format=".png"
    )
    assert [p.name for p in saved] == ["000000.png", "000001.png"]
    assert created[0].released  # 提前退出也要释放


def test_video_to_frames_invalid_args(src_video, tmp_path):
    with pytest.raises(ValueError):
        video_to_frames(src_video, tmp_path / "f", step=0)
    with pytest.raises(ValueError):
        video_to_frames(src_video, tmp_path / "f", image_format="bmp")
    with pytest.raises(ValueError):
        video_to_frames(src_video, tmp_path / "f", max_frames=0)


def test_video_to_frames_unopenable(monkeypatch, src_video, tmp_path):
    created = patch_capture(monkeypatch, opened=False)
    with pytest.raises(VideoError, match="无法打开"):
        video_to_frames(src_video, tmp_path / "f")
    assert created[0].released


# ---------- video_to_srt ----------


def test_format_srt_time():
    assert _format_srt_time(0) == "00:00:00,000"
    assert _format_srt_time(3661.5) == "01:01:01,500"
    assert _format_srt_time(59.999) == "00:00:59,999"  # 毫秒应四舍五入而非截断
    assert _format_srt_time(359999) == "99:59:59,000"


class FakeWhisper:
    """假 faster_whisper 模块：记录构造与转写参数，回放固定 segments。"""

    def __init__(self, segments, language="zh"):
        self.segments = segments
        self.language = language
        self.init_kwargs = None
        self.transcribe_kwargs = None
        outer = self

        class WhisperModel:
            def __init__(self, model_size_or_path, device=None, compute_type=None):
                outer.init_kwargs = {
                    "model": model_size_or_path,
                    "device": device,
                    "compute_type": compute_type,
                }

            def transcribe(self, path, language=None):
                outer.transcribe_kwargs = {"path": path, "language": language}
                info = SimpleNamespace(language=outer.language)
                return iter(outer.segments), info

        self.WhisperModel = WhisperModel


def test_video_to_srt_writes_srt(monkeypatch, src_video, tmp_path):
    segments = [
        SimpleNamespace(start=0.0, end=1.5, text=" 你好 "),
        SimpleNamespace(start=1.5, end=3.0, text="世界"),
    ]
    fake = FakeWhisper(segments)
    monkeypatch.setitem(sys.modules, "faster_whisper", fake)

    out = tmp_path / "字幕" / "subs.srt"  # 父目录不存在应自动创建
    result = video_to_srt(src_video, srt=out, model_size_or_path="tiny", language="zh")
    assert result == out
    assert fake.init_kwargs == {
        "model": "tiny",
        "device": "cpu",
        "compute_type": "int8",
    }
    assert fake.transcribe_kwargs == {"path": str(src_video), "language": "zh"}

    content = out.read_text(encoding="utf-8")
    assert "1\n00:00:00,000 --> 00:00:01,500\n你好" in content  # 文本去首尾空白
    assert "2\n00:00:01,500 --> 00:00:03,000\n世界" in content


def test_video_to_srt_requires_faster_whisper(monkeypatch, src_video, tmp_path):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)  # 模拟未安装
    with pytest.raises(VideoError, match="faster-whisper"):
        video_to_srt(src_video, srt=tmp_path / "s.srt")
