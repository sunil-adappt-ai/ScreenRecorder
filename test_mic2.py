"""Deeper diagnostic for WASAPI microphone capture."""
import time
import numpy as np

try:
    import pyaudiowpatch as pyaudio
except ImportError:
    print("ERROR: pyaudiowpatch is not installed")
    exit(1)

p = pyaudio.PyAudio()

# Find the WASAPI host API
wasapi_index = None
for i in range(p.get_host_api_count()):
    api = p.get_host_api_info_by_index(i)
    if "WASAPI" in api['name']:
        wasapi_index = i
        break

print(f"WASAPI Host API index: {wasapi_index}")
wasapi_info = p.get_host_api_info_by_index(wasapi_index)
print(f"  Default input device index: {wasapi_info['defaultInputDevice']}")
print(f"  Default output device index: {wasapi_info['defaultOutputDevice']}")

# List all WASAPI devices
print()
print("ALL WASAPI DEVICES:")
for i in range(p.get_device_count()):
    dev = p.get_device_info_by_index(i)
    if dev['hostApi'] == wasapi_index:
        print(f"  [{i}] {dev['name']}")
        print(f"      In: {dev['maxInputChannels']}, Out: {dev['maxOutputChannels']}")
        print(f"      Rate: {int(dev['defaultSampleRate'])}")
        print(f"      Loopback: {dev.get('isLoopbackDevice', False)}")
        print(f"      Low latency in: {dev['defaultLowInputLatency']}")
        print(f"      High latency in: {dev['defaultHighInputLatency']}")

# Try default input device from WASAPI
default_input_idx = wasapi_info['defaultInputDevice']
if default_input_idx >= 0:
    dev = p.get_device_info_by_index(default_input_idx)
    print(f"\nTesting WASAPI default input: [{default_input_idx}] {dev['name']}")

    channels = min(int(dev['maxInputChannels']), 2)
    rate = int(dev['defaultSampleRate'])
    print(f"  Channels: {channels}, Rate: {rate}")

    # Test 1: Standard open
    print("\n  Test 1: Standard p.open()...")
    captured = []
    def cb1(in_data, frame_count, time_info, status):
        captured.append(in_data)
        return (None, pyaudio.paContinue)

    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=default_input_idx,
            frames_per_buffer=1024,
            stream_callback=cb1
        )
        stream.start_stream()
        time.sleep(1.0)
        stream.stop_stream()
        stream.close()
        if captured:
            data = b''.join(captured)
            samples = np.frombuffer(data, dtype=np.int16)
            print(f"    OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
        else:
            print("    No data captured")
    except Exception as e:
        print(f"    FAILED: {e}")

    # Test 2: Blocking read (no callback)
    print("\n  Test 2: Blocking read (no callback)...")
    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=default_input_idx,
            frames_per_buffer=1024
        )
        frames = []
        for _ in range(int(rate / 1024)):
            data = stream.read(1024, exception_on_overflow=False)
            frames.append(data)
        stream.stop_stream()
        stream.close()
        if frames:
            all_data = b''.join(frames)
            samples = np.frombuffer(all_data, dtype=np.int16)
            print(f"    OK: {len(all_data)} bytes, peak={np.max(np.abs(samples))}")
        else:
            print("    No data captured")
    except Exception as e:
        print(f"    FAILED: {e}")

    # Test 3: Try with different sample rates
    for test_rate in [44100, 48000, 16000]:
        print(f"\n  Test 3: Callback at {test_rate}Hz...")
        captured3 = []
        def cb3(in_data, frame_count, time_info, status):
            captured3.append(in_data)
            return (None, pyaudio.paContinue)
        try:
            stream = p.open(
                format=pyaudio.paInt16,
                channels=channels,
                rate=test_rate,
                input=True,
                input_device_index=default_input_idx,
                frames_per_buffer=1024,
                stream_callback=cb3
            )
            stream.start_stream()
            time.sleep(1.0)
            stream.stop_stream()
            stream.close()
            if captured3:
                data = b''.join(captured3)
                samples = np.frombuffer(data, dtype=np.int16)
                print(f"    OK: {len(data)} bytes, peak={np.max(np.abs(samples))}")
            else:
                print("    No data captured")
        except Exception as e:
            print(f"    FAILED: {e}")
else:
    print("\nNo default WASAPI input device!")

    # Try opening mic via MME default
    print("\nTrying sounddevice as alternative...")
    try:
        import sounddevice as sd
        print(f"  Default input: {sd.default.device[0]}")
        print(f"  Devices: {sd.query_devices()}")

        captured_sd = []
        def sd_callback(indata, frames, time_info, status):
            captured_sd.append(indata.copy())

        with sd.InputStream(samplerate=44100, channels=1, callback=sd_callback,
                          blocksize=1024, dtype='int16'):
            time.sleep(1.0)

        if captured_sd:
            samples = np.concatenate(captured_sd).flatten()
            print(f"  sounddevice: {len(samples)} samples, peak={np.max(np.abs(samples))}")
    except Exception as e:
        print(f"  sounddevice failed: {e}")

p.terminate()
print("\nDone.")
