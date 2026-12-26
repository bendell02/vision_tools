# 日志系统

包级日志（`vision_tools/logging_setup.py`）：**import 即生效**，一个彩色控制台 handler + 一个轮转文件 handler，业务代码只管 `logger.info(...)`，不用关心落盘与格式。

## 快速开始

```python
import vision_tools as vt

# import vision_tools 的瞬间日志已配置好，直接用包级 logger
vt.logger.info("相机初始化完成")
vt.logger.warning("读帧超时")

# 运行时自定义：切换日志文件路径 / 放开 DEBUG 级别
vt.setup_logging("logs/app.log", debug=True)
vt.logger.debug("这条 DEBUG 现在可见了")
```

对应示例脚本：`examples/logging_basic.py`。

包内 `usb_camera`（打开/释放/枚举）与 `popup_viewer`（截图保存、读帧失败）的关键动作已接入同一 logger。

## 默认行为

| 项 | 默认值 |
| --- | --- |
| 级别 | INFO |
| 控制台 | 彩色输出（按级别着色；重定向/管道等非 tty 场景自动退化为纯文本），始终附加，不受路径切换影响 |
| 文件 | `vision_tools.log`（跟随包名，相对 **import 时的工作目录**解析） |
| 轮转 | 单文件 30MB，保留 3 个备份（`RotatingFileHandler`，`vision_tools.log.1` …） |
| 落盘时机 | `delay=True`：首次写入才创建文件，不产生空日志 |
| 编码 | 显式 UTF-8（避免中文 Windows 回退 GBK 导致日志乱码） |
| 格式 | `时间 \| 级别 \| 文件名:行号:函数名 \| 消息` |

## 配置文件

`vision_tools.yaml` 的 `log` 段（查找顺序与其他配置一致：显式路径 → CWD → 仓库根目录），`import vision_tools` 时读取并应用：

```yaml
log:
  # 日志文件路径，相对路径按 import 时工作目录解析；缺省 vision_tools.log
  # 目录不存在自动创建；路径不可用（无权限等）回退默认值
  path: logs/vision_tools.log
  # true 放开 DEBUG 级别；缺省 false（INFO）
  debug: false
```

## API 参考

### logger

全包共用的标准 `logging.Logger`，名字即包名 `vision_tools`。就是标准 logging，使用方可以完全接管：追加自己的 handler、`logging.getLogger("vision_tools").setLevel(...)`、或用 `logging.getLogger("vision_tools.camera_xxx")` 建子 logger（自动汇入）。

### setup_logging(log_path=None, debug=None)

配置日志文件 handler 与级别，可在运行时反复调用：

- `log_path` — 日志文件路径；`None` 用默认值 `vision_tools.log`（相对 CWD）
- `debug` — `True` 放开 DEBUG，`False` 恢复 INFO，`None`（缺省）不调整级别
- **幂等**：与当前文件 handler 实际写入的绝对路径比对，同一路径重复调用直接返回，不会反复增删 handler
- **容错回退**：路径不可用（目录建不了、无权限等）时静默回退默认 `vision_tools.log`，保证日志不丢
- 切换只动文件 handler，彩色控制台输出始终保留

### DEFAULT_LOG_PATH

默认日志文件名 `vision_tools.log`（相对 CWD 解析）。

## 包内模块的日志点

| 模块 | 记录内容 |
| --- | --- |
| `usb_camera` | 打开相机（INFO，含分辨率/帧率）、释放（DEBUG）、枚举结果（DEBUG） |
| `popup_viewer` | 截图保存（INFO）、读帧失败退出（ERROR） |

内部模块统一**直连定义文件**导入：`from ..logging_setup import logger`（仓库约定，不走包级门面）。

## 设计原则

- **日志初始化绝不能阻断 `import vision_tools`**：配置文件缺失、YAML 非法、路径无权限……任何异常都只告警并回退默认值，不向外抛
- 本模块创建的文件 handler 全局只有一个，多次 `setup_logging` 是「切换」不是「叠加」；使用方自行追加的 handler 不受影响
- 级别与格式暂不开放配置（INFO + 统一格式）；有特殊需求直接操作 `vt.logger` 追加 handler

## 常见问题

- **不想要文件日志 / 想接入自己的 logging 体系**：`vt.logger` 是标准 logger，移除文件 handler 即可（遍历 `vt.logger.handlers` 找 `RotatingFileHandler` 后 `removeHandler`）；包 logger 默认向 root 传播，应用侧 `logging.basicConfig()` 也能收到所有日志——此时自带控制台 handler 与 root handler 会各输出一次，嫌重复可移除控制台的 `StreamHandler` 或设 `vt.logger.propagate = False` 二选一
- **设置了 `log.path`，CWD 下为什么没有空的 `vision_tools.log`？** `delay=True` 延迟到首次写入才建文件，import 阶段不落空文件
- **多进程写同一个日志文件**：`RotatingFileHandler` 多进程同时轮转可能冲突（Python logging 已知限制），多进程部署建议每进程一个日志路径
- **控制台颜色乱码**：彩色输出用 ANSI 转义码，需要终端支持（Windows Terminal / PowerShell 7+ 正常；老 cmd 可能显示转义字符）；输出重定向到文件/管道（非 tty）时自动退化为纯文本，不会混入转义码
- **相对路径按哪个目录解析？** import 时的工作目录；长跑进程运行中换目录后想切日志，显式调 `vt.setup_logging(新路径)`
