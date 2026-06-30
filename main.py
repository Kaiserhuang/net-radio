#!/usr/bin/env python3
"""
Net Radio Player - 网络电台播放器
A futuristic desktop net radio player with real-time spectrum visualization.

Usage:
    python main.py
"""
import sys
import os

_root = os.path.dirname(os.path.abspath(__file__))
if _root not in sys.path:
    sys.path.insert(0, _root)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPalette, QColor
from station_parser import parse_stations
from ui.main_window import MainWindow


def setup_dark_palette(app):
    """Apply Fusion dark palette globally."""
    app.setStyle("Fusion")
    pal = QPalette()
    bg = QColor(8, 12, 28)
    surface = QColor(13, 21, 48)
    card = QColor(17, 26, 58)
    text = QColor(232, 240, 255)
    muted = QColor(122, 139, 176)
    accent = QColor(0, 180, 255)

    pal.setColor(QPalette.Window, bg)
    pal.setColor(QPalette.WindowText, text)
    pal.setColor(QPalette.Base, surface)
    pal.setColor(QPalette.AlternateBase, card)
    pal.setColor(QPalette.Text, text)
    pal.setColor(QPalette.Button, card)
    pal.setColor(QPalette.ButtonText, text)
    pal.setColor(QPalette.BrightText, QColor(255, 255, 255))
    pal.setColor(QPalette.Highlight, accent)
    pal.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    pal.setColor(QPalette.ToolTipBase, surface)
    pal.setColor(QPalette.ToolTipText, accent)
    pal.setColor(QPalette.Link, accent)
    pal.setColor(QPalette.PlaceholderText, muted)
    # Disabled colors
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(60, 70, 90))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(60, 70, 90))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(60, 70, 90))
    pal.setColor(QPalette.Disabled, QPalette.Base, QColor(10, 16, 35))

    app.setPalette(pal)

    # Global micro-stylesheet (only things palette can't handle)
    app.setStyleSheet("""
        QToolTip {
            border: 1px solid #00B4FF;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 11px;
            background-color: #0D1530;
            color: #00B4FF;
        }
        QScrollBar:vertical {
            background: #0D1530;
            width: 8px;
            border-radius: 4px;
        }
        QScrollBar::handle:vertical {
            background: #1A2D5A;
            border-radius: 4px;
            min-height: 30px;
        }
        QScrollBar::handle:vertical:hover {
            background: #00B4FF;
        }
        QScrollBar::add-line:vertical,
        QScrollBar::sub-line:vertical {
            height: 0px;
        }
    """)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Net Radio")
    setup_dark_palette(app)

    xls_path = os.path.join(_root, "radio-list.xls")
    stations = parse_stations(xls_path)
    print(f"Loaded {len(stations)} stations")

    window = MainWindow(stations)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
