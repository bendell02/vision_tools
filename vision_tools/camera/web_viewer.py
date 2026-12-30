"""网页预览：标准库 HTTP 服务 + MJPEG 视频流，不引入额外 Web 框架。

页面模板在 ``vision_tools/camera/static/index.html``，功能：视频显示、
可用相机下拉框、截图按钮、发送到飞书/企微按钮。

HTTP 接口：

===============  ======  =========================================
路径             方法    说明
===============  ======  =========================================
``/``            GET     预览页面
``/stream``      GET     MJPEG 视频流（multipart/x-mixed-replace）
``/api/cameras`` GET     探测可用相机 ``{"cameras": [0], "current": 0}``
``/api/select``  POST    切换相机 ``{"index": 0}``
``/api/snapshot`` POST   保存截图 ``{"path": "snapshots/....png"}``
``/api/feishu``  POST    截图并发送到飞书（依赖可选库 pten）
``/api/wecom``   POST    截图并发送到企业微信（依赖可选库 pten）
===============  ======  =========================================
"""

import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import urlparse

import cv2

from ..config import get_section, load_config
from ..logging_setup import logger
from ..utils.feishu import FeishuError, FeishuNotifier
from ..utils.image_io import DEFAULT_SNAPSHOT_DIR, save_snapshot
from ..utils.wecom import WecomError, WecomNotifier
from .usb_camera import CameraError, USBCamera, list_cameras

# MJPEG 流帧率上限与 JPEG 质量
_STREAM_FPS = 25
_JPEG_QUALITY = 80
# 流读取连续失败多少次后放弃（相机被拔出等）
_STREAM_MAX_ERRORS = 50


def _load_page_html():
    """从包资源加载预览页面模板 static/index.html。"""
    page = resources.files("vision_tools.camera") / "static" / "index.html"
    return page.read_text(encoding="utf-8")


class CameraManager:
    """持有当前相机并保证线程安全：MJPEG 流线程与 API 请求线程共享。

    :param index: 初始相机索引
    :param snapshot_dir: 截图保存目录
    :param camera_factory: 相机构造函数（默认 USBCamera，测试可注入假相机）
    """

    # 连续读帧失败达到该次数后释放相机，下次抓帧时重新打开，
    # 给设备自愈机会（驱动挂起、拔插、系统休眠恢复等）
    REOPEN_AFTER_ERRORS = 10

    def __init__(
        self, index=0, snapshot_dir=DEFAULT_SNAPSHOT_DIR, camera_factory=USBCamera
    ):
        self._lock = threading.Lock()
        self._camera_factory = camera_factory
        self._snapshot_dir = snapshot_dir
        self._index = index
        self._camera = None
        self._consecutive_errors = 0
        # close() 置位：之后 frame() 直接抛错，不再惰性重开（服务停止后
        # 残留流线程若重开相机，解释器退出时 cv2 会 abort）
        self._closed = False

    @property
    def index(self):
        with self._lock:
            return self._index

    @property
    def closed(self):
        """是否已 close()（关闭后 frame()/switch() 均抛 CameraError）。"""
        with self._lock:
            return self._closed

    def frame(self):
        """抓取当前相机的一帧；相机未打开时自动打开（close() 后不再重开）。

        连续 REOPEN_AFTER_ERRORS 次读帧失败后释放相机，下次调用重新打开。

        :raises CameraError: 管理器已关闭，或相机打开/读帧失败
        """
        with self._lock:
            if self._closed:
                raise CameraError("相机管理器已关闭")
            if self._camera is None:
                self._camera = self._camera_factory(self._index)
            try:
                frame = self._camera.grab()
            except CameraError:
                self._consecutive_errors += 1
                if self._consecutive_errors >= self.REOPEN_AFTER_ERRORS:
                    self._close_locked()
                raise
            self._consecutive_errors = 0
            return frame

    def switch(self, index):
        """切换到指定索引的相机；下一帧抓取时才真正打开（惰性）。

        :raises CameraError: 管理器已关闭
        """
        with self._lock:
            if self._closed:
                raise CameraError("相机管理器已关闭")
            self._close_locked()
            self._index = int(index)

    def snapshot(self):
        """抓取一帧并保存到截图目录，返回文件 Path。"""
        frame = self.frame()
        return save_snapshot(frame, self._snapshot_dir)

    def close(self):
        """释放相机并禁止后续惰性重开；重复调用安全。"""
        with self._lock:
            self._closed = True
            self._close_locked()

    def _close_locked(self):
        if self._camera is not None:
            self._camera.release()
            self._camera = None
        self._consecutive_errors = 0


