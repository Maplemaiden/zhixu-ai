"""本地静态托管 avatar_tts_v4，并用 ngrok 打出公网直链，重写 docs 清单。

用法：
  backend\\.venv\\Scripts\\python.exe -u scripts\\serve_avatar_tts_public.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIO_DIR = ROOT / "backend" / "data" / "avatar_tts_v4"
BATCH = ROOT / "scripts" / "batch_tts_v4.py"
PORT = 8765


def get_ngrok_https() -> str | None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=3) as r:
            data = json.loads(r.read().decode("utf-8"))
        for t in data.get("tunnels") or []:
            url = t.get("public_url") or ""
            if url.startswith("https://"):
                return url.rstrip("/")
    except Exception:
        return None
    return None


def main() -> int:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    # 确保静态服务在跑
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=2)
    except Exception:
        subprocess.Popen(
            [sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
            cwd=str(AUDIO_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.8)

    base = get_ngrok_https()
    if not base:
        log = AUDIO_DIR / "ngrok.log"
        err = AUDIO_DIR / "ngrok.err"
        subprocess.Popen(
            ["ngrok", "http", f"127.0.0.1:{PORT}", "--log=stdout"],
            stdout=log.open("w", encoding="utf-8"),
            stderr=err.open("w", encoding="utf-8"),
        )
        for _ in range(30):
            time.sleep(0.5)
            base = get_ngrok_https()
            if base:
                break
    if not base:
        print("未能拿到 ngrok https 地址，请确认已登录 ngrok", file=sys.stderr)
        return 1

    print(f"public base: {base}")
    r = subprocess.run(
        [sys.executable, "-u", str(BATCH), "--skip-upload", "--public-base", base],
        cwd=str(ROOT),
    )
    print(f"清单：docs/数字人短视频口播句-v4-音频直链.md")
    print("注意：关掉本机 http.server / ngrok 后直链失效。")
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
