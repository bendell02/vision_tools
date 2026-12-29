"""示例：枚举可用相机，抓取单帧并保存为截图。

运行: python examples/camera_grab.py
"""

if not getattr(__spec__, "parent", None):  # 无包上下文（脚本直跑）时导入
    import _bootstrap  # noqa: F401  # 免安装直接运行，详见 _bootstrap.py
import vision_tools as vt


def main():
    print("正在探测可用相机...")
    cameras = vt.camera.list_cameras()
    if not cameras:
        print("未探测到可用相机")
        return
    print(f"可用相机: {cameras}")

    with vt.camera.USBCamera(cameras[0], width=1280, height=720) as cam:
        cam.warmup()  # 丢弃开头几帧，等自动曝光/白平衡稳定，避免色彩偏差
        frame = cam.grab()
        print(f"抓取一帧: {frame.shape[1]}x{frame.shape[0]}")
        path = vt.utils.save_snapshot(frame, "snapshots")
        print(f"截图已保存: {path.resolve()}")


if __name__ == "__main__":
    main()
