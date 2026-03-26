"""Test ffmpeg dshow with alternative device name, and try pyaudio defaults."""
import time
import os
import tempfile
import subprocess
import numpy as np
import wave

import imageio_ffmpeg
ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

# ── Test 1: List dshow audio devices with full encoding ──
print("=" * 70)
print("Test 1: Get dshow device name via alternative name")
print("=" * 70)

result = subprocess.run(
    [ffmpeg, '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
    capture_output=True, text=True, encoding='utf-8', errors='replace',
    creationflags=subprocess.CREATE_NO_WINDOW
)

# Extract audio device names
lines = result.stderr.splitlines()
audio_devices = []
in_audio = False
for line in lines:
    if '"' in line and '(audio)' in line:
        name = line.split('"')[1]
        audio_devices.append(name)
        print(f"  Audio device: '{name}'")
    if 'Alternative name' in line and audio_devices:
        alt = line.split('"')[1] if '"' in line else line.strip()
        audio_devices[-1] = (audio_devices[-1], alt)
        print(f"  Alternative:  '{alt}'")

# ── Test 2: Capture using friendly name ──
for dev_info in audio_devices:
    if isinstance(dev_info, tuple):
        friendly, alt = dev_info
    else:
        friendly, alt = dev_info, None

    print(f"\n  Trying friendly name: '{friendly}'...")
    tmp = os.path.join(tempfile.gettempdir(), "test_dshow.wav")
    proc = subprocess.run(
        [ffmpeg, '-y', '-f', 'dshow', '-i', f'audio={friendly}',
         '-t', '2', '-ac', '1', '-ar', '44100', tmp],
        capture_output=True, text=True, timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW
    )
    if os.path.exists(tmp) and os.path.getsize(tmp) > 100:
        wf = wave.open(tmp, 'rb')
        data = wf.readframes(wf.getnframes())
        wf.close()
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"    OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
    else:
        print(f"    Failed: {proc.stderr[-200:]}")

    if alt:
        print(f"  Trying alternative name: '{alt}'...")
        tmp2 = os.path.join(tempfile.gettempdir(), "test_dshow2.wav")
        proc = subprocess.run(
            [ffmpeg, '-y', '-f', 'dshow', '-i', f'audio={alt}',
             '-t', '2', '-ac', '1', '-ar', '44100', tmp2],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        if os.path.exists(tmp2) and os.path.getsize(tmp2) > 100:
            wf = wave.open(tmp2, 'rb')
            data = wf.readframes(wf.getnframes())
            wf.close()
            samples = np.frombuffer(data, dtype=np.int16)
            print(f"    OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
        else:
            print(f"    Failed: {proc.stderr[-200:]}")

# ── Test 3: pyaudiowpatch global default (not WASAPI-specific) ──
print()
print("=" * 70)
print("Test 3: pyaudiowpatch global default input device")
print("=" * 70)
try:
    import pyaudiowpatch as pyaudio
    p = pyaudio.PyAudio()

    default_dev = p.get_default_input_device_info()
    print(f"  Global default input: [{default_dev['index']}] {default_dev['name']}")
    print(f"  Host API: {p.get_host_api_info_by_index(default_dev['hostApi'])['name']}")
    print(f"  Channels: {default_dev['maxInputChannels']}, Rate: {int(default_dev['defaultSampleRate'])}")

    captured = []
    def cb(in_data, frame_count, time_info, status):
        captured.append(in_data)
        return (None, pyaudio.paContinue)

    idx = default_dev['index']
    ch = min(int(default_dev['maxInputChannels']), 2)
    rate = int(default_dev['defaultSampleRate'])

    try:
        stream = p.open(format=pyaudio.paInt16, channels=ch, rate=rate,
                       input=True, input_device_index=idx,
                       frames_per_buffer=1024, stream_callback=cb)
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured)
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"  OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"  FAILED: {e}")

    # Also try without specifying device (use default)
    print("\n  Trying without input_device_index (pyaudio default)...")
    captured2 = []
    def cb2(in_data, frame_count, time_info, status):
        captured2.append(in_data)
        return (None, pyaudio.paContinue)

    try:
        stream = p.open(format=pyaudio.paInt16, channels=1, rate=44100,
                       input=True,
                       frames_per_buffer=1024, stream_callback=cb2)
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured2)
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"  OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"  FAILED: {e}")

    p.terminate()
except Exception as e:
    print(f"  Error: {e}")

print("\nDone.")
