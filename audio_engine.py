"""
Net Radio - Network Radio Player
Audio engine: ffmpeg pipe → PCM → winmm audio output + numpy FFT analysis
"""
import subprocess
import threading
import queue
import time
import ctypes
import ctypes.wintypes
from PySide6.QtCore import QThread, Signal
import numpy as np
from enum import IntEnum
from collections import deque

# ── WinMM Structures ──────────────────────────────────────────────
WAVE_FORMAT_PCM = 1
CALLBACK_NULL = 0
WAVE_MAPPER = -1
WHDR_DONE = 0x00000001
WHDR_PREPARED = 0x00000002


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", ctypes.wintypes.WORD),
        ("nChannels", ctypes.wintypes.WORD),
        ("nSamplesPerSec", ctypes.wintypes.DWORD),
        ("nAvgBytesPerSec", ctypes.wintypes.DWORD),
        ("nBlockAlign", ctypes.wintypes.WORD),
        ("wBitsPerSample", ctypes.wintypes.WORD),
        ("cbSize", ctypes.wintypes.WORD),
    ]


class WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_char_p),
        ("dwBufferLength", ctypes.wintypes.DWORD),
        ("dwBytesRecorded", ctypes.wintypes.DWORD),
        ("dwUser", ctypes.wintypes.DWORD),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("dwLoops", ctypes.wintypes.DWORD),
        ("lpNext", ctypes.POINTER("WAVEHDR")),
        ("reserved", ctypes.wintypes.DWORD),
    ]


class PlayState(IntEnum):
    STOPPED = 0
    PLAYING = 1
    PAUSED = 2
    BUFFERING = 3
    ERROR = 4


