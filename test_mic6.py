"""Test ffmpeg dshow with numeric audio device index and various workarounds."""
import time
import os
import tempfile
import subprocess
import numpy as np
import wave

import imageio_ffmpeg
ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

tmp_dir = tempfile.gettempdir()

# ── Test 1: dshow with audio_device_number ──
print("=" * 70)
print("Test 1: ffmpeg dshow with audio_device_number")
print("=" * 70)
for idx in range(3):
    tmp = os.path.join(tmp_dir, f"test_dshow_num_{idx}.wav")
    print(f"\n  audio_device_number={idx}...")
    proc = subprocess.run(
        [ffmpeg, '-y', '-f', 'dshow',
         '-audio_device_number', str(idx),
         '-i', 'audio=dummy',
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
        last_lines = proc.stderr.strip().splitlines()[-3:]
        print(f"    Failed: {' | '.join(l.strip() for l in last_lines)}")

# ── Test 2: dshow with video=dummy workaround ──
print()
print("=" * 70)
print("Test 2: dshow with explicit device path from registry")
print("=" * 70)

# Use PowerShell to get the actual device endpoint
result = subprocess.run(
    ['powershell', '-Command',
     r"Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture\*\Properties' "
     r"-ErrorAction SilentlyContinue | Select-Object PSPath"],
    capture_output=True, text=True,
    creationflags=subprocess.CREATE_NO_WINDOW
)
print(f"  Registry result: {result.stdout[:300]}")

# ── Test 3: Use Windows.Media.Capture via ffmpeg ──
print()
print("=" * 70)
print("Test 3: ffmpeg with direct device open via openal")
print("=" * 70)
# Check available input formats
result = subprocess.run(
    [ffmpeg, '-hide_banner', '-devices'],
    capture_output=True, text=True,
    creationflags=subprocess.CREATE_NO_WINDOW
)
print("  Available devices:")
for line in result.stdout.splitlines() + result.stderr.splitlines():
    if line.strip() and ('D ' in line or 'demux' in line.lower() or 'audio' in line.lower()):
        print(f"    {line.strip()}")

# ── Test 4: Try waveaudio format ──
print()
print("=" * 70)
print("Test 4: ffmpeg lavfi sine test (verify ffmpeg audio output works)")
print("=" * 70)
tmp_sine = os.path.join(tmp_dir, "test_sine.wav")
proc = subprocess.run(
    [ffmpeg, '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=1',
     '-ac', '1', '-ar', '44100', tmp_sine],
    capture_output=True, text=True, timeout=10,
    creationflags=subprocess.CREATE_NO_WINDOW
)
if os.path.exists(tmp_sine) and os.path.getsize(tmp_sine) > 100:
    wf = wave.open(tmp_sine, 'rb')
    data = wf.readframes(wf.getnframes())
    wf.close()
    samples = np.frombuffer(data, dtype=np.int16)
    print(f"  Sine wave OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
else:
    print(f"  Failed: {proc.stderr[-200:]}")

# ── Test 5: Use the Windows built-in SoundRecorder as a test ──
print()
print("=" * 70)
print("Test 5: Python winsound and mciSendString (lowest level Windows API)")
print("=" * 70)
try:
    import ctypes
    winmm = ctypes.windll.winmm

    # Check number of wave input devices
    num_devs = winmm.waveInGetNumDevs()
    print(f"  waveInGetNumDevs: {num_devs}")

    # Get capabilities of each device
    class WAVEINCAPS(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint),
            ("szPname", ctypes.c_wchar * 32),
            ("dwFormats", ctypes.c_uint),
            ("wChannels", ctypes.c_ushort),
            ("wReserved1", ctypes.c_ushort),
        ]

    for i in range(num_devs):
        caps = WAVEINCAPS()
        ret = winmm.waveInGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps))
        if ret == 0:
            print(f"  [{i}] {caps.szPname}, channels={caps.wChannels}, formats=0x{caps.dwFormats:08X}")
        else:
            print(f"  [{i}] Error: {ret}")

    # Try to open device 0 via mciSendString
    mci = winmm.mciSendStringW
    buf = ctypes.create_unicode_buffer(256)

    tmp_mci = os.path.join(tmp_dir, "test_mci.wav")
    if os.path.exists(tmp_mci):
        os.remove(tmp_mci)

    ret = mci(f'open new type waveaudio alias mic_test', buf, 255, 0)
    print(f"\n  MCI open: ret={ret}, buf='{buf.value}'")

    ret = mci(f'set mic_test channels 1 samplespersec 44100 bytespersec 88200 alignment 2 bitspersample 16', buf, 255, 0)
    print(f"  MCI set: ret={ret}")

    ret = mci('record mic_test', buf, 255, 0)
    print(f"  MCI record: ret={ret}")

    time.sleep(2)

    ret = mci('stop mic_test', buf, 255, 0)
    print(f"  MCI stop: ret={ret}")

    ret = mci(f'save mic_test "{tmp_mci}"', buf, 255, 0)
    print(f"  MCI save: ret={ret}")

    ret = mci('close mic_test', buf, 255, 0)
    print(f"  MCI close: ret={ret}")

    if os.path.exists(tmp_mci) and os.path.getsize(tmp_mci) > 100:
        wf = wave.open(tmp_mci, 'rb')
        data = wf.readframes(wf.getnframes())
        wf.close()
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"  MCI capture OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
    else:
        print(f"  MCI capture failed, file size: {os.path.getsize(tmp_mci) if os.path.exists(tmp_mci) else 'N/A'}")

except Exception as e:
    print(f"  Error: {e}")

print("\nDone.")
