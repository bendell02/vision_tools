"""示例：包级日志——import 即生效，默认行为与 yaml 配置详见 docs/logging.md。

运行: python examples/logging_basic.py
"""

if not getattr(__spec__, "parent", None):  # 无包上下文（脚本直跑）时导入
    import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py
import vision_tools as vt


def main():
    # import vision_tools 时日志已配置好，直接用包级 logger
    vt.logger.debug("DEBUG 消息（默认 INFO 级别下不可见）")
    vt.logger.info("INFO 消息：控制台绿色显示，同时写入 vision_tools.log")
    vt.logger.warning("WARNING 消息：控制台黄色显示")

    # 运行时切换日志文件路径并放开 DEBUG（幂等：同一路径重复调用无副作用）
    vt.setup_logging("logs/example.log", debug=True)
    vt.logger.debug("DEBUG 已放开，这条写入 logs/example.log")

    # 各模块的关键动作会自动记日志（如 list_cameras 的探测结果、相机打开/释放）
    cameras = vt.camera.list_cameras()
    vt.logger.info(f"可用相机: {cameras}")


if __name__ == "__main__":
    main()