class AudioEngine(QThread):
    """Audio engine that runs ffmpeg in a subprocess and provides PCM data + FFT for visualization."""

    pcm_ready = Signal(object)  # numpy array of mono PCM data
    fft_ready = Signal(object)  # tuple: (frequencies, magnitudes)
    state_changed = Signal(int)  # PlayState
    error_occurred = Signal(str)
    stream_info = Signal(str, str)  # station_name, info

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = False
        self._paused = False
        self._ffmpeg_proc = None
        self._wave_out = None
        self._url = ""
        self._station_name = ""
        self._volume = 0.8
        self._lock = threading.Lock()

        # FFT parameters
        self._fft_size = 2048
        self._smoothing = 0.35  # lower = faster response
        self._smoothed_mags = None
        self._band_history = np.ones(64) * 1e-6
        self._band_decay = 0.92

        # Audio output parameters
        self._sample_rate = 44100
        self._channels = 2
        self._bit_depth = 16

        # For monitoring
        self._bytes_read = 0
        self._chunk_duration = 0.05  # seconds per chunk

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, val):
        self._volume = max(0.0, min(1.0, val))
        if self._wave_out:
            self._wave_out.set_volume(self._volume)

    @property
    def state(self):
        if not self._running:
            return PlayState.STOPPED
        if self._paused:
            return PlayState.PAUSED
        return PlayState.PLAYING

    def play(self, url, station_name=""):
        with self._lock:
            self._url = url
            self._station_name = station_name
            self._paused = False
        if self.isRunning():
            self.stop()
            self.wait(3000)
        self.start()

    def stop(self):
        with self._lock:
            self._running = False
        self._kill_ffmpeg()

    def pause(self):
        self._paused = True
        self._stop_waveout()

    def resume(self):
        self._paused = False
        # Drain stale buffered data from pipe
        if self._ffmpeg_proc and self._ffmpeg_proc.poll() is None:
            try:
                for _ in range(200):
                    buf = self._ffmpeg_proc.stdout.read(8192)
                    if not buf or len(buf) < 8192:
                        break
            except Exception:
                pass
        self._start_waveout()

    def _kill_ffmpeg(self):
        if self._ffmpeg_proc:
            try:
                self._ffmpeg_proc.kill()
                self._ffmpeg_proc.wait(timeout=2)
            except Exception:
                pass
            self._ffmpeg_proc = None

    def _start_waveout(self):
        if self._wave_out:
            try:
                self._wave_out.close()
            except Exception:
                pass
        self._wave_out = WaveOutPlayer(
            rate=self._sample_rate,
            channels=self._channels,
            bits=self._bit_depth,
        )
        self._wave_out.set_volume(self._volume)

    def _stop_waveout(self):
        if self._wave_out:
            try:
                self._wave_out.close()
            except Exception:
                pass
            self._wave_out = None

    def run(self):
        self._running = True
        self.state_changed.emit(PlayState.BUFFERING)

        chunk_size = int(self._sample_rate * self._chunk_duration)
        bytes_per_sample = self._channels * (self._bit_depth // 8)
        read_size = chunk_size * bytes_per_sample

        cmd = [
            "ffmpeg",
            "-i", self._url,
            "-f", "s16le",
            "-acodec", "pcm_s16le",
            "-ar", str(self._sample_rate),
            "-ac", str(self._channels),
            "-loglevel", "quiet",
            "-",
        ]

        try:
            self._ffmpeg_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=read_size * 4,
            )
        except FileNotFoundError:
            self.error_occurred.emit("ffmpeg not found. Please install ffmpeg and add it to PATH.")
            self.state_changed.emit(PlayState.ERROR)
            self._running = False
            return
        except Exception as e:
            self.error_occurred.emit(f"Cannot start ffmpeg: {e}")
            self.state_changed.emit(PlayState.ERROR)
            self._running = False
            return

        # Start audio output
        try:
            self._start_waveout()
        except Exception as e:
            self.error_occurred.emit(f"Cannot open audio device: {e}")

        self.state_changed.emit(PlayState.PLAYING)

        buf = b""
        while self._running:
            if self._paused:
                time.sleep(0.05)
                continue

            try:
                raw = self._ffmpeg_proc.stdout.read(read_size)
            except Exception:
                break

            if not raw:
                # Check if process died
                rc = self._ffmpeg_proc.poll()
                if rc is not None and rc != 0:
                    self.error_occurred.emit(f"ffmpeg exited with code {rc}")
                    self.state_changed.emit(PlayState.ERROR)
                break

            # Send to audio output
            try:
                if self._wave_out:
                    self._wave_out.write(raw)
            except Exception:
                pass

            # Convert to numpy for visualization
            try:
                pcm = np.frombuffer(raw, dtype=np.int16).reshape(-1, self._channels)
                mono = pcm.mean(axis=1).astype(np.float32)
                self.pcm_ready.emit(mono)

                # Run FFT
                self._compute_fft(mono)
            except Exception:
                pass

        # Cleanup
        self._stop_waveout()
        self._kill_ffmpeg()
        self._running = False
        self.state_changed.emit(PlayState.STOPPED)

    def _compute_fft(self, mono):
        n = len(mono)
        if n < 64:
            return

        # Apply window function
        window = np.hanning(n)
        windowed = mono * window

        # FFT
        fft = np.fft.rfft(windowed)
        mags = np.abs(fft) / n

        freqs = np.fft.rfftfreq(n, 1.0 / self._sample_rate)

        # Log-scale mapping to ~64 bands
        target_bands = len(self._band_history)
        log_mags = self._log_scale_frequencies(mags, freqs, target_bands)

        # Per-band adaptive normalization
        for i in range(target_bands):
            self._band_history[i] = max(log_mags[i], self._band_history[i] * self._band_decay)

        # Normalize each band against its own history
        normalized = np.zeros(target_bands)
        for i in range(target_bands):
            ref = max(self._band_history[i], 1e-10)
            normalized[i] = log_mags[i] / ref

        # Power curve - emphasize mid-range activity
        normalized = np.power(np.clip(normalized, 0, 1), 0.7)

        # Smoothing
        s = self._smoothing
        if self._smoothed_mags is None or len(self._smoothed_mags) != target_bands:
            self._smoothed_mags = normalized
        else:
            self._smoothed_mags = s * self._smoothed_mags + (1 - s) * normalized

        self.fft_ready.emit((freqs, self._smoothed_mags))

    @staticmethod
    def _log_scale_frequencies(mags, freqs, num_bands):
        """Map FFT bins to perceptually-spaced frequency bands (0-1)."""
        if len(mags) == 0:
            return np.zeros(num_bands)

        max_freq = freqs[-1] if len(freqs) > 0 else 22050
        min_freq = 20.0  # 20 Hz minimum

        # Log-spaced band edges
        bands = np.logspace(np.log10(min_freq), np.log10(max_freq), num_bands + 1)

        result = np.zeros(num_bands)
        for i in range(num_bands):
            lo, hi = bands[i], bands[i + 1]
            mask = (freqs >= lo) & (freqs < hi)
            if np.any(mask):
                result[i] = np.mean(mags[mask])
            else:
                result[i] = 0

        # Dynamic normalization: normalize to peak, then apply power curve
        band_max = np.max(result)
        if band_max > 1e-10:
            result = result / band_max
        # Apply power curve: lower exponent = brighter low signals
        result = np.power(np.clip(result, 0, 1), 0.6)

        return result


