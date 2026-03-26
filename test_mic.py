"""Diagnostic script to test microphone recording with pyaudiowpatch."""
import time
import numpy as np

try:
    import pyaudiowpatch as pyaudio
except ImportError:
    print("ERROR: pyaudiowpatch is not installed")
    exit(1)

p = pyaudio.PyAudio()

print("=" * 70)
print("HOST APIs:")
print("=" * 70)
for i in range(p.get_host_api_count()):
    api = p.get_host_api_info_by_index(i)
    print(f"  [{i}] {api['name']}  (devices: {api['deviceCount']})")

print()
print("=" * 70)
print("ALL INPUT DEVICES (non-loopback):")
print("=" * 70)
for i in range(p.get_device_count()):
    dev = p.get_device_info_by_index(i)
    if dev['maxInputChannels'] > 0 and not dev.get('isLoopbackDevice', False):
        api = p.get_host_api_info_by_index(dev['hostApi'])
        print(f"  [{i:>2}] {dev['name']}")
        print(f"        Host API: {api['name']}, Channels: {dev['maxInputChannels']}, "
              f"Rate: {int(dev['defaultSampleRate'])}")

print()
print("=" * 70)
print("TESTING MIC CAPTURE ON EACH DEVICE...")
print("=" * 70)

for i in range(p.get_device_count()):
    dev = p.get_device_info_by_index(i)
    if dev['maxInputChannels'] <= 0 or dev.get('isLoopbackDevice', False):
        continue

    api = p.get_host_api_info_by_index(dev['hostApi'])
    channels = min(int(dev['maxInputChannels']), 2)
    rate = int(dev['defaultSampleRate'])
    captured_bytes = []

    def callback(in_data, frame_count, time_info, status):
        captured_bytes.append(in_data)
        return (None, pyaudio.paContinue)

    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=i,
            frames_per_buffer=1024,
            stream_callback=callback
        )
        stream.start_stream()
        time.sleep(1.0)  # capture 1 second
        stream.stop_stream()
        stream.close()

        if captured_bytes:
            all_data = b''.join(captured_bytes)
            samples = np.frombuffer(all_data, dtype=np.int16)
            peak = np.max(np.abs(samples))
            rms = np.sqrt(np.mean(samples.astype(np.float64) ** 2))
            print(f"  [{i:>2}] {dev['name']} ({api['name']})")
            print(f"        Captured {len(all_data)} bytes, Peak: {peak}, RMS: {rms:.1f}"
                  f"  {'<-- HAS SIGNAL' if peak > 100 else '(silence)'}")
        else:
            print(f"  [{i:>2}] {dev['name']} ({api['name']})")
            print(f"        No data captured!")

    except Exception as e:
        print(f"  [{i:>2}] {dev['name']} ({api['name']})")
        print(f"        FAILED: {e}")

p.terminate()
print()
print("Done.")
