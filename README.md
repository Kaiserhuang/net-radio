# NET RADIO ⟠ 网络电台播放器

[![Python](https://img.shields.io/badge/Python-3.12%2B-00B4FF?logo=python)]()
[![PySide6](https://img.shields.io/badge/PySide6-6.11-00FFC8?logo=qt)]()
[![License](https://img.shields.io/badge/License-MIT-64FF64)]()

> 一个具有实时频谱可视化功能的桌面网络电台播放器，深色科技感 UI 设计。

![Screenshot](screenshot.png)

---

## 功能特性

- **网络电台播放** — 支持 M3U8 / HTTP 直播流播放，基于 ffmpeg 解码
- **实时频谱分析** — 64 频段对数刻度 FFT 频谱柱状图，逐频段自适应动态归一化
- **频谱包络线** — 平滑攻击/释放的包络叠加显示
- **音频波形图** — 底部实时 PCM 波形绘制
- **电台列表** — 内置 3000+ 中文网络电台（中央台、国际台、各省市台）
- **分类筛选** — 按中央台、国际台、省份、音乐台、交通台、新闻台分类
- **搜索过滤** — 支持电台名称 / 地区模糊搜索
- **播放控制** — 播放 / 暂停 / 停止，音量调节
- **待机动画** — 无音频时动态正弦波频谱

## 技术栈

| 模块 | 技术 |
|------|------|
| GUI | PySide6 (Qt6) + Fusion 深色主题 |
| 音频解码 | ffmpeg → PCM s16le pipe |
| 音频输出 | Windows WinMM API (waveOut) |
| 频谱分析 | NumPy FFT (rfft, Hanning window) |
| 频谱渲染 | QPainter 自定义绘制 |
| 电台数据 | XLS → `station_parser.py` 自动分类 |

## 快速开始

### 依赖

- Python 3.12+
- ffmpeg（需加入 PATH 环境变量）

### 安装 & 运行

```bash
pip install PySide6 numpy xlrd Pillow
python main.py
```

### 打包为 EXE

```bash
pip install pyinstaller
pyinstaller net-radio.spec
# 输出: dist/NetRadio.exe
```

## 项目结构

```
net-radio/
├── main.py                  # 入口文件，深色主题配置
├── audio_engine.py          # 音频引擎：ffmpeg + WinMM + FFT
├── station_parser.py        # 电台列表解析 + 自动分类
├── radio-list.xls           # 电台数据（3000+ 个电台）
├── ui/
│   ├── __init__.py
│   ├── main_window.py       # 主窗口 UI
│   └── spectrum_widget.py   # 频谱可视化组件
├── screenshot.png           # 软件截图
├── net-radio.spec           # PyInstaller 打包配置
├── requirements.txt
├── LICENSE
└── .gitignore
```

## 架构示意

```
ffmpeg (网络流) ──pipe──→ PCM s16le ─┬→ WinMM waveOut (音频输出)
                                      └→ NumPy FFT ─→ 频谱柱状图 + 包络线 + 波形
```

- 音频引擎在 `QThread` 中运行，不阻塞 UI
- FFT 采用对数频段映射（20Hz-20kHz → 64 bands）
- 逐频段自适应归一化确保低频段不压制高频段

## 许可

[MIT](LICENSE)