class WaveOutPlayer:
    """Windows audio output via winmm waveOut functions."""

    def __init__(self, rate=44100, channels=2, bits=16):
        self._winmm = ctypes.windll.winmm
        self._block_align = channels * (bits // 8)
        self._avg_bytes_per_sec = rate * self._block_align

        fmt = WAVEFORMATEX(
            WAVE_FORMAT_PCM,
            channels,
            rate,
            self._avg_bytes_per_sec,
            self._block_align,
            bits,
            0,
        )

        self._h_wave = ctypes.wintypes.HANDLE()
        ret = self._winmm.waveOutOpen(
            ctypes.byref(self._h_wave),
            WAVE_MAPPER,
            ctypes.byref(fmt),
            0,
            0,
            CALLBACK_NULL,
        )
        if ret != 0:
            raise RuntimeError(f"waveOutOpen failed: {ret}")

        self._headers: list[WAVEHDR] = []
        self._buffers: list[ctypes.Array] = []
        self._lock = threading.Lock()

    def set_volume(self, volume: float):
        """Set volume 0.0-1.0."""
        v = max(0, min(0xFFFF, int(volume * 0xFFFF)))
        packed = ctypes.wintypes.DWORD(v | (v << 16))
        self._winmm.waveOutSetVolume(self._h_wave, packed)

    def write(self, data: bytes):
        """Queue PCM data for playback."""
        if not data:
            return
        with self._lock:
            buf = ctypes.create_string_buffer(data)
            hdr = WAVEHDR()
            hdr.lpData = ctypes.cast(buf, ctypes.c_char_p)
            hdr.dwBufferLength = len(data)
            hdr.dwFlags = 0

            ret = self._winmm.waveOutPrepareHeader(
                self._h_wave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
            )
            if ret != 0:
                return

            ret = self._winmm.waveOutWrite(
                self._h_wave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
            )
            if ret != 0:
                self._winmm.waveOutUnprepareHeader(
                    self._h_wave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
                )
                return

            self._buffers.append(buf)
            self._headers.append(hdr)

        self._cleanup()

    def _cleanup(self):
        """Remove completed buffers."""
        with self._lock:
            i = 0
            while i < len(self._headers):
                if self._headers[i].dwFlags & WHDR_DONE:
                    ret = self._winmm.waveOutUnprepareHeader(
                        self._h_wave,
                        ctypes.byref(self._headers[i]),
                        ctypes.sizeof(WAVEHDR),
                    )
                    if ret == 0:
                        self._headers.pop(i)
                        self._buffers.pop(i)
                        continue
                i += 1

    def close(self):
        self._winmm.waveOutReset(self._h_wave)
        for hdr in self._headers:
            self._winmm.waveOutUnprepareHeader(
                self._h_wave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
            )
        self._headers.clear()
        self._buffers.clear()
        if self._h_wave:
            self._winmm.waveOutClose(self._h_wave)
            self._h_wave = None


