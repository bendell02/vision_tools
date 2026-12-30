# camera 相机采集模块

USB 相机采集与预览，提供三种使用方式：抓帧、弹窗预览（cv2.imshow）、网页预览（MJPEG 流 + 相机切换 + 截图 + 飞书/企微通知）。网页模板位于 `vision_tools/camera/static/index.html`。

## 快速开始

```python
import vision_tools as vt

# 1) 枚举相机并抓取单帧
cameras = vt.camera.list_cameras()          # 如 [0, 1]
with vt.camera.USBCamera(cameras[0], width=1280, height=720) as cam:
    cam.warmup()                            # 丢弃开头几帧，等自动曝光稳定
    frame = cam.grab()                      # BGR ndarray
    vt.utils.save_snapshot(frame, "snapshots")

# 2) 弹窗预览：q/ESC 退出，s 截图
vt.camera.show_popup(0)

# 3) 网页预览：自动打开浏览器，Ctrl+C 停止
vt.camera.serve_web(index=0)
```

对应示例脚本：`examples/camera_grab.py`、`examples/camera_popup.py`、`examples/camera_web.py`。

## API 参考

### USBCamera — USB 相机

`USBCamera(index=0, width=None, height=None, fps=None, backend=None, fourcc=None)`：构造时即打开相机，支持上下文管理器（退出自动释放）。Windows 下默认使用 `cv2.CAP_DSHOW` 后端（MSMF 打开慢且枚举易出幽灵设备），可用 `backend` 覆盖。像素格式缺省在 Linux 下自动尝试 **MJPG**、其他平台用驱动默认格式（原因见 `fourcc`）。

- `fourcc` — 显式指定像素格式（4 字符串，如 `"MJPG"` / `"YUYV"`，区分大小写），所有平台生效。Linux 自动 MJPG 的原因：不少 UVC 相机的 YUYV 模式固件有缺陷（声称支持但不出流，`read()` 阻塞约 10 秒后失败），MJPG 是 UVC 标配格式且带宽占用更低；MJPG 有损，需要无损画面且设备 YUYV 正常时可传 `fourcc="YUYV"` 退出。非法值（非 4 字符串）在打开相机前抛 `ValueError`
- 格式设置后回读驱动确认实际协商结果（`set()` 返回值跨 OpenCV 版本不完全可靠）：设备不支持时回落驱动默认格式——自动 MJPG 回落打 DEBUG、显式指定未生效打 WARNING。格式先于分辨率/帧率设置（部分驱动后改格式会重置分辨率）
- `grab()` — 抓取一帧，返回 BGR ndarray；相机已释放或读帧失败抛 `CameraError`
- `read()` — `grab()` 的别名，贴合 cv2 习惯
- `warmup(frames=10)` — 丢弃开头若干帧，等待自动曝光/白平衡稳定。USB 相机刚打开时前几帧往往偏暗/偏亮、偏色，**单帧抓取场景建议先 warmup 再 grab**；持续取流场景会自然预热
- `release()` — 释放相机，重复调用安全
- `is_opened` / `width` / `height` / `fps` / `fourcc` — 状态与只读属性（`fourcc` 为驱动回读的实际像素格式，已释放或未上报时为空串）

### list_cameras — 枚举可用相机

`list_cameras(max_index=None, backend=None, verify=True, exclude=(), fourcc=None)`：探测可用相机，返回设备索引列表（升序）。

- `max_index` — 探测的最大索引（不含）。缺省 `None`：Linux 枚举 `/dev/video*` 实际存在的设备节点（不漏高索引相机、不探测不存在的索引），其他平台探测 `0..4`；显式传入时探测 `0..max_index-1`
- `verify=True` — 每个索引试读一帧，剔除「能打开但读不到帧」的设备（含相机附带的 metadata 节点）。探测与 `USBCamera` 用同一格式设置，避免误剔除「YUYV 坏但 MJPG 正常」的相机；仍不出流的坏设备试读一帧要等约 10 秒 V4L2 超时，探测会变慢
- `exclude` — 跳过探测的索引集合。**使用中的相机务必排除**：在不少 Windows 相机驱动上，重复打开被占用的设备会干扰活动采集流（正在推流的读取被挂起，画面卡死）。网页端的刷新列表已自动排除当前相机
- `fourcc` — 探测用像素格式，缺省与 `USBCamera` 一致；用 `USBCamera(fourcc=...)` 显式指定格式时探测也应传同一值，保证「探测能读」与「实际使用」一致

