"""
Screen Recorder with Audio for Windows
Records screen video with system + microphone audio and saves to a chosen folder.
Built with PyQt5. Uses WASAPI loopback for system audio capture.
"""

import sys
import os
import threading
import time
import wave
import subprocess
import tempfile
import datetime

import cv2
import numpy as np
import mss
import imageio_ffmpeg

try:
    import sounddevice as sd
except ImportError:
    sd = None

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QComboBox, QCheckBox, QPushButton,
    QFileDialog, QMessageBox, QFrame, QSizePolicy, QProgressBar,
    QSystemTrayIcon, QMenu, QAction, QToolButton
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread, QSize
from PyQt5.QtGui import QFont, QIcon, QImage, QPixmap, QPainter, QPen, QColor, QPainterPath


# ── Dark Theme Stylesheet ──────────────────────────────────────────────────

STYLESHEET = """
QMainWindow {
    background-color: #1e1e2e;
}
QWidget {
    background-color: #1e1e2e;
    color: #cdd6f4;
    font-family: "Segoe UI";
    font-size: 10pt;
}
QLabel#title {
    font-size: 18pt;
    font-weight: bold;
    color: #cdd6f4;
}
QLabel#subtitle {
    font-size: 10pt;
    color: #a6adc8;
}
QLabel#timer {
    font-size: 32pt;
    font-weight: bold;
    font-family: "Consolas";
    color: #f38ba8;
}
QLabel#status {
    font-size: 9pt;
    color: #a6adc8;
}
QLabel#statusReady {
    font-size: 10pt;
    font-weight: bold;
    color: #a6e3a1;
}
QLabel#folderPath {
    font-size: 9pt;
    color: #a6adc8;
}
QComboBox {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 6px;
    padding: 6px 10px;
    color: #cdd6f4;
    min-height: 20px;
}
QComboBox:disabled {
    background-color: #1e1e2e;
    color: #585b70;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #cdd6f4;
    margin-right: 8px;
}
QComboBox QAbstractItemView {
    background-color: #313244;
    color: #cdd6f4;
    selection-background-color: #45475a;
    border: 1px solid #45475a;
}
QCheckBox {
    spacing: 8px;
    color: #cdd6f4;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 2px solid #45475a;
    background-color: #313244;
}
QCheckBox::indicator:checked {
    background-color: #a6e3a1;
    border-color: #a6e3a1;
}
QPushButton#recordBtn {
    background-color: #f38ba8;
    color: white;
    font-size: 12pt;
    font-weight: bold;
    border: none;
    border-radius: 8px;
    padding: 12px 32px;
    min-width: 120px;
}
QPushButton#recordBtn:hover {
    background-color: #e06090;
}
QPushButton#recordBtn:pressed {
    background-color: #d05080;
}
QPushButton#recordBtn:disabled {
    background-color: #45475a;
    color: #585b70;
}
QPushButton#stopBtn {
    background-color: #a6e3a1;
    color: #1e1e2e;
    font-size: 12pt;
    font-weight: bold;
    border: none;
    border-radius: 8px;
    padding: 12px 32px;
    min-width: 120px;
}
QPushButton#stopBtn:hover {
    background-color: #80c880;
}
QPushButton#pauseBtn {
    background-color: #fab387;
    color: #1e1e2e;
    font-size: 10pt;
    font-weight: bold;
    border: none;
    border-radius: 8px;
    padding: 10px 24px;
}
QPushButton#pauseBtn:hover {
    background-color: #e09060;
}
QPushButton#pauseBtn:disabled {
    background-color: #45475a;
    color: #585b70;
}
QPushButton#browseBtn {
    background-color: #45475a;
    color: #cdd6f4;
    border: none;
    border-radius: 6px;
    padding: 6px 16px;
    font-size: 9pt;
}
QPushButton#browseBtn:hover {
    background-color: #585b70;
}
QFrame#separator {
    background-color: #313244;
    max-height: 1px;
}
QProgressBar {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 6px;
    height: 18px;
    text-align: center;
    color: #1e1e2e;
    font-size: 8pt;
    font-weight: bold;
}
QProgressBar::chunk {
    background-color: #a6e3a1;
    border-radius: 5px;
}
QToolButton#expandBtn {
    background-color: #313244;
    color: #cdd6f4;
    border: 1px solid #45475a;
    border-radius: 4px;
    font-size: 12pt;
    font-weight: bold;
    padding: 4px;
}
QToolButton#expandBtn:hover {
    background-color: #45475a;
}
"""


def _create_app_icon():
    """Create a programmatic app icon (red record circle on dark background)."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor("#1e1e2e"))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    # Outer ring
    painter.setPen(QPen(QColor("#45475a"), 2))
    painter.setBrush(QColor("#313244"))
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 12, 12)

    # Red record circle
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#f38ba8"))
    painter.drawEllipse(16, 16, 32, 32)

    painter.end()
    return QIcon(pixmap)


def _create_recording_icon():
    """Create a tray icon variant that indicates active recording."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor("#1e1e2e"))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    # Outer ring — red border to signal recording
    painter.setPen(QPen(QColor("#f38ba8"), 3))
    painter.setBrush(QColor("#313244"))
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 12, 12)

    # Pulsing red filled circle
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#f38ba8"))
    painter.drawEllipse(14, 14, 36, 36)

    painter.end()
    return QIcon(pixmap)


# ── Screen Recorder Engine ─────────────────────────────────────────────────

