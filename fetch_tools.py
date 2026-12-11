"""Copies FFmpeg and Deno into ./bin so they can be packed inside the .exe."""
import shutil
from pathlib import Path

import deno
from static_ffmpeg import run

target = Path(__file__).resolve().parent / "bin"
target.mkdir(exist_ok=True)
ffmpeg, ffprobe = run.get_or_fetch_platform_executables_else_raise()
for source in (ffmpeg, ffprobe, deno.find_deno_bin()):
    shutil.copy2(source, target / Path(source).name)
    print("Ready:", Path(source).name)
