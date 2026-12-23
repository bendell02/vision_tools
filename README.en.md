# vision_tools

English | [简体中文](README.md)

A machine vision toolbox built on **Python + OpenCV**, focused on **general image processing** and **camera acquisition**, providing ready-to-use utilities for computer vision projects.

> ⚠️ This project is in early development. The directory structure and APIs may change. Contributions are welcome.

## ✨ Planned Features

| Module | Description | Status |
| --- | --- | --- |
| `processing` | General image processing: grayscale conversion, filtering & denoising, edge detection, morphology, color space conversion, thresholding, etc. | 🚧 In progress |
| `camera` | Camera acquisition: USB camera streaming, industrial camera SDK wrappers, frame grabbing & recording | 📋 Planned |
| `utils` | Common utilities: image I/O (Unicode path support), result visualization, shape/type conversion, etc. | 🚧 In progress |

## 📁 Directory Structure

```
vision_tools/
├── vision_tools/            # Source package
│   ├── __init__.py
│   ├── processing/          # Image processing module
│   ├── camera/              # Camera acquisition module
│   └── utils/               # Common utilities
├── examples/                # Usage examples
├── tests/                   # Unit tests
├── docs/                    # Documentation
├── requirements.txt         # Dependencies
├── pyproject.toml           # Packaging config
└── README.md
```

## 🔧 Requirements

- Python >= 3.9
- OpenCV >= 4.5 (`opencv-contrib-python`)
- NumPy

## 🚀 Installation

```bash
# Clone the repository
git clone https://gitee.com/bendell02/vision_tools.git
cd vision_tools

# Install dependencies
pip install -r requirements.txt

# Install in editable mode (for development)
pip install -e .
```

## 📖 Quick Start

The following API examples are planned (available once implemented):

```python
import vision_tools as vt

# Image processing: read (Unicode path supported) → grayscale → edge detection
img = vt.utils.imread("images/demo.png")
gray = vt.processing.to_gray(img)
edges = vt.processing.canny(gray, low=50, high=150)

# Camera acquisition: open a USB camera and grab one frame
with vt.camera.USBCamera(index=0, width=1280, height=720) as cam:
    frame = cam.grab()
```

## 🤝 Contributing

Issues and pull requests are welcome:

1. Fork this repository and create a feature branch (`git checkout -b feat/xxx`)
2. Commit your changes (following [Conventional Commits](https://www.conventionalcommits.org/))
3. Make sure new features come with passing unit tests
4. Open a pull request describing your changes

## 📄 License

This project is licensed under the [MIT License](LICENSE).