class ScreenRecorder:
    def __init__(self):
        self.recording = False
        self.paused = False
        self.fps = 20
        self.sample_rate = 44100
        self.audio_channels = 2
        self.temp_dir = tempfile.mkdtemp()
        self.start_time = None
        self.pause_duration = 0
        self.pause_start = None
        self.record_audio = False
        self.record_system_audio = False
        self.frame_count = 0
        self._video_writer = None
        self._mic_audio_file = None
        self._sys_audio_file = None
        self._mic_lock = threading.Lock()
        self._sys_lock = threading.Lock()
        self._video_lock = threading.Lock()
        self._latest_frame = None
        self._frame_lock = threading.Lock()
        self._screen_thread = None
        self._audio_thread = None
        # Ring buffers for live waveform visualisation (last ~2048 samples, mono)
        self._mic_waveform = np.zeros(2048, dtype=np.float32)
        self._sys_waveform = np.zeros(2048, dtype=np.float32)
        self._waveform_lock = threading.Lock()
        # Audio status tracking — set by recording threads, read by GUI
        self._mic_active = False
        self._sys_active = False
        self._mic_error = ""
        self._sys_error = ""

    def get_monitors(self):
        with mss.mss() as sct:
            monitors = []
            for i, m in enumerate(sct.monitors):
                if i == 0:
                    label = f"All Screens ({m['width']}x{m['height']})"
                else:
                    label = f"Monitor {i} ({m['width']}x{m['height']})"
                monitors.append((i, label, m))
            return monitors

    def get_audio_devices(self):
        """List microphone input devices – WASAPI only to avoid duplicates
        and guarantee shared-mode access (works even when Zoom etc. hold the mic)."""
        try:
            import pyaudiowpatch as pyaudio
            p = pyaudio.PyAudio()

            # Get WASAPI host-api index
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            wasapi_idx = wasapi_info['index']

            input_devices = []
            for i in range(p.get_device_count()):
                dev = p.get_device_info_by_index(i)
                # Only WASAPI, real input channels, not a loopback device
                if (dev['hostApi'] == wasapi_idx
                        and dev['maxInputChannels'] > 0
                        and not dev.get('isLoopbackDevice', False)):
                    input_devices.append((i, dev['name'], dev['maxInputChannels']))
            p.terminate()
            return input_devices
        except ImportError:
            if sd is None:
                return []
            devices = sd.query_devices()
            input_devices = []
            for i, d in enumerate(devices):
                if d['max_input_channels'] > 0:
                    input_devices.append((i, d['name'], d['max_input_channels']))
            return input_devices

    def get_output_devices(self):
        """List speaker / output devices (WASAPI only).
        Each entry is (loopback_device_index, display_name, channels).
        The loopback_device_index is the WASAPI loopback counterpart used for
        capturing system audio from that specific output device."""
        try:
            import pyaudiowpatch as pyaudio
            p = pyaudio.PyAudio()

            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            wasapi_idx = wasapi_info['index']

            # Collect all WASAPI output devices
            output_devs = []
            for i in range(p.get_device_count()):
                dev = p.get_device_info_by_index(i)
                if (dev['hostApi'] == wasapi_idx
                        and dev['maxOutputChannels'] > 0
                        and not dev.get('isLoopbackDevice', False)):
                    output_devs.append(dev)

            # For each output device find its loopback counterpart
            loopback_map = {}
            for i in range(p.get_device_count()):
                dev = p.get_device_info_by_index(i)
                if dev.get('isLoopbackDevice', False):
                    loopback_map[dev['name']] = dev

            result = []
            for out_dev in output_devs:
                # PyAudioWPatch names loopback devices with the same prefix
                out_prefix = out_dev['name'].split(' (')[0]
                loopback = None
                for lb_name, lb_dev in loopback_map.items():
                    if lb_name.startswith(out_prefix):
                        loopback = lb_dev
                        break
                if loopback is not None:
                    result.append((
                        loopback['index'],
                        out_dev['name'],
                        min(int(loopback['maxInputChannels']), 2)
                    ))

            p.terminate()
            return result
        except ImportError:
            return []

    def get_latest_frame(self):
        with self._frame_lock:
            return self._latest_frame

    def get_mic_waveform(self):
        with self._waveform_lock:
            return self._mic_waveform.copy()

    def get_sys_waveform(self):
        with self._waveform_lock:
            return self._sys_waveform.copy()

    def get_combined_waveform(self):
        with self._waveform_lock:
            combined = self._mic_waveform + self._sys_waveform
            return np.clip(combined, -1.0, 1.0)

    def get_audio_status(self):
        """Return (mic_active, sys_active, mic_error, sys_error)."""
        return self._mic_active, self._sys_active, self._mic_error, self._sys_error

    def _record_screen(self, monitor_info):
        with mss.mss() as sct:
            first = np.array(sct.grab(monitor_info))[:, :, :3]
            h, w = first.shape[:2]

            temp_video = os.path.join(self.temp_dir, "temp_video.avi")
            fourcc = cv2.VideoWriter_fourcc(*'XVID')
            self._video_writer = cv2.VideoWriter(temp_video, fourcc, self.fps, (w, h))
            self._video_writer.write(first)
            self.frame_count = 1

            with self._frame_lock:
                self._latest_frame = first.copy()

            while self.recording:
                if self.paused:
                    time.sleep(0.05)
                    continue
                frame = np.array(sct.grab(monitor_info))[:, :, :3]
                with self._video_lock:
                    if self._video_writer is not None:
                        self._video_writer.write(frame)
                        self.frame_count += 1
                with self._frame_lock:
                    self._latest_frame = frame.copy()
                time.sleep(1.0 / self.fps)

            with self._video_lock:
                if self._video_writer is not None:
                    self._video_writer.release()
                    self._video_writer = None

    def _feed_waveform(self, buf, samples):
        """Push new samples into a ring buffer under the waveform lock."""
        n = len(samples)
        if n >= len(buf):
            buf[:] = samples[-len(buf):]
        else:
            buf[:-n] = buf[n:]
            buf[-n:] = samples

    def _record_all_audio(self, mic_device_index, record_mic, record_system, sys_loopback_index):
        """Record mic and/or system audio using a single PyAudioWPatch instance.

        mic_device_index  – WASAPI input device index for the microphone
        sys_loopback_index – WASAPI loopback device index for the chosen speaker
                             (None = auto-detect default speakers)
        """
        try:
            import pyaudiowpatch as pyaudio
        except ImportError:
            self._mic_error = "PyAudioWPatch not installed"
            self._sys_error = "PyAudioWPatch not installed"
            return

        temp_mic = os.path.join(self.temp_dir, "temp_mic.wav")
        temp_sys = os.path.join(self.temp_dir, "temp_sys.wav")
        streams = []

        try:
            p = pyaudio.PyAudio()

            # ── Microphone stream (WASAPI shared mode) ─────────────────
            if record_mic and mic_device_index is not None:
                try:
                    mic_info = p.get_device_info_by_index(mic_device_index)
                    mic_channels = min(int(mic_info["maxInputChannels"]), 2)
                    mic_rate = int(mic_info["defaultSampleRate"])

                    self._mic_audio_file = wave.open(temp_mic, 'wb')
                    self._mic_audio_file.setnchannels(mic_channels)
                    self._mic_audio_file.setsampwidth(2)
                    self._mic_audio_file.setframerate(mic_rate)

                    def mic_callback(in_data, frame_count, time_info, status):
                        if self.recording and not self.paused:
                            with self._mic_lock:
                                if self._mic_audio_file is not None:
                                    self._mic_audio_file.writeframes(in_data)
                            try:
                                samples = np.frombuffer(in_data, dtype=np.int16).astype(np.float32)
                                if mic_channels > 1:
                                    samples = samples[::mic_channels]
                                samples = samples / 32768.0
                                with self._waveform_lock:
                                    self._feed_waveform(self._mic_waveform, samples)
                            except Exception:
                                pass
                            self._mic_active = True
                        return (in_data, pyaudio.paContinue)

                    mic_stream = p.open(
                        format=pyaudio.paInt16,
                        channels=mic_channels,
                        rate=mic_rate,
                        input=True,
                        input_device_index=mic_device_index,
                        frames_per_buffer=1024,
                        stream_callback=mic_callback
                    )
                    mic_stream.start_stream()
                    streams.append(mic_stream)
                    self._mic_active = True
                    self._mic_error = ""
                except Exception as e:
                    self._mic_error = str(e)
                    self._mic_active = False
                    print(f"Mic audio error: {e}")

            # ── System audio (WASAPI loopback) stream ──────────────────
            if record_system:
                try:
                    loopback_device = None

                    # Use the user-selected speaker's loopback device
                    if sys_loopback_index is not None:
                        loopback_device = p.get_device_info_by_index(sys_loopback_index)

                    # Fallback: auto-detect default speakers loopback
                    if loopback_device is None:
                        wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
                        default_speakers = p.get_device_info_by_index(
                            wasapi_info["defaultOutputDevice"]
                        )

                        for i in range(p.get_device_count()):
                            dev = p.get_device_info_by_index(i)
                            if dev.get("isLoopbackDevice", False) and dev["name"].startswith(
                                default_speakers["name"].split(" (")[0]
                            ):
                                loopback_device = dev
                                break

                    if loopback_device is None:
                        for i in range(p.get_device_count()):
                            dev = p.get_device_info_by_index(i)
                            if dev.get("isLoopbackDevice", False):
                                loopback_device = dev
                                break

                    if loopback_device is None:
                        self._sys_error = "No WASAPI loopback device found"
                        print("No WASAPI loopback device found")
                    else:
                        sys_channels = min(int(loopback_device["maxInputChannels"]), 2)
                        sys_rate = int(loopback_device["defaultSampleRate"])

                        self._sys_audio_file = wave.open(temp_sys, 'wb')
                        self._sys_audio_file.setnchannels(sys_channels)
                        self._sys_audio_file.setsampwidth(2)
                        self._sys_audio_file.setframerate(sys_rate)

                        def sys_callback(in_data, frame_count, time_info, status):
                            if self.recording and not self.paused:
                                with self._sys_lock:
                                    if self._sys_audio_file is not None:
                                        self._sys_audio_file.writeframes(in_data)
                                try:
                                    samples = np.frombuffer(in_data, dtype=np.int16).astype(np.float32)
                                    if sys_channels > 1:
                                        samples = samples[::sys_channels]
                                    samples = samples / 32768.0
                                    with self._waveform_lock:
                                        self._feed_waveform(self._sys_waveform, samples)
                                except Exception:
                                    pass
                                self._sys_active = True
                            return (in_data, pyaudio.paContinue)

                        sys_stream = p.open(
                            format=pyaudio.paInt16,
                            channels=sys_channels,
                            rate=sys_rate,
                            input=True,
                            input_device_index=loopback_device["index"],
                            frames_per_buffer=1024,
                            stream_callback=sys_callback
                        )
                        sys_stream.start_stream()
                        streams.append(sys_stream)
                        self._sys_active = True
                        self._sys_error = ""
                except Exception as e:
                    self._sys_error = str(e)
                    self._sys_active = False
                    print(f"System audio error: {e}")

            # ── Wait until recording stops ─────────────────────────────
            while self.recording:
                time.sleep(0.1)

            # ── Cleanup streams ────────────────────────────────────────
            for s in streams:
                try:
                    s.stop_stream()
                    s.close()
                except Exception:
                    pass
            p.terminate()

        except Exception as e:
            print(f"Audio init error: {e}")
        finally:
            with self._mic_lock:
                if self._mic_audio_file is not None:
                    self._mic_audio_file.close()
                    self._mic_audio_file = None
            with self._sys_lock:
                if self._sys_audio_file is not None:
                    self._sys_audio_file.close()
                    self._sys_audio_file = None

    def start(self, monitor_index, audio_device_index, record_audio,
              record_system_audio, sys_loopback_index=None):
        self.recording = True
        self.paused = False
        self.frame_count = 0
        self.pause_duration = 0
        self.start_time = time.time()
        self.record_audio = record_audio
        self.record_system_audio = record_system_audio
        self._latest_frame = None
        self._mic_active = False
        self._sys_active = False
        self._mic_error = ""
        self._sys_error = ""
        with self._waveform_lock:
            self._mic_waveform[:] = 0
            self._sys_waveform[:] = 0

        # Fresh temp dir for each recording
        self.temp_dir = tempfile.mkdtemp()

        monitors = self.get_monitors()
        monitor_info = monitors[monitor_index][2]

        self._screen_thread = threading.Thread(
            target=self._record_screen, args=(monitor_info,), daemon=True
        )
        self._screen_thread.start()

        # Single audio thread handles both mic + system audio via one PortAudio instance
        if record_audio or record_system_audio:
            self._audio_thread = threading.Thread(
                target=self._record_all_audio,
                args=(audio_device_index, record_audio, record_system_audio,
                      sys_loopback_index),
                daemon=True
            )
            self._audio_thread.start()

    def pause(self):
        if not self.paused:
            self.paused = True
            self.pause_start = time.time()
        else:
            self.paused = False
            if self.pause_start:
                self.pause_duration += time.time() - self.pause_start
                self.pause_start = None

    def stop(self):
        self.recording = False
        # Wait for all recording threads to finish writing and release files
        for t in [self._screen_thread, self._audio_thread]:
            if t is not None and t.is_alive():
                t.join(timeout=10)
        self._screen_thread = None
        self._audio_thread = None

    def finalize(self, output_path, progress_callback=None):
        """Merge temp video + audio files into final MP4."""
        if self.frame_count == 0:
            return False

        temp_video = os.path.join(self.temp_dir, "temp_video.avi")
        temp_mic = os.path.join(self.temp_dir, "temp_mic.wav")
        temp_sys = os.path.join(self.temp_dir, "temp_sys.wav")
        temp_mixed = os.path.join(self.temp_dir, "temp_mixed.wav")

        has_mic = self.record_audio and os.path.exists(temp_mic) and os.path.getsize(temp_mic) > 44
        has_sys = self.record_system_audio and os.path.exists(temp_sys) and os.path.getsize(temp_sys) > 44

        ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
        duration = self.frame_count / self.fps if self.fps > 0 else 0

        # Mix audio tracks if both exist
        audio_file = None
        if has_mic and has_sys:
            mix_cmd = [
                ffmpeg_path, '-y',
                '-i', temp_mic, '-i', temp_sys,
                '-filter_complex', 'amix=inputs=2:duration=longest',
                '-ac', '2', '-ar', '44100',
                temp_mixed
            ]
            subprocess.run(mix_cmd, capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            if os.path.exists(temp_mixed) and os.path.getsize(temp_mixed) > 44:
                audio_file = temp_mixed
            else:
                audio_file = temp_sys  # fallback
        elif has_sys:
            audio_file = temp_sys
        elif has_mic:
            audio_file = temp_mic

        if audio_file:
            cmd = [
                ffmpeg_path, '-y', '-progress', 'pipe:1',
                '-i', temp_video, '-i', audio_file,
                '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                '-c:a', 'aac', '-b:a', '192k',
                '-shortest', output_path
            ]
        else:
            cmd = [
                ffmpeg_path, '-y', '-progress', 'pipe:1',
                '-i', temp_video,
                '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                output_path
            ]

        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        stderr_lines = []
        def _drain_stderr():
            for line in process.stderr:
                stderr_lines.append(line)
        stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
        stderr_thread.start()

        while True:
            line = process.stdout.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith("out_time_ms=") and duration > 0 and progress_callback:
                try:
                    time_us = int(line.split("=")[1])
                    time_s = time_us / 1_000_000
                    pct = min(int((time_s / duration) * 100), 99)
                    progress_callback(pct)
                except (ValueError, ZeroDivisionError):
                    pass
            elif line == "progress=end":
                if progress_callback:
                    progress_callback(100)

        process.wait()
        stderr_thread.join(timeout=5)
        if process.returncode != 0:
            stderr = "".join(stderr_lines)
            raise RuntimeError(f"FFmpeg error: {stderr}")

        # Cleanup temp files
        for f in [temp_video, temp_mic, temp_sys, temp_mixed]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except OSError:
                    pass

        return True

    def get_elapsed(self):
        if self.start_time is None:
            return 0
        elapsed = time.time() - self.start_time - self.pause_duration
        if self.paused and self.pause_start:
            elapsed -= (time.time() - self.pause_start)
        return max(0, elapsed)


# ── Save Worker Thread ────────────────────────────────────────────────────

class StopAndSaveWorker(QThread):
    """Stops the recorder and runs finalize in a QThread so signals work reliably."""
    progress = pyqtSignal(int)
    status_update = pyqtSignal(str)
    finished = pyqtSignal(bool, str)

    def __init__(self, recorder, save_folder):
        super().__init__()
        self.recorder = recorder
        self.save_folder = save_folder

    def run(self):
        try:
            self.status_update.emit("Stopping recording...")
            self.recorder.stop()

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"recording_{timestamp}.mp4"
            output_path = os.path.join(self.save_folder, filename)

            self.status_update.emit("Saving... 0%")
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            success = self.recorder.finalize(
                output_path,
                progress_callback=lambda pct: self._report_progress(pct)
            )
            if success:
                self.finished.emit(True, f"Saved: {filename}")
            else:
                self.finished.emit(False, "No frames captured")
        except Exception as e:
            self.finished.emit(False, f"Save failed: {e}")

    def _report_progress(self, pct):
        self.progress.emit(pct)
        self.status_update.emit(f"Saving... {pct}%")


# ── Audio Waveform Widget ────────────────────────────────────────────────

class AudioWaveformWidget(QWidget):
    """Draws a live audio waveform synthesizer effect from mic + system audio."""

    def __init__(self, recorder, parent=None):
        super().__init__(parent)
        self.recorder = recorder
        self.setFixedHeight(80)
        self.setMinimumWidth(200)
        self._timer = QTimer()
        self._timer.timeout.connect(self.update)
        self._mic_samples = np.zeros(2048, dtype=np.float32)
        self._sys_samples = np.zeros(2048, dtype=np.float32)
        self._show_mic = False
        self._show_sys = False

    def start(self, show_mic=False, show_sys=False):
        self._show_mic = show_mic
        self._show_sys = show_sys
        self.show()
        self._timer.start(40)  # ~25 fps

    def stop(self):
        self._timer.stop()
        self._mic_samples[:] = 0
        self._sys_samples[:] = 0
        self.update()
        self.hide()

    def _draw_waveform(self, painter, samples, w, top_y, height, color, glow_color, label):
        """Draw a single waveform path within a vertical band [top_y, top_y+height]."""
        n = len(samples)
        if n == 0 or w == 0:
            return

        mid_y = top_y + height / 2.0

        # Centre line
        pen_center = QPen(QColor("#313244"), 1)
        painter.setPen(pen_center)
        painter.drawLine(0, int(mid_y), w, int(mid_y))

        step = max(n // w, 1)
        display = samples[::step][:w]
        num_pts = len(display)
        if num_pts == 0:
            return

        half = height / 2.0 - 2  # 2px margin

        path = QPainterPath()
        for i in range(num_pts):
            x = i * (w / num_pts)
            y = mid_y - display[i] * half
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        # Glow
        glow_pen = QPen(glow_color, 4)
        glow_pen.setCapStyle(Qt.RoundCap)
        glow_pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(glow_pen)
        painter.drawPath(path)

        # Main line
        wave_pen = QPen(color, 1.5)
        wave_pen.setCapStyle(Qt.RoundCap)
        wave_pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(wave_pen)
        painter.drawPath(path)

        # Label
        label_pen = QPen(QColor(166, 173, 200, 180))
        painter.setPen(label_pen)
        painter.setFont(QFont("Segoe UI", 7))
        painter.drawText(6, int(top_y) + 12, label)

    def paintEvent(self, event):
        w = self.width()
        h = self.height()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#181825"))

        both_active = self._show_mic and self._show_sys

        if both_active:
            half_h = h / 2.0
            self._mic_samples = self.recorder.get_mic_waveform()
            self._sys_samples = self.recorder.get_sys_waveform()

            self._draw_waveform(painter, self._mic_samples, w, 0, half_h,
                                QColor("#a6e3a1"), QColor(166, 227, 161, 60), "MIC")
            # Divider
            painter.setPen(QPen(QColor("#45475a"), 1))
            painter.drawLine(0, int(half_h), w, int(half_h))
            self._draw_waveform(painter, self._sys_samples, w, half_h, half_h,
                                QColor("#89b4fa"), QColor(137, 180, 250, 60), "SYSTEM")

        elif self._show_mic:
            self._mic_samples = self.recorder.get_mic_waveform()
            self._draw_waveform(painter, self._mic_samples, w, 0, h,
                                QColor("#a6e3a1"), QColor(166, 227, 161, 60), "MIC")

        elif self._show_sys:
            self._sys_samples = self.recorder.get_sys_waveform()
            self._draw_waveform(painter, self._sys_samples, w, 0, h,
                                QColor("#89b4fa"), QColor(137, 180, 250, 60), "SYSTEM")

        painter.end()


# ── Audio Status Indicator ───────────────────────────────────────────────

class AudioStatusWidget(QWidget):
    """Small inline indicator showing which audio sources are active/failed."""

    def __init__(self, recorder, parent=None):
        super().__init__(parent)
        self.recorder = recorder
        self.setFixedHeight(20)
        self._timer = QTimer()
        self._timer.timeout.connect(self.update)
        self._show_mic = False
        self._show_sys = False

    def start(self, show_mic=False, show_sys=False):
        self._show_mic = show_mic
        self._show_sys = show_sys
        self.show()
        self._timer.start(1000)  # 1 fps is enough for status

    def stop(self):
        self._timer.stop()
        self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#1e1e2e"))

        mic_active, sys_active, mic_err, sys_err = self.recorder.get_audio_status()

        x = 4
        font = QFont("Segoe UI", 8)
        painter.setFont(font)

        if self._show_mic:
            # Dot
            if mic_active and not mic_err:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#a6e3a1"))
            elif mic_err:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#f38ba8"))
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#585b70"))
            painter.drawEllipse(x, 6, 8, 8)
            x += 12

            painter.setPen(QColor("#cdd6f4"))
            label = "MIC"
            if mic_err:
                label = f"MIC (failed)"
            painter.drawText(x, 15, label)
            x += painter.fontMetrics().horizontalAdvance(label) + 16

        if self._show_sys:
            if sys_active and not sys_err:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#89b4fa"))
            elif sys_err:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#f38ba8"))
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#585b70"))
            painter.drawEllipse(x, 6, 8, 8)
            x += 12

            painter.setPen(QColor("#cdd6f4"))
            label = "SYS"
            if sys_err:
                label = f"SYS (failed)"
            painter.drawText(x, 15, label)

        painter.end()


# ── Preview Panel (docked right side) ────────────────────────────────────

class PreviewPanel(QWidget):
    """Dockable preview panel with screen preview + waveform.

    The preview image stretches to fill the available height (matching the
    main window content area) and uses a 16:9 landscape aspect ratio.
    """

    # Desired landscape aspect ratio for the preview image
    ASPECT_W = 16
    ASPECT_H = 9

    def __init__(self, recorder, parent=None):
        super().__init__(parent)
        self.recorder = recorder

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Header
        header = QLabel("Recording Preview")
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("font-size: 10pt; font-weight: bold; color: #cdd6f4;")
        layout.addWidget(header)

        # Preview image — expands to fill available space
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.preview_label.setMinimumSize(160, 90)
        self.preview_label.setStyleSheet(
            "background-color: #181825; border: 1px solid #313244; border-radius: 4px;"
        )
        layout.addWidget(self.preview_label, 1)  # stretch factor 1 — takes all spare space

        # Audio status indicator
        self.audio_status = AudioStatusWidget(recorder)
        self.audio_status.setVisible(False)
        layout.addWidget(self.audio_status)

        # Waveform
        self.waveform_widget = AudioWaveformWidget(recorder)
        self.waveform_widget.setVisible(False)
        layout.addWidget(self.waveform_widget)

        # Placeholder when not recording
        self.placeholder = QLabel("Start recording to see preview")
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setStyleSheet("color: #585b70; font-size: 9pt;")
        layout.addWidget(self.placeholder)

        self._preview_timer = QTimer()
        self._preview_timer.timeout.connect(self._update_preview)

    def preferred_width_for_height(self, available_height):
        """Return the ideal panel width so the preview image is 16:9 landscape
        within the given total height (accounting for header, status, waveform, margins)."""
        # Estimate non-preview vertical space: header ~28, status 20, waveform 80,
        # spacing 6*4=24, margins 16  →  ~168 px of overhead
        overhead = 170
        img_h = max(available_height - overhead, 90)
        img_w = int(img_h * self.ASPECT_W / self.ASPECT_H)
        # Add panel margins (8+8) + a small buffer
        return img_w + 24

    def start_preview(self, show_mic=False, show_sys=False):
        """Start updating preview and waveform."""
        self.placeholder.hide()
        self._preview_timer.start(200)  # ~5 fps preview

        if show_mic or show_sys:
            self.waveform_widget.start(show_mic=show_mic, show_sys=show_sys)
            self.audio_status.start(show_mic=show_mic, show_sys=show_sys)

    def stop_preview(self):
        """Stop all timers and clear."""
        self._preview_timer.stop()
        self.waveform_widget.stop()
        self.audio_status.stop()
        self.preview_label.clear()
        self.placeholder.show()

    def _update_preview(self):
        frame = self.recorder.get_latest_frame()
        if frame is None:
            return

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]

        preview_w = self.preview_label.width()
        preview_h = self.preview_label.height()
        scale = min(preview_w / w, preview_h / h)
        new_w = max(int(w * scale), 1)
        new_h = max(int(h * scale), 1)
        resized = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_AREA)

        qimg = QImage(resized.data, new_w, new_h, new_w * 3, QImage.Format_RGB888)
        self.preview_label.setPixmap(QPixmap.fromImage(qimg))