### show_popup — 弹窗预览

`show_popup(camera=0, window="vision_tools camera", snapshot_dir=None, max_fps=30.0)`：阻塞显示直到按键退出（`q` / `ESC` 退出，`s` 保存截图）。

- `camera` — 设备索引，或已打开的 `USBCamera` 实例（传实例时由调用方负责释放）
- `snapshot_dir` — 缺省读配置 `camera.snapshot_dir`，再缺省 `snapshots`

### serve_web / CameraWebServer — 网页预览

- `serve_web(index=0, host=None, port=None, open_browser=True, config_path=None)` — 一行启动网页预览（阻塞）
- `CameraWebServer(...)` — 同参数，供程序化控制：`url` 属性、`shutdown()` 方法、上下文管理器；传 `port=0` 由系统分配端口（实际端口读 `server.port`）
- host / port / 截图目录 / 飞书与企微配置默认读 `vision_tools.yaml`，参数可覆盖

### CameraManager — 线程安全相机管理器

`CameraWebServer` 内部使用（MJPEG 流线程与 API 请求线程共享一把锁）：

- `frame()` — 抓帧（惰性打开）；连续读帧失败达到 `REOPEN_AFTER_ERRORS`（默认 10）次后自动释放相机、下次抓帧时重新打开（驱动挂起、拔插、休眠恢复等设备自愈）
- `switch(index)` — 切换相机（惰性打开，下一帧生效）
- `snapshot()` — 抓一帧保存到截图目录，返回文件 `Path`
- `close()` — 释放相机；之后 `frame()` / `switch()` 直接抛 `CameraError` 而不再惰性重开（残留流线程若重开相机，解释器退出时 cv2 会 abort）；关闭后残留的 `/stream` 线程立即静默退出，不打「读帧失败」WARNING
- `camera_factory` — 构造参数，可注入假相机用于测试

### FeishuNotifier — 飞书通知（位于 `vision_tools.utils`）

`FeishuNotifier(config=None)`：config 为 `vision_tools.yaml` 的 `feishu` 段 dict。内部直接调用 pten 的 `send_text` / `send_image` 接口，不自行管理飞书 API：

- `send_text(text)` — 发送文本消息
- `send_snapshot(image_path, caption=None)` — 发送截图图片消息（传本地文件路径，JPEG/PNG/BMP/WEBP 等，≤10MB）；caption 非空时先发一条文本
- 失败抛 `FeishuError`（pten 未安装、配置不合法，以及包装后的 pten `ApiException`）

### WecomNotifier — 企业微信通知（位于 `vision_tools.utils`）

`WecomNotifier(config=None)`：config 为 `vision_tools.yaml` 的 `wecom` 段 dict。内部直接调用 pten 的 `send_text` / `send_image` 接口，不自行管理企业微信 API：

- `send_text(text)` — 发送文本消息
- `send_snapshot(image_path, caption=None)` — 发送截图图片消息（企微图片限 **JPG/PNG 且 ≤2MB**，截图 PNG 一般满足）；caption 非空时先发一条文本
- 失败抛 `WecomError`（pten 未安装、配置不合法，以及包装后的 pten `ApiException`/`ValidationError`）

## 网页接口

- `GET /` — 预览页面（视频、相机下拉框、截图/飞书/企微按钮）
- `GET /stream` — MJPEG 流（`multipart/x-mixed-replace`，约 25fps）
- `GET /api/cameras` — 返回 `{"cameras": [0, 1], "current": 0}`；当前使用中的相机始终包含在列表里，且不会被重复探测（避免干扰活动视频流）
- `POST /api/select` — 请求体 `{"index": 1}`，切换相机（惰性打开，下一帧生效）
- `POST /api/snapshot` — 保存截图，返回 `{"path": "..."}`
- `POST /api/feishu` — 保存截图并发送飞书，返回 `{"path": "..."}`；飞书失败返回 502 + `error`
- `POST /api/wecom` — 保存截图并发送企微，返回 `{"path": "..."}`；企微失败返回 502 + `error`

## 配置文件

配置写在 `vision_tools.yaml`（查找顺序：显式路径 → CWD → 仓库根目录；缺失时全部用内置默认值）：

