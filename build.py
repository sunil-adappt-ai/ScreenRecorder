"""
Build script to create the Screen Recorder .exe using PyInstaller.
Run: python build.py
"""

import subprocess
import sys
import os
import imageio_ffmpeg

# Get the bundled ffmpeg binary path to include it in the exe
ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
ffmpeg_dir = os.path.dirname(ffmpeg_exe)
ffmpeg_name = os.path.basename(ffmpeg_exe)

script_dir = os.path.dirname(os.path.abspath(__file__))

# Use dist2/build2 if dist is locked by another process
dist_dir = os.path.join(script_dir, "dist")
build_dir = os.path.join(script_dir, "build")
try:
    if os.path.exists(dist_dir):
        import shutil
        shutil.rmtree(dist_dir)
except (PermissionError, OSError):
    print("WARNING: 'dist' folder is locked. Using 'dist2' instead.")
    dist_dir = os.path.join(script_dir, "dist2")
    build_dir = os.path.join(script_dir, "build2")

print(f"FFmpeg binary: {ffmpeg_exe}")
print("Building .exe with PyInstaller...")

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm",
    "--onedir",
    "--windowed",
    "--name", "ScreenRecorder",
    "--distpath", dist_dir,
    "--workpath", build_dir,
    # Bundle the ffmpeg binary
    "--add-binary", f"{ffmpeg_exe};imageio_ffmpeg/binaries",
    # Hidden imports that PyInstaller may miss
    "--hidden-import", "sounddevice",
    "--hidden-import", "mss",
    "--hidden-import", "mss.windows",
    "--hidden-import", "numpy",
    "--hidden-import", "cv2",
    "--hidden-import", "imageio_ffmpeg",
    "--hidden-import", "cffi",
    "--hidden-import", "pycparser",
    "--hidden-import", "pyaudiowpatch",
    # Collect all sounddevice data files (portaudio DLLs)
    "--collect-all", "sounddevice",
    "--collect-all", "pyaudiowpatch",
    # Main script
    "screen_recorder.py",
]

result = subprocess.run(cmd, cwd=os.path.dirname(os.path.abspath(__file__)))

if result.returncode == 0:
    print("\n" + "=" * 60)
    print("BUILD SUCCESSFUL!")
    print("=" * 60)
    dist_path = os.path.join(dist_dir, "ScreenRecorder")
    print(f"\nYour .exe is at:\n  {dist_path}\\ScreenRecorder.exe")
    print("\nYou can distribute the entire 'ScreenRecorder' folder.")
else:
    print("\nBuild failed!")
    sys.exit(1)
