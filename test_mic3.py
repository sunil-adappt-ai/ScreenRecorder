"""Test WASAPI-specific open and sounddevice fallback."""
import time
import struct
import numpy as np

# ── Test 1: pyaudiowpatch with WASAPI stream flags ──
print("=" * 70)
print("Test 1: pyaudiowpatch WASAPI with stream_flags")
print("=" * 70)
try:
    import pyaudiowpatch as pyaudio

    p = pyaudio.PyAudio()
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    mic_idx = wasapi_info['defaultInputDevice']
    dev = p.get_device_info_by_index(mic_idx)
    print(f"Device: [{mic_idx}] {dev['name']}")
    print(f"Channels: {dev['maxInputChannels']}, Rate: {int(dev['defaultSampleRate'])}")

    channels = min(int(dev['maxInputChannels']), 2)
    rate = int(dev['defaultSampleRate'])

    # Try with explicit WASAPI flags
    captured = []
    def cb(in_data, frame_count, time_info, status):
        captured.append(in_data)
        return (None, pyaudio.paContinue)

    # Check if stream_flags attribute exists
    print(f"\n  paWinWasapiExclusive exists: {hasattr(pyaudio, 'paWinWasapiExclusive')}")
    print(f"  paWinWasapiShared exists: {hasattr(pyaudio, 'paWinWasapiShared')}")
    print(f"  Available pyaudio attrs with 'wasapi' (case-insensitive):")
    for attr in dir(pyaudio):
        if 'wasapi' in attr.lower() or 'win' in attr.lower():
            print(f"    {attr} = {getattr(pyaudio, attr, '?')}")

    # Attempt A: open without explicit host API params
    print("\n  Attempt A: p.open with just device index...")
    try:
        stream = p.open(format=pyaudio.paInt16, channels=channels, rate=rate,
                       input=True, input_device_index=mic_idx,
                       frames_per_buffer=1024, stream_callback=cb)
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured)
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"    OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"    FAILED: {e}")

    # Attempt B: open with channel_map or alternate params
    print("\n  Attempt B: p.open with 1 channel...")
    captured2 = []
    def cb2(in_data, frame_count, time_info, status):
        captured2.append(in_data)
        return (None, pyaudio.paContinue)
    try:
        stream = p.open(format=pyaudio.paInt16, channels=1, rate=rate,
                       input=True, input_device_index=mic_idx,
                       frames_per_buffer=512, stream_callback=cb2)
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured2)
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"    OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"    FAILED: {e}")

    # Attempt C: Use paFloat32 format
    print("\n  Attempt C: p.open with paFloat32...")
    captured3 = []
    def cb3(in_data, frame_count, time_info, status):
        captured3.append(in_data)
        return (None, pyaudio.paContinue)
    try:
        stream = p.open(format=pyaudio.paFloat32, channels=channels, rate=rate,
                       input=True, input_device_index=mic_idx,
                       frames_per_buffer=1024, stream_callback=cb3)
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured3)
        samples = np.frombuffer(data, dtype=np.float32)
        print(f"    OK: {len(data)} bytes, peak={np.max(np.abs(samples)):.6f}")
    except Exception as e:
        print(f"    FAILED: {e}")

    # Attempt D: Use MME device index 1 through pyaudiowpatch
    print("\n  Attempt D: MME device (index 1) through pyaudiowpatch...")
    captured4 = []
    def cb4(in_data, frame_count, time_info, status):
        captured4.append(in_data)
        return (None, pyaudio.paContinue)
    try:
        mme_dev = p.get_device_info_by_index(1)
        print(f"    Device: {mme_dev['name']}, rate={int(mme_dev['defaultSampleRate'])}")
        stream = p.open(format=pyaudio.paInt16,
                       channels=min(int(mme_dev['maxInputChannels']), 2),
                       rate=int(mme_dev['defaultSampleRate']),
                       input=True, input_device_index=1,
                       frames_per_buffer=1024, stream_callback=cb4)
        stream.start_stream()
        time.sleep(1)
        stream.stop_stream()
        stream.close()
        data = b''.join(captured4)
        samples = np.frombuffer(data, dtype=np.int16)
        print(f"    OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"    FAILED: {e}")

    p.terminate()

except Exception as e:
    print(f"  pyaudiowpatch test failed: {e}")

# ── Test 2: sounddevice ──
print()
print("=" * 70)
print("Test 2: sounddevice (PortAudio)")
print("=" * 70)
try:
    import sounddevice as sd

    print(f"  Default input device: {sd.default.device}")
    default_input = sd.query_devices(kind='input')
    print(f"  Device info: {default_input['name']}, "
          f"ch={default_input['max_input_channels']}, "
          f"rate={int(default_input['default_samplerate'])}")

    captured_sd = []
    def sd_cb(indata, frames, time_info, status):
        if status:
            print(f"    status: {status}")
        captured_sd.append(indata.copy())

    rate = int(default_input['default_samplerate'])
    with sd.InputStream(samplerate=rate, channels=1, callback=sd_cb,
                       blocksize=1024, dtype='int16'):
        time.sleep(1.0)

    if captured_sd:
        samples = np.concatenate(captured_sd).flatten()
        print(f"  OK: {len(samples)} samples, peak={np.max(np.abs(samples))}")
    else:
        print("  No data captured")
except Exception as e:
    print(f"  sounddevice failed: {e}")

print("\nDone.")
