"""Test mic using different approaches for Intel SST driver."""
import time
import numpy as np
import subprocess
import os
import tempfile

# ── Test 1: ffmpeg direct mic capture ──
print("=" * 70)
print("Test 1: ffmpeg direct mic capture (dshow)")
print("=" * 70)
try:
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    # List DirectShow audio devices
    result = subprocess.run(
        [ffmpeg, '-list_devices', 'true', '-f', 'dshow', '-i', 'dummy'],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW
    )
    print("  DirectShow devices:")
    for line in result.stderr.splitlines():
        if 'audio' in line.lower() or 'microphone' in line.lower() or '"' in line:
            print(f"    {line.strip()}")

    # Try capture with dshow
    tmp = os.path.join(tempfile.gettempdir(), "test_mic.wav")
    print(f"\n  Attempting 2s capture to {tmp}...")
    proc = subprocess.run(
        [ffmpeg, '-y', '-f', 'dshow', '-i', 'audio=Microphone Array (2- Intel® Smart Sound Technology for Digital Microphones)',
         '-t', '2', '-ac', '1', '-ar', '44100', tmp],
        capture_output=True, text=True, timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW
    )
    if os.path.exists(tmp) and os.path.getsize(tmp) > 100:
        import wave
        wf = wave.open(tmp, 'rb')
        data = wf.readframes(wf.getnframes())
        wf.close()
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"  OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
    else:
        print(f"  Failed. stderr: {proc.stderr[-500:]}")
except Exception as e:
    print(f"  Error: {e}")

# ── Test 2: Try with the exact device name from dshow listing ──
print()
print("=" * 70)
print("Test 2: ffmpeg wasapi mic capture")
print("=" * 70)
try:
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    tmp2 = os.path.join(tempfile.gettempdir(), "test_mic2.wav")

    # Try wasapi source
    print("  Attempting 2s capture via wasapi...")
    proc = subprocess.run(
        [ffmpeg, '-y', '-f', 'wasapi', '-i', 'default',
         '-t', '2', '-ac', '1', '-ar', '44100', tmp2],
        capture_output=True, text=True, timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW
    )
    if os.path.exists(tmp2) and os.path.getsize(tmp2) > 100:
        import wave
        wf = wave.open(tmp2, 'rb')
        data = wf.readframes(wf.getnframes())
        wf.close()
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"  OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
    else:
        print(f"  Failed. stderr: {proc.stderr[-500:]}")
except Exception as e:
    print(f"  Error: {e}")

# ── Test 3: pyaudiowpatch with explicit WASAPI shared mode via struct ──
print()
print("=" * 70)
print("Test 3: pyaudiowpatch with stream_flags for WASAPI shared mode")
print("=" * 70)
try:
    import pyaudiowpatch as pyaudio
    import ctypes

    p = pyaudio.PyAudio()
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    mic_idx = wasapi_info['defaultInputDevice']
    dev = p.get_device_info_by_index(mic_idx)
    print(f"  Device: [{mic_idx}] {dev['name']}")

    channels = int(dev['maxInputChannels'])
    rate = int(dev['defaultSampleRate'])

    # Check if the device supports being opened in shared mode
    # by checking if there's an is_format_supported method
    print(f"  Checking format support...")
    try:
        supported = p.is_format_supported(
            rate, input_device=mic_idx, input_channels=channels,
            input_format=pyaudio.paInt16
        )
        print(f"  Format supported: {supported}")
    except Exception as e:
        print(f"  Format check failed: {e}")

    # Try with the exact native params from the device
    print(f"  Opening with native params: ch={channels}, rate={rate}")
    captured = []
    def cb(in_data, frame_count, time_info, status):
        captured.append(in_data)
        return (None, pyaudio.paContinue)

    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=mic_idx,
            frames_per_buffer=480,  # 10ms at 48kHz
            stream_callback=cb
        )
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured)
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"  OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"  FAILED: {e}")

    p.terminate()
except Exception as e:
    print(f"  Error: {e}")


# ── Test 4: standard pyaudio (not wpatch) ──
print()
print("=" * 70)
print("Test 4: Check if standard pyaudio is installed separately")
print("=" * 70)
try:
    # Check version info
    import pyaudiowpatch as pyaudio
    print(f"  pyaudiowpatch version: {pyaudio.__version__}")
    print(f"  PortAudio version: {pyaudio.get_portaudio_version_text()}")
except Exception as e:
    print(f"  Error: {e}")

print("\nDone.")
