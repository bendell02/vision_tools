# vision_tools

English | [简体中文](README.md)

A machine vision toolbox built on **Python + OpenCV**, focused on **general image processing** and **camera acquisition**, providing ready-to-use utilities for computer vision projects.

> ⚠️ This project is in early development. The directory structure and APIs may change. Contributions are welcome.


## 📁 Directory Structure

```
vision_tools/
├── vision_tools/            # Source package
│   ├── __init__.py
│   ├── config.py            # Config loading (vision_tools.yaml)
│   ├── logging_setup.py     # Package logging (colored console + rotating file)
│   ├── processing/          # Image processing module (in development)
│   ├── camera/              # Camera acquisition (grabbing/popup/web preview)
│   └── utils/               # Common utilities (Unicode-path image I/O, snapshots, Feishu)
├── examples/                # Usage examples
├── tests/                   # Unit tests (no real camera or network needed)
├── docs/                    # Documentation
├── requirements.txt         # Runtime dependencies
├── pyproject.toml           # Packaging config
├── vision_tools.yaml        # Runtime config (web server/snapshot dir/Feishu/logging)
└── README.md
```

## 🔧 Requirements

- Python >= 3.9
- OpenCV >= 4.5 (`opencv-python`)
- NumPy, PyYAML
- Optional: [pten](https://gitee.com/bendell02/pten) (for the "Send to Feishu" button in web preview; installed from local source)

## 🚀 Installation

```bash
# Clone the repository
git clone https://gitee.com/bendell02/vision_tools.git
cd vision_tools

# Install runtime dependencies
pip install -r requirements.txt

# Install in editable mode (for development)
pip install -e .

# For running tests, install dev dependencies (includes pytest)
pip install -e ".[dev]"
```

## 📖 Quick Start

The camera module:

```python
import vision_tools as vt

# List available cameras
print(vt.camera.list_cameras())        # e.g. [0]

# Open a USB camera, grab one frame, save a snapshot (Unicode paths supported)
with vt.camera.USBCamera(index=0, width=1280, height=720) as cam:
    cam.warmup()                           # Discard first frames while auto-exposure settles
    frame = cam.grab()
    vt.utils.save_snapshot(frame, "snapshots")

# Popup preview: q/ESC to quit, s to take a snapshot
vt.camera.show_popup(0)

# Web preview: video stream + camera dropdown + snapshot button + send-to-Feishu button
vt.camera.serve_web(index=0)
```

Logging (active on import: colored console + rotating file `vision_tools.log`):

```python
import vision_tools as vt

vt.logger.info("hello vision_tools")         # Use the package logger directly
vt.setup_logging("logs/app.log", debug=True) # Custom path / enable DEBUG
```

See [docs/camera.md](docs/camera.md) for details and Feishu setup, and [docs/logging.md](docs/logging.md) for the logging system.

## 🤝 Contributing

Issues and pull requests are welcome:

1. Fork this repository and create a feature branch (`git checkout -b feat/xxx`)
2. Commit your changes (following [Conventional Commits](https://www.conventionalcommits.org/))
3. Make sure new features come with passing unit tests
4. Open a pull request describing your changes

## 📄 License

This project is licensed under the [MIT License](LICENSE).
