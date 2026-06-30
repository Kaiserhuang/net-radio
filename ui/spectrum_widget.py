"""
Spectrum Visualization Widget
- Frequency bars (spectrum) with neon glow
- Envelope overlay line
- Waveform display
- Circular VU meter in center
"""
import numpy as np
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QLinearGradient, QRadialGradient,
    QPainterPath, QPen, QBrush, QFont,
)
from PySide6.QtWidgets import QWidget


class SpectrumWidget(QWidget):
    """Futuristic spectrum visualization with bars, envelope, and waveform."""

    # Colors
    BAR_GRADIENT_START = QColor(0, 180, 255)    # Cyan
    BAR_GRADIENT_MID = QColor(0, 255, 200)       # Teal
    BAR_GRADIENT_END = QColor(100, 255, 100)     # Green
    ENVELOPE_COLOR = QColor(255, 255, 255, 180)  # White semi
    WAVE_COLOR = QColor(0, 255, 255, 120)        # Cyan semi
    GLOW_COLOR = QColor(0, 180, 255, 60)         # Cyan glow
    BG_COLOR = QColor(8, 12, 28)                 # Deep navy

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(640, 280)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

        # Data buffers
        self._spectrum = np.zeros(64, dtype=np.float32)
        self._envelope = np.zeros(64, dtype=np.float32)
        self._waveform = np.zeros(1024, dtype=np.float32)
        self._bar_peaks = np.zeros(64, dtype=np.float32)

        # Animation
        self._peak_decay = 0.78
        self._envelope_attack = 0.5
        self._envelope_release = 0.6
        self._envelope_target = np.zeros(64)

        # Rolling waveform buffer for persistence display
        self._wave_buf = np.zeros(4096, dtype=np.float32)
        self._wave_ptr = 0

        # Mode: 0=bars, 1=waveform
        self._mode = 0

        # Timer for auto-animation when idle
        self._idle_timer = QTimer(self)
        self._idle_timer.timeout.connect(self._animate_idle)
        self._idle_timer.setInterval(50)
        self._idle_bars = False
        self._idle_phase = 0.0

        # Refresh timer
        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self.update)
        self._refresh_timer.setInterval(16)  # ~60fps
        self._refresh_timer.start()
        self._idle_timer.start()

    def set_spectrum(self, mags: np.ndarray):
        """Set the current log-spaced frequency magnitudes (0-1)."""
        self._spectrum = mags.copy()
        self._envelope_target = np.maximum(mags, self._envelope_target * 0.5)

        # Gradually decay peaks
        self._bar_peaks *= self._peak_decay
        self._bar_peaks = np.maximum(self._bar_peaks, mags)

        self._idle_bars = False

    def set_waveform(self, pcm: np.ndarray):
        """Set PCM data for waveform display."""
        if len(pcm) < 2:
            return

        # Downsample to wave buf
        step = max(1, len(pcm) // 256)
        sampled = pcm[::step]

        n = min(len(sampled), len(self._wave_buf))
        if self._wave_ptr + n > len(self._wave_buf):
            # Wrap
            part1 = len(self._wave_buf) - self._wave_ptr
            self._wave_buf[self._wave_ptr:] = sampled[:part1]
            self._wave_buf[:n - part1] = sampled[part1:n]
            self._wave_ptr = n - part1
        else:
            self._wave_buf[self._wave_ptr:self._wave_ptr + n] = sampled[:n]
            self._wave_ptr = (self._wave_ptr + n) % len(self._wave_buf)

        # Update waveform display buffer
        display_len = min(1024, len(self._wave_buf))
        if self._wave_ptr >= display_len:
            self._waveform = self._wave_buf[self._wave_ptr - display_len:self._wave_ptr]
        else:
            # Needs wrap
            part = self._wave_buf[-display_len:]
            self._waveform = part

    def _animate_idle(self):
        """Generate aesthetic idle animation when no audio."""
        if not self._refresh_timer.isActive():
            return

        # Check if we have real audio data
        if np.max(self._spectrum) > 0.01:
            self._idle_bars = False
            return

        # Start idle animation
        self._idle_bars = True
        self._idle_phase += 0.06
        t = self._idle_phase
        for i in range(64):
            # Sine sweep with phase offset per bar - more dramatic
            phase = t * 1.5 + i * 0.18
            val = (np.sin(phase) * 0.5 + 0.5) * 0.35 * (1 - i / 72)
            self._spectrum[i] = val
            self._bar_peaks[i] = max(self._bar_peaks[i] * 0.93, val)

    def paintEvent(self, event):
        """Draw the spectrum visualization."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()

        # Background
        p.fillRect(self.rect(), self.BG_COLOR)

        # Subtle grid
        p.setPen(QPen(QColor(30, 60, 100, 60), 1))
        gh = h / 4
        for i in range(5):
            y = int(i * gh)
            p.drawLine(0, y, w, y)

        # Draw waveform at bottom 25%
        wh = h // 4
        self._draw_waveform(p, 0, h - wh, w, wh)

        # Draw spectrum bars in upper 75%
        music_h = h - wh
        self._draw_spectrum(p, 0, 0, w, music_h)

        # Draw envelope
        self._draw_envelope(p, 0, 0, w, music_h)

        # Draw info overlay
        self._draw_overlay(p, w, h)

        p.end()

    def _draw_spectrum(self, p, x, y, w, h):
        """Draw vertical frequency bars."""
        n = len(self._spectrum)
        if n == 0:
            return

        bar_w = w / n
        gap = max(1, int(bar_w * 0.15))
        bar_actual = max(bar_w - gap, 1)

        # Gradient
        grad = QLinearGradient(0, y, 0, y + h)
        grad.setColorAt(0.0, self.BAR_GRADIENT_START)
        grad.setColorAt(0.4, self.BAR_GRADIENT_MID)
        grad.setColorAt(0.8, self.BAR_GRADIENT_END)
        grad.setColorAt(1.0, QColor(0, 80, 40, 80))
        brush = QBrush(grad)

        for i in range(n):
            val = self._spectrum[i]
            bar_h = max(1, int(val * h))
            bx = x + i * bar_w + gap / 2
            by = y + h - bar_h

            # Glow effect
            glow_w = bar_actual + 8
            glow_h_ = bar_h + 4
            if val > 0.05:
                glow_color = QColor(0, 180, 255, int(val * 40))
                p.setPen(QPen(glow_color, 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(
                    bx - 4, by - 2,
                    int(glow_w), int(glow_h_),
                    1, 1
                )

            # Bar body
            p.setBrush(brush)
            p.setPen(Qt.NoPen)
            p.drawRect(
                int(bx), int(by),
                int(bar_actual), int(bar_h)
            )

            # Peak dot
            peak = self._bar_peaks[i]
            peak_y = y + h - max(1, int(peak * h))
            p.setPen(QPen(self.ENVELOPE_COLOR, 2))
            p.setBrush(self.ENVELOPE_COLOR)
            p.drawEllipse(QPointF(bx + bar_actual / 2, peak_y), 2, 2)

    def _draw_envelope(self, p, x, y, w, h):
        """Draw envelope overlay line over the bars."""
        n = len(self._envelope_target)
        if n < 2:
            return

        # Smooth envelope towards target
        attack = self._envelope_attack
        release = self._envelope_release
        for i in range(n):
            target = self._envelope_target[i]
            if target > self._envelope[i]:
                self._envelope[i] += (target - self._envelope[i]) * attack
            else:
                self._envelope[i] += (target - self._envelope[i]) * release

        path = QPainterPath()
        bar_w = w / n
        for i in range(n):
            ex = x + i * bar_w + bar_w / 2
            ey = y + h - max(1, self._envelope[i] * h)
            if i == 0:
                path.moveTo(ex, ey)
            else:
                path.lineTo(ex, ey)

        # Envelope line
        p.setPen(QPen(self.ENVELOPE_COLOR, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        # Fill under envelope
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(0, 180, 255, 15))
        grad.setColorAt(1.0, QColor(0, 255, 200, 0))

        fill_path = QPainterPath(path)
        fill_path.lineTo(w, y + h)
        fill_path.lineTo(0, y + h)
        fill_path.closeSubpath()
        p.fillPath(fill_path, QBrush(grad))

    def _draw_waveform(self, p, x, y, w, h):
        """Draw the audio waveform."""
        n = len(self._waveform)
        if n < 2:
            return

        # Background gradient
        bg_grad = QLinearGradient(0, y, 0, y + h)
        bg_grad.setColorAt(0.0, QColor(8, 12, 28, 0))
        bg_grad.setColorAt(1.0, QColor(8, 12, 28, 200))
        p.fillRect(QRectF(x, y, w, h), QBrush(bg_grad))

        # Horizontal divider lines
        p.setPen(QPen(QColor(0, 180, 255, 30), 1))
        mid_y = y + h / 2
        p.drawLine(x, mid_y, x + w, mid_y)

        # Normalize
        wf = self._waveform.copy()
        max_val = max(np.max(np.abs(wf)), 1)
        wf = wf / max_val

        # Draw waveform
        path = QPainterPath()
        step = max(1, n // w)
        path.moveTo(x, mid_y)
        for i in range(0, n, step):
            px = x + (i / n) * w
            py = mid_y + wf[i] * (h / 2 - 4)
            if i == 0:
                path.moveTo(px, py)
            else:
                path.lineTo(px, py)

        # Glow
        p.setPen(QPen(self.GLOW_COLOR, 8, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)

        # Main stroke
        p.setPen(QPen(self.WAVE_COLOR, 2, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)

    def _draw_overlay(self, p, w, h):
        """Draw subtle overlay info/logo."""
        p.setPen(QColor(0, 180, 255, 60))
        small_font = QFont("Segoe UI", 9)
        p.setFont(small_font)

        # Corner labels
        label = "SPECTRUM ANALYZER"
        fm = p.fontMetrics()
        p.drawText(w - fm.horizontalAdvance(label) - 8, fm.height() + 4, label)

        label = f"FFT 2048"
        p.drawText(w - fm.horizontalAdvance(label) - 8, h - fm.descent() - 4, label)

    def set_mode(self, mode):
        """0 = bars, 1 = waveform full."""
        self._mode = mode
        self.update()
