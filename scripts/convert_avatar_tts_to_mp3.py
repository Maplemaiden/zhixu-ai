"""把 avatar_tts_v4 里伪 mp3（实际 WAV）转成真 MP3。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "backend" / "data" / "avatar_tts_v4"


def main() -> int:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    files = sorted(DIR.glob("*.mp3"))
    ok = fail = 0
    for p in files:
        raw = p.read_bytes()[:12]
        if not raw.startswith(b"RIFF"):
            print(f"skip already-mp3 {p.name}")
            ok += 1
            continue
        tmp = p.with_suffix(".tmp.mp3")
        cmd = [exe, "-y", "-i", str(p), "-codec:a", "libmp3lame", "-q:a", "2", str(tmp)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not tmp.is_file():
            fail += 1
            err = (r.stderr or "")[-200:]
            print(f"FAIL {p.name}: {err}")
            tmp.unlink(missing_ok=True)
            continue
        p.unlink()
        tmp.rename(p)
        head = p.read_bytes()[:3]
        print(f"ok {p.name} -> {p.stat().st_size} head={head!r}")
        ok += 1
    print(f"done ok={ok} fail={fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
