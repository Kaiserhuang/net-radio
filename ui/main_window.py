"""
Main window - Futuristic net radio player UI
"""
import sys, os
_srcdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _srcdir not in sys.path:
    sys.path.insert(0, _srcdir)

import numpy as np
from PySide6.QtCore import Qt, QTimer, QSize, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QLinearGradient, QRadialGradient, QPen, QBrush, QFont, QIcon, QPixmap, QFontDatabase, QAction, QPalette
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QSlider, QLabel, QListWidget, QListWidgetItem, QSplitter,
    QFrame, QApplication, QSizePolicy, QAbstractItemView, QScrollBar,
    QLineEdit, QGroupBox, QGridLayout, QStackedWidget,
)

from ui.spectrum_widget import SpectrumWidget
from station_parser import Station

# ── Modern dark theme palette ─────────────────────────────────
DARK_BG = "#080C1C"
DARK_SURFACE = "#0D1530"
DARK_CARD = "#111A3A"
ACCENT_CYAN = "#00B4FF"
ACCENT_TEAL = "#00FFC8"
ACCENT_GREEN = "#64FF64"
TEXT_PRIMARY = "#E8F0FF"
TEXT_SECONDARY = "#7A8BB0"
BORDER_SUBTLE = "#1A2D5A"
SURFACE_HOVER = "#162050"


class ModernButton(QPushButton):
    """Styled button with hover/active glow."""

    def __init__(self, text="", icon_char="", parent=None):
        super().__init__(text, parent)
        self._icon_char = icon_char
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(44, 44)
        self.setMaximumSize(52, 52)
        style = f"""
        QPushButton {{
            background-color: {DARK_CARD};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 22px;
            font-size: 11px;
            font-weight: bold;
            padding: 4px;
        }}
        QPushButton:hover {{
            background-color: {SURFACE_HOVER};
            border: 1px solid {ACCENT_CYAN};
        }}
        QPushButton:pressed {{
            background-color: #1A3060;
            border: 1px solid {ACCENT_TEAL};
        }}
        QPushButton:disabled {{
            color: #3A4A6A;
            border-color: #1A1A3A;
        }}
        """
        self.setStyleSheet(style)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._icon_char:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QColor(ACCENT_CYAN))
            font = QFont("Segoe UI", 18)
            p.setFont(font)
            p.drawText(self.rect(), Qt.AlignCenter, self._icon_char)
            p.end()