# ── PyQt5 GUI ──────────────────────────────────────────────────────────────

class RecorderWindow(QMainWindow):

    # Layout constants
    CONTROLS_WIDTH = 460
    TOGGLE_WIDTH = 28
    WINDOW_HEIGHT = 620

    def __init__(self):
        super().__init__()
        self.recorder = ScreenRecorder()
        self.save_folder = os.path.join(os.path.expanduser("~"), "Videos")
        self.is_recording = False
        self._is_saving = False
        self._quit_requested = False
        self.audio_devices = []
        self._save_worker = None
        self._preview_expanded = False

        self.setWindowTitle("Screen Recorder")
        self.setStyleSheet(STYLESHEET)

        # App icon
        self._icon_default = _create_app_icon()
        self._icon_recording = _create_recording_icon()
        self.setWindowIcon(self._icon_default)

        self._build_ui()
        self._populate_devices()
        self._setup_tray()

        self.timer = QTimer()
        self.timer.timeout.connect(self._update_timer)

        # Set initial size (collapsed)
        self._update_window_size()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        # Top-level horizontal layout: controls | toggle | preview
        main_h_layout = QHBoxLayout(central)
        main_h_layout.setContentsMargins(0, 0, 0, 0)
        main_h_layout.setSpacing(0)

        # ── Left: Controls panel ──────────────────────────────────
        controls_widget = QWidget()
        controls_widget.setFixedWidth(self.CONTROLS_WIDTH)
        layout = QVBoxLayout(controls_widget)
        layout.setContentsMargins(28, 20, 28, 20)
        layout.setSpacing(6)

        # Title
        title = QLabel("Screen Recorder")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("Record your screen with audio")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        layout.addSpacing(8)

        # Timer
        self.timer_label = QLabel("00:00:00")
        self.timer_label.setObjectName("timer")
        self.timer_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.timer_label)

        layout.addSpacing(8)

        # Separator
        sep = QFrame()
        sep.setObjectName("separator")
        sep.setFrameShape(QFrame.HLine)
        layout.addWidget(sep)

        layout.addSpacing(8)

        # Settings grid
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Screen:"), 0, 0, Qt.AlignRight)
        self.monitor_combo = QComboBox()
        grid.addWidget(self.monitor_combo, 0, 1)

        # Microphone audio
        self.audio_check = QCheckBox("Record Microphone")
        self.audio_check.setChecked(True)
        self.audio_check.stateChanged.connect(self._toggle_audio)
        grid.addWidget(self.audio_check, 1, 0, 1, 2)

        grid.addWidget(QLabel("Microphone:"), 2, 0, Qt.AlignRight)
        self.audio_combo = QComboBox()
        grid.addWidget(self.audio_combo, 2, 1)

        # System audio
        self.sys_audio_check = QCheckBox("Record System Audio")
        self.sys_audio_check.setChecked(True)
        self.sys_audio_check.stateChanged.connect(self._toggle_sys_audio)
        grid.addWidget(self.sys_audio_check, 3, 0, 1, 2)

        grid.addWidget(QLabel("Speaker:"), 4, 0, Qt.AlignRight)
        self.speaker_combo = QComboBox()
        grid.addWidget(self.speaker_combo, 4, 1)

        grid.addWidget(QLabel("FPS:"), 5, 0, Qt.AlignRight)
        self.fps_combo = QComboBox()
        self.fps_combo.addItems(["10", "15", "20", "30"])
        self.fps_combo.setCurrentIndex(2)
        grid.addWidget(self.fps_combo, 5, 1)

        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        layout.addSpacing(6)

        # Save folder row
        folder_layout = QHBoxLayout()
        folder_layout.addWidget(QLabel("Save to:"))

        self.folder_label = QLabel(self.save_folder)
        self.folder_label.setObjectName("folderPath")
        self.folder_label.setWordWrap(True)
        self.folder_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        folder_layout.addWidget(self.folder_label, 1)

        browse_btn = QPushButton("Browse")
        browse_btn.setObjectName("browseBtn")
        browse_btn.clicked.connect(self._choose_folder)
        folder_layout.addWidget(browse_btn)

        layout.addLayout(folder_layout)

        layout.addSpacing(12)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)
        btn_layout.addStretch()

        self.record_btn = QPushButton("Record")
        self.record_btn.setObjectName("recordBtn")
        self.record_btn.clicked.connect(self._toggle_recording)
        btn_layout.addWidget(self.record_btn)

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setObjectName("pauseBtn")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self._toggle_pause)
        btn_layout.addWidget(self.pause_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        layout.addSpacing(8)

        # Status
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_label)

        # Progress bar (hidden by default)
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        layout.addStretch()

        main_h_layout.addWidget(controls_widget)

        # ── Middle: Toggle button (vertical strip) ────────────────
        toggle_widget = QWidget()
        toggle_widget.setFixedWidth(self.TOGGLE_WIDTH)
        toggle_layout = QVBoxLayout(toggle_widget)
        toggle_layout.setContentsMargins(2, 0, 2, 0)
        toggle_layout.setSpacing(0)

        # Vertical separator line
        sep_line = QFrame()
        sep_line.setFrameShape(QFrame.VLine)
        sep_line.setStyleSheet("color: #313244;")
        sep_line.setFixedWidth(1)

        toggle_layout.addStretch()

        self.expand_btn = QToolButton()
        self.expand_btn.setObjectName("expandBtn")
        self.expand_btn.setText("\u25B6")  # ▶ right arrow = expand
        self.expand_btn.setFixedSize(24, 60)
        self.expand_btn.setToolTip("Show/Hide Preview")
        self.expand_btn.clicked.connect(self._toggle_preview)
        toggle_layout.addWidget(self.expand_btn, 0, Qt.AlignCenter)

        toggle_layout.addStretch()

        main_h_layout.addWidget(toggle_widget)

        # ── Right: Preview panel ──────────────────────────────────
        self.preview_panel = PreviewPanel(self.recorder)
        self.preview_panel.setVisible(False)
        main_h_layout.addWidget(self.preview_panel)

    def _get_preview_width(self):
        """Calculate the preview panel width so it is 16:9 landscape that fills
        the full window height."""
        return self.preview_panel.preferred_width_for_height(self.WINDOW_HEIGHT)

    def _update_window_size(self):
        """Resize window based on preview visibility."""
        preview_w = self._get_preview_width()
        if self._preview_expanded:
            w = self.CONTROLS_WIDTH + self.TOGGLE_WIDTH + preview_w
            self.preview_panel.setFixedWidth(preview_w)
        else:
            w = self.CONTROLS_WIDTH + self.TOGGLE_WIDTH
        self.setFixedSize(w, self.WINDOW_HEIGHT)

    def _toggle_preview(self):
        """Expand or collapse the preview panel."""
        self._preview_expanded = not self._preview_expanded
        self.preview_panel.setVisible(self._preview_expanded)

        if self._preview_expanded:
            self.expand_btn.setText("\u25C0")  # ◀ left arrow = collapse
            self.expand_btn.setToolTip("Hide Preview")
        else:
            self.expand_btn.setText("\u25B6")  # ▶ right arrow = expand
            self.expand_btn.setToolTip("Show Preview")

        self._update_window_size()

    def _populate_devices(self):
        monitors = self.recorder.get_monitors()
        for _, label, _ in monitors:
            self.monitor_combo.addItem(label)
        if len(monitors) > 1:
            self.monitor_combo.setCurrentIndex(1)

        self.audio_devices = self.recorder.get_audio_devices()
        for _, name, _ in self.audio_devices:
            self.audio_combo.addItem(name)

        self.output_devices = self.recorder.get_output_devices()
        if self.output_devices:
            for _, name, _ in self.output_devices:
                self.speaker_combo.addItem(name)
        else:
            self.speaker_combo.addItem("Default Speakers (auto-detect)")

    def _setup_tray(self):
        """Create the system tray icon with a context menu."""
        self.tray_icon = QSystemTrayIcon(self._icon_default, self)
        self.tray_icon.setToolTip("Screen Recorder")

        tray_menu = QMenu()
        tray_menu.setStyleSheet("""
            QMenu {
                background-color: #313244;
                color: #cdd6f4;
                border: 1px solid #45475a;
                padding: 4px;
            }
            QMenu::item:selected {
                background-color: #45475a;
            }
        """)

        self._tray_show_action = QAction("Show", self)
        self._tray_show_action.triggered.connect(self._tray_show)
        tray_menu.addAction(self._tray_show_action)

        self._tray_record_action = QAction("Record", self)
        self._tray_record_action.triggered.connect(self._toggle_recording)
        tray_menu.addAction(self._tray_record_action)

        tray_menu.addSeparator()

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._tray_quit)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._tray_activated)
        self.tray_icon.show()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self._tray_show()

    def _tray_show(self):
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _tray_quit(self):
        if self._is_saving:
            QMessageBox.warning(
                self, "Saving in Progress",
                "Please wait until the recording finishes saving."
            )
            return
        if self.is_recording:
            self.recorder.recording = False
        self._quit_requested = True
        self.tray_icon.hide()
        QApplication.quit()

    def _update_tray_state(self):
        if self.is_recording:
            self.tray_icon.setIcon(self._icon_recording)
            self.tray_icon.setToolTip("Screen Recorder - Recording...")
            self._tray_record_action.setText("Stop")
        else:
            self.tray_icon.setIcon(self._icon_default)
            self.tray_icon.setToolTip("Screen Recorder")
            self._tray_record_action.setText("Record")

    def _toggle_audio(self, state):
        self.audio_combo.setEnabled(bool(state))

    def _toggle_sys_audio(self, state):
        self.speaker_combo.setEnabled(bool(state))

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose Save Folder", self.save_folder)
        if folder:
            self.save_folder = folder
            self.folder_label.setText(folder)

    def _toggle_recording(self):
        if not self.is_recording:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self):
        monitor_idx = self.monitor_combo.currentIndex()
        if monitor_idx < 0:
            QMessageBox.warning(self, "Warning", "Please select a screen.")
            return

        record_mic = self.audio_check.isChecked()
        audio_device = None
        if record_mic:
            audio_idx = self.audio_combo.currentIndex()
            if audio_idx < 0:
                QMessageBox.warning(self, "Warning", "Please select a microphone.")
                return
            audio_device = self.audio_devices[audio_idx][0]

        record_sys = self.sys_audio_check.isChecked()

        # Get selected speaker loopback device index
        sys_loopback = None
        if record_sys and self.output_devices:
            spk_idx = self.speaker_combo.currentIndex()
            if 0 <= spk_idx < len(self.output_devices):
                sys_loopback = self.output_devices[spk_idx][0]

        self.recorder.fps = int(self.fps_combo.currentText())
        self.is_recording = True

        # Update status
        self._set_status_style("status")
        self.status_label.setText("Recording...")

        # Switch to Stop button
        self.record_btn.setText("Stop")
        self.record_btn.setObjectName("stopBtn")
        self.record_btn.style().unpolish(self.record_btn)
        self.record_btn.style().polish(self.record_btn)

        self.pause_btn.setEnabled(True)
        self.monitor_combo.setEnabled(False)
        self.audio_combo.setEnabled(False)
        self.speaker_combo.setEnabled(False)
        self.sys_audio_check.setEnabled(False)
        self.audio_check.setEnabled(False)
        self.fps_combo.setEnabled(False)

        self.recorder.start(monitor_idx, audio_device, record_mic, record_sys,
                            sys_loopback_index=sys_loopback)
        self.timer.start(500)
        self._update_tray_state()

        # Auto-expand and start preview panel
        if not self._preview_expanded:
            self._toggle_preview()
        self.preview_panel.start_preview(show_mic=record_mic, show_sys=record_sys)

        # Check for mic errors after a short delay (give audio thread time to start)
        QTimer.singleShot(2000, self._check_audio_errors)

    def _check_audio_errors(self):
        """Show a warning if mic or system audio failed to start."""
        if not self.is_recording:
            return
        mic_active, sys_active, mic_err, sys_err = self.recorder.get_audio_status()
        errors = []
        if self.audio_check.isChecked() and mic_err:
            errors.append(f"Microphone: {mic_err}")
        if self.sys_audio_check.isChecked() and sys_err:
            errors.append(f"System Audio: {sys_err}")
        if errors:
            msg = "Some audio sources failed to start:\n\n" + "\n".join(errors)
            msg += "\n\nRecording will continue with available sources."
            if self.audio_check.isChecked() and mic_err:
                msg += ("\n\nTip: If another app (e.g. Zoom) has exclusive access "
                        "to the microphone, try selecting a different mic device, "
                        "or close and re-open the other app.")
            QMessageBox.warning(self, "Audio Warning", msg)

    def _stop_recording(self):
        self.status_label.setText("Stopping recording...")
        self._set_status_style("status")
        self.timer.stop()
        QApplication.processEvents()

        # Stop preview
        self.preview_panel.stop_preview()

        # Disable all controls during save
        self.record_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pause")
        self.is_recording = False
        self._is_saving = True

        # Show progress bar
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)

        # Single QThread handles both stop + save with proper signals
        self._save_worker = StopAndSaveWorker(self.recorder, self.save_folder)
        self._save_worker.progress.connect(self._on_progress)
        self._save_worker.status_update.connect(self._on_status_update)
        self._save_worker.finished.connect(self._on_save_done)
        self._save_worker.start()

    def _on_progress(self, pct):
        self.progress_bar.setValue(pct)

    def _on_status_update(self, text):
        self.status_label.setText(text)

    def _on_save_done(self, success, message):
        self._is_saving = False
        self.progress_bar.setVisible(False)
        self.timer_label.setText("00:00:00")

        if success:
            self.status_label.setText("Ready to Record")
            self._set_status_style("statusReady")
        else:
            self.status_label.setText(message)
            self._set_status_style("status")

        # Re-enable all controls
        self.record_btn.setText("Record")
        self.record_btn.setObjectName("recordBtn")
        self.record_btn.style().unpolish(self.record_btn)
        self.record_btn.style().polish(self.record_btn)
        self.record_btn.setEnabled(True)

        self.monitor_combo.setEnabled(True)
        self.audio_combo.setEnabled(self.audio_check.isChecked())
        self.speaker_combo.setEnabled(self.sys_audio_check.isChecked())
        self.audio_check.setEnabled(True)
        self.sys_audio_check.setEnabled(True)
        self.fps_combo.setEnabled(True)

        self._update_tray_state()

        if success:
            QMessageBox.information(self, "Saved", message)

        self._save_worker = None

    def _set_status_style(self, object_name):
        self.status_label.setObjectName(object_name)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _toggle_pause(self):
        self.recorder.pause()
        if self.recorder.paused:
            self.pause_btn.setText("Resume")
            self.status_label.setText("Paused")
        else:
            self.pause_btn.setText("Pause")
            self.status_label.setText("Recording...")

    def _update_timer(self):
        elapsed = self.recorder.get_elapsed()
        hrs = int(elapsed // 3600)
        mins = int((elapsed % 3600) // 60)
        secs = int(elapsed % 60)
        self.timer_label.setText(f"{hrs:02d}:{mins:02d}:{secs:02d}")

    def closeEvent(self, event):
        if self._is_saving:
            QMessageBox.warning(
                self, "Saving in Progress",
                "Please wait until the recording finishes saving."
            )
            event.ignore()
            return

        # If quit was requested from tray menu, actually close
        if self._quit_requested:
            if self.is_recording:
                self.recorder.recording = False
            event.accept()
            return

        # Otherwise minimize to system tray
        event.ignore()
        self.hide()
        self.tray_icon.showMessage(
            "Screen Recorder",
            "App minimized to tray. Right-click for options.",
            QSystemTrayIcon.Information,
            2000
        )


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    # Keep running when window is hidden to tray
    app.setQuitOnLastWindowClosed(False)
    window = RecorderWindow()
    app.setWindowIcon(window._icon_default)
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
