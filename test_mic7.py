"""Test mic with raw waveIn Windows API (bypasses PortAudio entirely)."""
import ctypes
import ctypes.wintypes as wt
import time
import struct
import numpy as np

winmm = ctypes.windll.winmm

# --- Constants ---
WAVE_FORMAT_PCM = 1
CALLBACK_NULL = 0
WHDR_DONE = 0x00000001
WAVE_MAPPER = -1  # 0xFFFFFFFF

class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", ctypes.c_ushort),
        ("nChannels", ctypes.c_ushort),
        ("nSamplesPerSec", ctypes.c_uint),
        ("nAvgBytesPerSec", ctypes.c_uint),
        ("nBlockAlign", ctypes.c_ushort),
        ("wBitsPerSample", ctypes.c_ushort),
        ("cbSize", ctypes.c_ushort),
    ]

class WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.POINTER(ctypes.c_char)),
        ("dwBufferLength", ctypes.c_uint),
        ("dwBytesRecorded", ctypes.c_uint),
        ("dwUser", ctypes.POINTER(ctypes.c_uint)),
        ("dwFlags", ctypes.c_uint),
        ("dwLoops", ctypes.c_uint),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.POINTER(ctypes.c_uint)),
    ]

# --- Setup format ---
fmt = WAVEFORMATEX()
fmt.wFormatTag = WAVE_FORMAT_PCM
fmt.nChannels = 1
fmt.nSamplesPerSec = 44100
fmt.wBitsPerSample = 16
fmt.nBlockAlign = fmt.nChannels * fmt.wBitsPerSample // 8
fmt.nAvgBytesPerSec = fmt.nSamplesPerSec * fmt.nBlockAlign
fmt.cbSize = 0

# --- Open device ---
hwi = ctypes.c_void_p()

num_devs = winmm.waveInGetNumDevs()
print(f"Number of wave input devices: {num_devs}")

# Try each device
for dev_id in range(num_devs):
    caps_buf = ctypes.create_unicode_buffer(256)
    class WAVEINCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint),
            ("szPname", ctypes.c_wchar * 32),
            ("dwFormats", ctypes.c_uint),
            ("wChannels", ctypes.c_ushort),
            ("wReserved1", ctypes.c_ushort),
        ]
    caps = WAVEINCAPSW()
    winmm.waveInGetDevCapsW(dev_id, ctypes.byref(caps), ctypes.sizeof(caps))
    print(f"\nDevice {dev_id}: {caps.szPname}")
    print(f"  Channels: {caps.wChannels}, Formats: 0x{caps.dwFormats:08X}")

    ret = winmm.waveInOpen(ctypes.byref(hwi), dev_id, ctypes.byref(fmt), 0, 0, CALLBACK_NULL)
    print(f"  waveInOpen: ret={ret}")
    if ret != 0:
        err_buf = ctypes.create_unicode_buffer(256)
        winmm.waveInGetErrorTextW(ret, err_buf, 255)
        print(f"  Error: {err_buf.value}")
        continue

    # Prepare buffer
    buf_size = 44100 * 2 * 2  # 2 seconds of 16-bit mono
    audio_buf = ctypes.create_string_buffer(buf_size)

    hdr = WAVEHDR()
    hdr.lpData = ctypes.cast(audio_buf, ctypes.POINTER(ctypes.c_char))
    hdr.dwBufferLength = buf_size
    hdr.dwFlags = 0

    ret = winmm.waveInPrepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
    print(f"  waveInPrepareHeader: ret={ret}")

    ret = winmm.waveInAddBuffer(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
    print(f"  waveInAddBuffer: ret={ret}")

    ret = winmm.waveInStart(hwi)
    print(f"  waveInStart: ret={ret}")
    if ret != 0:
        err_buf = ctypes.create_unicode_buffer(256)
        winmm.waveInGetErrorTextW(ret, err_buf, 255)
        print(f"  Error: {err_buf.value}")
        winmm.waveInClose(hwi)
        continue

    print("  Recording 2 seconds...")
    time.sleep(2)

    winmm.waveInStop(hwi)
    winmm.waveInUnprepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
    winmm.waveInClose(hwi)

    recorded = hdr.dwBytesRecorded
    print(f"  Bytes recorded: {recorded}")

    if recorded > 0:
        raw = audio_buf.raw[:recorded]
        samples = np.frombuffer(raw, dtype=np.int16)
        print(f"  Samples: {len(samples)}, Peak: {np.max(np.abs(samples))}, RMS: {np.sqrt(np.mean(samples.astype(float)**2)):.1f}")
    else:
        print("  No audio data recorded!")

print("\nDone.")