class VolumeSlider(QSlider):
    """Custom volume slider with gradient fill."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.setMinimum(0)
        self.setMaximum(100)
        self.setValue(80)
        self.setFixedHeight(24)
        style = f"""
        QSlider::groove:horizontal {{
            background: {DARK_CARD};
            height: 4px;
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            background: {ACCENT_CYAN};
            width: 14px;
            height: 14px;
            margin: -5px 0;
            border-radius: 7px;
        }}
        QSlider::handle:horizontal:hover {{
            background: {ACCENT_TEAL};
        }}
        QSlider::sub-page:horizontal {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 {ACCENT_CYAN}, stop:1 {ACCENT_TEAL});
            height: 4px;
            border-radius: 2px;
        }}
        """
        self.setStyleSheet(style)


class ScrollableStationList(QListWidget):
    """Custom station list with dark theme."""

    station_selected = Signal(Station)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSpacing(1)
        self.setUniformItemSizes(True)

        style = f"""
        QListWidget {{
            background-color: {DARK_SURFACE};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 8px;
            padding: 4px;
            font-size: 12px;
        }}
        QListWidget::item {{
            background-color: {DARK_CARD};
            border-radius: 6px;
            padding: 8px 12px;
            margin: 1px 2px;
        }}
        QListWidget::item:hover {{
            background-color: {SURFACE_HOVER};
            border: 1px solid {ACCENT_CYAN};
        }}
        QListWidget::item:selected {{
            background-color: #0A2A5A;
            border: 1px solid {ACCENT_CYAN};
            color: {ACCENT_CYAN};
        }}
        QScrollBar:vertical {{
            background: {DARK_SURFACE};
            width: 8px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: {BORDER_SUBTLE};
            border-radius: 4px;
            min-height: 30px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {ACCENT_CYAN};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0;
        }}
        """
        self.setStyleSheet(style)
        self.itemDoubleClicked.connect(self._on_double_click)

        # Search filter
        self._stations: list[Station] = []
        self._filtered: list[Station] = []
        self._category = ""
        self._search_text = ""

    def load_stations(self, stations: list[Station]):
        self._all_stations = list(stations)
        self._stations = list(stations)
        self._category = ""
        self._search_text = ""
        self._rebuild()

    def _rebuild(self):
        self.clear()
        stations = self._stations
        # Apply category filter first
        if self._category and self._category != "全部":
            stations = [s for s in stations if s.category == self._category]
        # Apply search filter
        st = self._search_text
        if st:
            stations = [
                s for s in stations
                if st in s.name.lower() or st in s.region.lower() or st in s.url.lower()
            ]
        self._filtered = stations
        for st in stations:
            display = st.name
            if st.region:
                display = f"[{st.region}] {st.name}"
            item = QListWidgetItem(display)
            item.setData(Qt.UserRole, st)
            self.addItem(item)

    def set_category(self, cat: str):
        self._category = cat
        self._rebuild()

    def set_search(self, text: str):
        self._search_text = text.lower().strip()
        self._rebuild()

    def _on_double_click(self, item):
        st = item.data(Qt.UserRole)
        if st:
            self.station_selected.emit(st)


# ── Category bar widget ──────────────────────────────────────
class CategoryBar(QWidget):
    """Horizontal scrolling category/channel bar."""

    category_changed = Signal(str)

    # Category label -> list of substrings to match (used by MainWindow)
    CATEGORY_RULES = {
        "全部": None,
        "中央台": ["中央", "CNR", "中国之声", "经济之声", "音乐之声", "中华之声", "神州之声", "华夏之声", "香港之声", "文艺之声", "老年之声", "阅读之声", "中国交通广播", "中国乡村之声", "藏语广播", "维吾尔语广播"],
        "国际台": ["CRI", "国际", "HITFM", "环球", "CGTN"],
        "北京": ["北京"],
        "上海": ["上海"],
        "天津": ["天津"],
        "广东": ["广东", "广州", "深圳", "珠海", "佛山", "东莞", "中山", "惠州", "汕头", "江门"],
        "浙江": ["浙江", "杭州", "宁波", "温州", "嘉兴", "湖州", "绍兴", "金华", "台州"],
        "江苏": ["江苏", "南京", "苏州", "无锡", "常州", "南通", "徐州", "扬州", "镇江", "盐城"],
        "音乐台": ["音乐", "Music", "动听", "Hi-Fi", "经典"],
        "交通台": ["交通", "路况", "驾车"],
        "新闻台": ["新闻", "资讯", "综合广播", "新闻广播", "News"],
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self._categories = list(self.CATEGORY_RULES.keys())
        self._current = "全部"
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(4)

        for cat in self._categories:
            btn = QPushButton(cat)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(28)
            style = f"""
            QPushButton {{
                background-color: {DARK_CARD};
                color: {TEXT_SECONDARY};
                border: 1px solid {BORDER_SUBTLE};
                border-radius: 14px;
                padding: 2px 14px;
                font-size: 11px;
            }}
            QPushButton:hover {{
                background-color: {SURFACE_HOVER};
                color: {ACCENT_CYAN};
                border: 1px solid {ACCENT_CYAN};
            }}
            QPushButton:checked {{
                background-color: #0A2A5A;
                color: {ACCENT_CYAN};
                border: 1px solid {ACCENT_CYAN};
            }}
            """
            btn.setStyleSheet(style)
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, c=cat, b=btn: self._on_category(c, b))
            layout.addWidget(btn)

        # Select "全部" by default
        if layout.count() > 0:
            w = layout.itemAt(0).widget()
            if w:
                w.setChecked(True)

        layout.addStretch()

    def _on_category(self, cat, btn):
        # Uncheck all others
        for i in range(self.layout().count()):
            w = self.layout().itemAt(i).widget()
            if isinstance(w, QPushButton) and w != btn:
                w.setChecked(False)
        btn.setChecked(True)
        self._current = cat
        self.category_changed.emit(cat)

    @property
    def current_category(self):
        return self._current


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self, stations: list[Station]):
        super().__init__()
        self._stations = stations
        self._current_station: Station | None = None
        self._audio_engine = None
        self._is_playing = False
        self._is_paused = False
        self._volume = 0.8

        self.setWindowTitle("NET RADIO · 网络电台播放器")
        self.setMinimumSize(1100, 720)
        self.resize(1280, 800)

        # Center the window
        screen = QApplication.primaryScreen()
        if screen:
            center = screen.availableGeometry().center()
            fg = self.frameGeometry()
            fg.moveCenter(center)
            self.move(fg.topLeft())

        self._setup_ui()
        self._setup_audio()

    def _setup_background(self):
        """Apply dark palette as base."""

        palette = self.palette()
        palette.setColor(QPalette.Window, QColor(DARK_BG))
        palette.setColor(QPalette.Base, QColor(DARK_SURFACE))
        palette.setColor(QPalette.Text, QColor(TEXT_PRIMARY))
        palette.setColor(QPalette.WindowText, QColor(TEXT_PRIMARY))
        palette.setColor(QPalette.Button, QColor(DARK_CARD))
        palette.setColor(QPalette.ButtonText, QColor(TEXT_PRIMARY))
        palette.setColor(QPalette.Highlight, QColor(ACCENT_CYAN))
        palette.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
        self.setPalette(palette)

    def _setup_ui(self):
        """Build the main UI layout."""
        central = QWidget()
        self.setCentralWidget(central)
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        main_container = QWidget()
        main_layout = QVBoxLayout(main_container)
        main_layout.setContentsMargins(16, 12, 16, 12)
        main_layout.setSpacing(8)

        # ── Top bar ──────────────────────────────────────
        top_bar = QWidget()
        top_bar.setFixedHeight(36)
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(0, 0, 0, 0)

        title = QLabel("⟠ NET RADIO")
        title.setStyleSheet(f"""
            color: {ACCENT_CYAN};
            font-size: 18px;
            font-weight: bold;
            letter-spacing: 4px;
        """)
        top_layout.addWidget(title)

        top_layout.addStretch()

        # Status text
        self._status_label = QLabel("⏹ 待播放")
        self._status_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 12px;")
        top_layout.addWidget(self._status_label)

        top_layout.addSpacing(16)

        main_layout.addWidget(top_bar)

        # ── Spectrum section ──────────────────────────────
        self._spectrum = SpectrumWidget()
        main_layout.addWidget(self._spectrum, stretch=3)

        # ── Now playing ───────────────────────────────────
        self._now_playing = NowPlayingBar()
        main_layout.addWidget(self._now_playing)

        # ── Controls ─────────────────────────────────────
        controls = self._build_controls()
        main_layout.addWidget(controls)

        # ── Separator ─────────────────────────────────────
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background-color: {BORDER_SUBTLE};")
        main_layout.addWidget(sep)

        # ── Bottom: Station list ──────────────────────────
        bottom_section = QWidget()
        bottom_layout = QVBoxLayout(bottom_section)
        bottom_layout.setContentsMargins(0, 4, 0, 0)
        bottom_layout.setSpacing(4)

        # Category bar
        self._category_bar = CategoryBar()
        self._category_bar.category_changed.connect(self._filter_by_category)
        bottom_layout.addWidget(self._category_bar)

        # Search bar
        search_layout = QHBoxLayout()
        search_layout.setSpacing(8)
        search_icon = QLabel("⌕")
        search_icon.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 16px;")
        search_layout.addWidget(search_icon)

        self._search_box = QLineEdit()
        self._search_box.setPlaceholderText("搜索电台名称 / 地区...")
        self._search_box.setStyleSheet(f"""
            QLineEdit {{
                background-color: {DARK_SURFACE};
                color: {TEXT_PRIMARY};
                border: 1px solid {BORDER_SUBTLE};
                border-radius: 16px;
                padding: 6px 14px;
                font-size: 12px;
            }}
            QLineEdit:focus {{
                border: 1px solid {ACCENT_CYAN};
            }}
        """)
        self._search_box.setFixedHeight(32)
        self._search_box.textChanged.connect(self._on_search)
        search_layout.addWidget(self._search_box)

        # Station count
        self._count_label = QLabel(f"{len(self._stations)} stations")
        self._count_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11px;")
        search_layout.addWidget(self._count_label)

        bottom_layout.addLayout(search_layout)

        # Station list
        self._station_list = ScrollableStationList()
        self._station_list.load_stations(self._stations)
        self._station_list.station_selected.connect(self._play_station)
        bottom_layout.addWidget(self._station_list, stretch=1)

        main_layout.addWidget(bottom_section, stretch=4)

        outer_layout.addWidget(main_container)

        # Window chrome
        self.setStyleSheet(f"""
            QMainWindow {{ background-color: {DARK_BG}; }}
            QToolTip {{
                background-color: {DARK_SURFACE};
                color: {TEXT_PRIMARY};
                border: 1px solid {ACCENT_CYAN};
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 11px;
            }}
        """)

    def _build_controls(self):
        """Build the playback control bar."""
        controls = QWidget()
        controls.setFixedHeight(56)
        layout = QHBoxLayout(controls)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(12)

        # Play/Pause
        self._play_btn = ModernButton(icon_char="▶")
        self._play_btn.clicked.connect(self._toggle_play)
        self._play_btn.setToolTip("播放/暂停")
        layout.addWidget(self._play_btn)

        # Stop
        stop_btn = ModernButton(icon_char="■")
        stop_btn.clicked.connect(self._stop)
        stop_btn.setToolTip("停止")
        layout.addWidget(stop_btn)

        layout.addSpacing(16)

        # Volume icon
        vol_icon = QLabel("🔊")
        vol_icon.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 16px;")
        layout.addWidget(vol_icon)

        # Volume slider
        self._volume_slider = VolumeSlider()
        self._volume_slider.setValue(int(self._volume * 100))
        self._volume_slider.valueChanged.connect(self._on_volume_change)
        layout.addWidget(self._volume_slider)

        layout.addStretch()

        # Info badges
        info_text = QLabel("M3U8 · PCM · FFT 2048")
        info_text.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 10px; letter-spacing: 1px;")
        layout.addWidget(info_text)

        return controls

    def _setup_audio(self):
        """Initialize audio engine."""
        from audio_engine import AudioEngine
        self._audio_engine = AudioEngine()
        self._audio_engine.state_changed.connect(self._on_state_change)
        self._audio_engine.error_occurred.connect(self._on_error)
        self._audio_engine.pcm_ready.connect(self._on_pcm)
        self._audio_engine.fft_ready.connect(self._on_fft)

    # ── Slots ──────────────────────────────────────────────

    def _play_station(self, station: Station):
        self._current_station = station
        self._now_playing.set_station(station)
        self._status_label.setText(f"▶ 连接中... {station.name}")

        if self._audio_engine:
            self._audio_engine.play(station.url, station.name)
            self._is_playing = True
            self._is_paused = False
            self._play_btn._icon_char = "⏸"
            self._play_btn.update()

    def _toggle_play(self):
        if not self._current_station:
            return

        if self._is_paused:
            self._audio_engine.resume()
            self._is_paused = False
            self._play_btn._icon_char = "⏸"
            self._status_label.setText(f"▶ {self._current_station.name}")
        elif self._is_playing:
            self._audio_engine.pause()
            self._is_paused = True
            self._play_btn._icon_char = "▶"
            self._status_label.setText(f"⏸ 已暂停")
        else:
            if self._current_station:
                self._play_station(self._current_station)
        self._play_btn.update()

    def _stop(self):
        if self._audio_engine:
            self._audio_engine.stop()
        self._is_playing = False
        self._is_paused = False
        self._play_btn._icon_char = "▶"
        self._play_btn.update()
        self._status_label.setText("⏹ 已停止")

    def _on_volume_change(self, val):
        self._volume = val / 100.0
        if self._audio_engine:
            self._audio_engine.volume = self._volume

    def _on_search(self, text):
        self._station_list.set_search(text)

    def _filter_by_category(self, cat):
        self._station_list.set_category(cat)

    def _on_state_change(self, state):
        from audio_engine import PlayState
        if state == PlayState.PLAYING and self._current_station:
            self._status_label.setText(f"▶ {self._current_station.name}")
        elif state == PlayState.BUFFERING:
            self._status_label.setText("⟳ 缓冲中...")
        elif state == PlayState.STOPPED:
            self._status_label.setText("⏹ 已停止")
        elif state == PlayState.ERROR:
            self._status_label.setText("⚠ 播放错误")

    def _on_error(self, msg):
        self._status_label.setText(f"⚠ {msg[:40]}")

    def _on_pcm(self, pcm: np.ndarray):
        self._spectrum.set_waveform(pcm)

    def _on_fft(self, data):
        _, mags = data
        self._spectrum.set_spectrum(mags)

    def closeEvent(self, event):
        if self._audio_engine:
            self._audio_engine.stop()
            self._audio_engine.wait(2000)
        super().closeEvent(event)


class NowPlayingBar(QWidget):
    """Displays currently playing station info."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(44)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)

        # Animated dot
        self._dot = QLabel("●")
        self._dot.setStyleSheet(f"color: {ACCENT_TEAL}; font-size: 10px;")
        layout.addWidget(self._dot)

        # Station name
        self._name = QLabel("未选择电台")
        self._name.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 13px; font-weight: bold;")
        layout.addWidget(self._name)

        layout.addSpacing(8)

        # URL
        self._url = QLabel("")
        self._url.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 10px;")
        layout.addWidget(self._url)

        layout.addStretch()

        # Region badge
        self._region = QLabel("")
        self._region.setStyleSheet(f"""
            background-color: {DARK_CARD};
            color: {ACCENT_CYAN};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 8px;
            padding: 2px 10px;
            font-size: 10px;
        """)
        layout.addWidget(self._region)

    def set_station(self, station: Station):
        self._name.setText(station.name)
        self._url.setText(station.url)
        self._dot.setStyleSheet(f"color: {ACCENT_TEAL}; font-size: 10px;")
        if station.region:
            self._region.setText(station.region)
            self._region.show()
        else:
            self._region.hide()

    def set_playing(self, playing: bool):
        color = ACCENT_TEAL if playing else TEXT_SECONDARY
        self._dot.setStyleSheet(f"color: {color}; font-size: 10px;")