```yaml
camera:
  web:
    host: 127.0.0.1     # 网页服务监听地址
    port: 8000          # 网页服务端口
  snapshot_dir: snapshots  # 截图保存目录

feishu:
  sender: app           # bot（webhook 发群聊）/ app（自建应用发给指定接收者）
  keys_filepath: D:/path/to/pten_keys.ini  # pten keys 文件；缺省按 pten 规则解析
  # receive_id: ou_xxx          # app 模式接收者，缺省读 pten [fs] 段
  # receive_id_type: open_id

wecom:
  sender: bot           # bot（webhook 发群聊）/ app（自建应用发给指定接收者）
  # webhook_key: xxxxxxxx-xxxx  # bot 模式，缺省读 pten [ww] 段
  # touser: ZhangSan            # app 模式接收者（字符串或列表），toparty/totag 同理
  # chatid: wrxxxx              # app 模式群聊 ID，优先于 touser/toparty/totag
```

## 飞书 / 企业微信通知配置

发送能力由 [pten](https://gitee.com/bendell02/pten) 库提供（**可选依赖**，本机源码安装：`pip install -e <pten目录>`）。

### 飞书（`feishu` 段）

两种模式**均支持发送截图图片**——图片上传由 pten 以应用身份完成，因此都需要 pten keys 文件 `[fs]` 段配置 `app_id` / `app_secret`：

- `bot` — 群自定义机器人 webhook，发送到群聊（凭证：`[fs] webhook_key`）
- `app` — 自建应用发送给指定接收者；接收者取 `feishu.receive_id` 配置，缺省回退 pten `[fs]` 段的 `receive_id`

app 模式要求飞书自建应用开通权限：发送消息（`im:message`）与上传图片素材（`im:resource`）。

### 企业微信（`wecom` 段）

图片消息限 **JPG/PNG 且 ≤2MB**（快照保存的 PNG 一般满足；超限或格式不符时 pten 校验失败，错误会显示在页面状态栏）：

- `bot` — 群机器人 webhook，发送到群聊（凭证：pten keys `[ww]` 段 `webhook_key`；直接配置 `wecom.webhook_key` 则**无需 keys 文件**）
- `app` — 自建应用发送给指定接收者：`wecom.touser` / `toparty` / `totag`（字符串或列表），或 `chatid`（群聊，优先于前三者）；全部缺省时默认发全体成员（`@all`）。凭证：pten keys `[ww]` 段 `corpid` / `app_secret` / `app_agentid`

## 单元测试

测试不依赖真实相机与网络：

- `CameraManager(camera_factory=...)` 注入假相机
- `CameraWebServer(port=0, open_browser=False, manager=...)` 起临时服务，用 `urllib` 访问各接口
- `FeishuNotifier` / `WecomNotifier` 通过替换 `sys.modules` 中的 pten 模块打桩

运行：`pytest tests/ -v`（安装 `pip install -e ".[dev]"` 后）。

## 常见问题

- **相机打不开**：确认索引正确（`list_cameras()`）；被其他程序（如相机应用）占用时先关闭；Windows 隐私设置需允许桌面应用访问相机
- **网页能打开但没有画面**：查看终端与 `vision_tools.log` 中的 `视频流读帧失败` WARNING。常见原因：相机在当前像素格式下不出流（实际格式用 `cam.fourcc` 查看，可 `USBCamera(fourcc=...)` 显式指定）、被其他程序占用、索引不对（Linux 下多相机时 index 可能大于 4，如 `/dev/video8` 对应 index 8）
- **抓拍的图偏暗/偏色**：相机刚打开时自动曝光未收敛，先 `cam.warmup()` 再 `grab()`
- **端口被占用**：改 `vision_tools.yaml` 的 `camera.web.port`，或 `serve_web(port=0)` 自动分配
- **网页有画面但按钮无响应**：查看浏览器控制台与终端报错；`/api/feishu`、`/api/wecom` 返回 502 时错误信息会显示在页面状态栏
- **状态栏显示 "Failed to fetch"**：请求未得到任何响应，通常是预览服务已退出或崩溃；查看运行服务的终端与 `vision_tools.log`、`pten.log`
- **飞书发送失败**：未安装 pten、keys 文件路径不对、bot 模式缺 app_id/app_secret（图片上传需要）、app 权限不足、receive_id 未配置等，状态栏会展示具体错误
- **企微发送失败**：未安装 pten、keys 文件缺 `[ww]` 段凭证（bot：`webhook_key`；app：`corpid`/`app_secret`/`app_agentid`）、图片不是 JPG/PNG 或超过 2MB、webhook key 失效等，状态栏会展示具体错误