def _make_handler(manager, feishu_cfg, wecom_cfg):
    """构造绑定 CameraManager 与飞书/企微配置的请求 Handler 类。"""
    # 构造服务时读取并编码模板：文件缺失属于打包错误，尽早暴露；
    # 放在这里而非模块顶层，避免网页资源缺失连累整个包 import
    page_html = _load_page_html().encode("utf-8")

    class _Handler(BaseHTTPRequestHandler):
        server_version = "vision_tools"

        # 预览服务不需要访问日志刷屏
        def log_message(self, fmt, *args):
            pass

        # -- GET --

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                self._send_bytes(page_html, "text/html; charset=utf-8")
            elif path == "/api/cameras":
                self._send_json(self._cameras_payload())
            elif path == "/stream":
                self._stream()
            else:
                self._send_json({"error": f"未知路径: {path}"}, status=404)

        def _cameras_payload(self):
            current = manager.index
            # 不探测正在使用的相机：重复打开被占用的设备会在驱动层干扰
            # 活动视频流（画面卡死）；它在结果里无条件保留
            found = list_cameras(exclude={current})
            cameras = sorted(set(found) | {current})
            return {"cameras": cameras, "current": current}

        def _stream(self):
            self.send_response(200)
            self.send_header(
                "Content-Type", "multipart/x-mixed-replace; boundary=frame"
            )
            self.send_header("Cache-Control", "no-cache, private")
            self.send_header("Pragma", "no-cache")
            self.end_headers()

            errors = 0
            interval = 1.0 / _STREAM_FPS
            while True:
                started = time.perf_counter()
                try:
                    frame = manager.frame()
                    errors = 0
                except CameraError as e:
                    if manager.closed:
                        return  # 服务正常关停，立即静默退出，不误报读帧失败
                    errors += 1
                    # 首次与之后每 10 次失败告警一次：全程静默会让「网页
                    # 无画面」无从排查，逐次全打又会刷屏
                    if errors == 1 or errors % 10 == 0:
                        logger.warning(f"视频流读帧失败（连续 {errors} 次）: {e}")
                    if errors >= _STREAM_MAX_ERRORS:
                        return
                    time.sleep(0.2)
                    continue
                ok, buf = cv2.imencode(
                    ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, _JPEG_QUALITY]
                )
                if not ok:
                    continue
                header = (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: " + str(len(buf)).encode() + b"\r\n\r\n"
                )
                try:
                    self.wfile.write(b"".join((header, memoryview(buf), b"\r\n")))
                    self.wfile.flush()
                except OSError:
                    return  # 浏览器关闭页面/断开连接
                # 按已耗时补足帧间隔（与 show_popup 同一节奏策略）
                rest = interval - (time.perf_counter() - started)
                if rest > 0:
                    time.sleep(rest)

        # -- POST --

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._read_json_body()
            except ValueError as e:
                self._send_json({"error": f"请求体不是合法 JSON: {e}"}, status=400)
                return

            try:
                if path == "/api/select":
                    self._handle_select(body)
                elif path == "/api/snapshot":
                    self._handle_snapshot()
                elif path == "/api/feishu":
                    self._handle_send(FeishuNotifier, feishu_cfg)
                elif path == "/api/wecom":
                    self._handle_send(WecomNotifier, wecom_cfg)
                else:
                    self._send_json({"error": f"未知路径: {path}"}, status=404)
            except CameraError as e:
                self._send_json({"error": str(e)}, status=503)
            except (FeishuError, WecomError) as e:
                self._send_json({"error": str(e)}, status=502)
            except Exception as e:  # noqa: BLE001
                # 兜底：未预期异常也必须返回响应，否则连接被直接断开，
                # 前端 fetch 只能看到 "Failed to fetch"，无从排查
                logger.exception(f"处理 POST {path} 时发生未预期异常")
                self._send_json({"error": f"服务器内部错误: {e}"}, status=500)

        def _handle_select(self, body):
            try:
                index = int(body.get("index"))
            except (TypeError, ValueError):
                self._send_json({"error": "缺少合法的 index 参数"}, status=400)
                return
            manager.switch(index)
            self._send_json({"ok": True, "index": index})

        def _handle_snapshot(self):
            snapshot_path = manager.snapshot()
            self._send_json({"ok": True, "path": str(snapshot_path)})

        def _handle_send(self, notifier_cls, cfg):
            # 飞书/企微共用：先本地保存一份，再发送；失败时截图仍在，响应里带上路径
            snapshot_path = manager.snapshot()
            notifier = notifier_cls(cfg)
            caption = f"相机 index={manager.index} 截图，已存 {snapshot_path}"
            notifier.send_snapshot(snapshot_path, caption=caption)
            self._send_json({"ok": True, "path": str(snapshot_path)})

        # -- 基础响应工具 --

        def _read_json_body(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0:
                return {}
            if length > 64 * 1024:
                raise ValueError("请求体过大")
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8")) if raw else {}
            return data if isinstance(data, dict) else {}

        def _send_json(self, payload, status=200):
            self._send_bytes(
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
                status,
            )

        def _send_bytes(self, data, content_type, status=200):
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass

    return _Handler


class CameraWebServer:
    """相机网页预览服务。

    host/port/截图目录/飞书与企微配置默认读 ``vision_tools.yaml``，参数可覆盖。

    :param index: 初始相机索引
    :param host: 监听地址，默认配置或 127.0.0.1
    :param port: 监听端口，默认配置或 8000；传 0 由系统分配（self.port 为实际端口）
    :param open_browser: serve_forever 时自动打开浏览器
    :param config_path: 显式配置文件路径
    :param manager: 注入的 CameraManager（测试用）
    """

    def __init__(
        self,
        index=0,
        host=None,
        port=None,
        open_browser=True,
        config_path=None,
        manager=None,
    ):
        cfg = load_config(config_path)
        camera_cfg = get_section(cfg, "camera")
        web_cfg = get_section(camera_cfg, "web")

        host = host or web_cfg.get("host") or "127.0.0.1"
        if port is None:
            port = web_cfg.get("port") or 8000
        port = int(port)
        snapshot_dir = camera_cfg.get("snapshot_dir") or DEFAULT_SNAPSHOT_DIR
        self.open_browser = open_browser
        # serve_forever 循环是否已启动：未启动时 shutdown() 不能调用
        self._serving = False

        self.manager = manager or CameraManager(index=index, snapshot_dir=snapshot_dir)
        handler = _make_handler(
            self.manager, get_section(cfg, "feishu"), get_section(cfg, "wecom")
        )
        try:
            self._httpd = ThreadingHTTPServer((host, port), handler)
        except OSError as e:
            raise OSError(f"无法监听 {host}:{port}（端口可能被占用）: {e}") from e
        self._httpd.daemon_threads = True

    @property
    def host(self):
        return self._httpd.server_address[0]

    @property
    def port(self):
        """实际监听端口（构造时传 0 可查系统分配结果）。"""
        return self._httpd.server_address[1]

    @property
    def url(self):
        return f"http://{self.host}:{self.port}/"

    def serve_forever(self, poll_interval=0.5):
        """阻塞运行服务；Ctrl+C 停止并释放相机。

        :param poll_interval: 服务循环轮询间隔（秒），调小可加快 shutdown 响应
        """
        print(f"vision_tools 网页预览: {self.url} （Ctrl+C 停止）")
        if self.open_browser:
            webbrowser.open(self.url)
        self._serving = True
        try:
            self._httpd.serve_forever(poll_interval=poll_interval)
        except KeyboardInterrupt:
            print("\n正在停止...")
        finally:
            self.shutdown()

    def shutdown(self):
        """停止服务并释放相机；重复调用安全，未启动服务循环时也不会阻塞。"""
        if self._serving:
            self._serving = False
            self._httpd.shutdown()
        self._httpd.server_close()
        self.manager.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.shutdown()


def serve_web(index=0, host=None, port=None, open_browser=True, config_path=None):
    """一行启动网页预览（阻塞）。参数含义同 :class:`CameraWebServer`。"""
    CameraWebServer(
        index=index,
        host=host,
        port=port,
        open_browser=open_browser,
        config_path=config_path,
    ).serve_forever()
