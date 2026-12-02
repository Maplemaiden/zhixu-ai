"""用 Q 版形象批量合成 v4 口播短片（跳过 X）。

依赖：
- ngrok 公网根（默认读 manifest 或 --public-base）
- 环境变量 BAIDU_DH_AUTH = Authorization 整串
- 本地 mp3 在 backend/data/avatar_tts_v4/

用法：
  set BAIDU_DH_AUTH=i-...
  backend\\.venv\\Scripts\\python.exe -u scripts\\batch_baidu_dh_v4.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "backend" / "data" / "avatar_tts_v4" / "manifest.json"
OUT_DIR = ROOT / "backend" / "data" / "avatar_videos_v4"
OUT_DIR.mkdir(parents=True, exist_ok=True)
PROGRESS = OUT_DIR / "batch_progress.json"

FIGURE_ID = 4015264  # Q 版
SUBMIT_URL = "https://open.xiling.baidu.com/api/digitalhuman/open/v1/video/submit"
TASK_URL = "https://open.xiling.baidu.com/api/digitalhuman/open/v1/video/task"
# 该形象底板约 1176x1764
VIDEO_W, VIDEO_H = 1080, 1764


def load_items() -> list[dict]:
    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return [r for r in rows if not str(r.get("id", "")).startswith("X")]


def load_progress() -> dict:
    if PROGRESS.is_file():
        return json.loads(PROGRESS.read_text(encoding="utf-8"))
    return {}


def save_progress(p: dict) -> None:
    PROGRESS.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")


def submit(client: httpx.Client, auth: str, audio_url: str) -> str:
    body = {
        "figureId": FIGURE_ID,
        "driveType": "VOICE",
        "inputAudioUrl": audio_url,
        "videoParams": {"width": VIDEO_W, "height": VIDEO_H, "transparent": True},
        "dhParams": {
            "positionV2": {
                "location": {"top": 72, "left": 0, "width": VIDEO_W, "height": 1620}
            }
        },
    }
    res = client.post(
        SUBMIT_URL,
        headers={"Authorization": auth, "content-type": "application/json"},
        json=body,
        timeout=60.0,
    )
    data = res.json() if res.content else {}
    if not data.get("success"):
        raise RuntimeError(f"submit fail: {data}")
    task_id = (data.get("result") or {}).get("taskId")
    if not task_id:
        raise RuntimeError(f"no taskId: {data}")
    return task_id


def poll(client: httpx.Client, auth: str, task_id: str, timeout_s: int = 300) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        res = client.get(
            TASK_URL,
            params={"taskId": task_id},
            headers={"Authorization": auth},
            timeout=30.0,
        )
        data = res.json() if res.content else {}
        result = data.get("result") or {}
        status = result.get("status") or ""
        if status in ("SUCCESS", "FAILED"):
            return result
        time.sleep(4)
    raise TimeoutError(f"poll timeout {task_id}")


def download(client: httpx.Client, url: str, dest: Path) -> None:
    with client.stream("GET", url, timeout=180.0, follow_redirects=True) as res:
        res.raise_for_status()
        with dest.open("wb") as f:
            for chunk in res.iter_bytes():
                f.write(chunk)


def preserve_alpha(src: Path, dst: Path) -> None:
    """用 libvpx 解码保留 alpha，清掉透明区绿底，输出 VP9+音频。"""
    import imageio_ffmpeg

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    vf = (
        "format=rgba,"
        "geq=r='if(lt(alpha(X,Y)\\,20)\\,0\\,r(X,Y))':"
        "g='if(lt(alpha(X,Y)\\,20)\\,0\\,g(X,Y))':"
        "b='if(lt(alpha(X,Y)\\,20)\\,0\\,b(X,Y))':"
        "a='alpha(X,Y)',"
        "format=yuva420p"
    )
    cmd = [
        exe,
        "-y",
        "-c:v",
        "libvpx",
        "-i",
        str(src),
        "-vf",
        vf,
        "-c:v",
        "libvpx-vp9",
        "-pix_fmt",
        "yuva420p",
        "-b:v",
        "0",
        "-crf",
        "32",
        "-row-mt",
        "1",
        "-auto-alt-ref",
        "0",
        "-c:a",
        "libopus",
        "-b:a",
        "96k",
        str(dst),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not dst.is_file():
        raise RuntimeError((r.stderr or "")[-400:])


def main() -> int:
    auth = (os.environ.get("BAIDU_DH_AUTH") or "").strip()
    if not auth:
        print("请先设置环境变量 BAIDU_DH_AUTH", file=sys.stderr)
        return 2

    public_base = ""
    for a in sys.argv[1:]:
        if a.startswith("--public-base="):
            public_base = a.split("=", 1)[1].rstrip("/")

    items = load_items()
    progress = load_progress()
    ok = fail = skip = 0

    with httpx.Client(timeout=120.0) as client:
        for i, item in enumerate(items, 1):
            cid = item["id"]
            final = OUT_DIR / f"{cid}.webm"
            raw = OUT_DIR / f"{cid}.raw.webm"
            print(f"[{i}/{len(items)}] {cid} …", flush=True)

            force = "--force" in sys.argv
            if (not force) and final.is_file() and final.stat().st_size > 20_000:
                print(f"  skip exists {final.name}", flush=True)
                progress.setdefault(cid, {})["ok"] = True
                progress[cid]["local"] = str(final.relative_to(ROOT)).replace("\\", "/")
                save_progress(progress)
                skip += 1
                continue

            audio_url = item.get("public_url") or ""
            if public_base:
                audio_url = f"{public_base}/{cid}.mp3"
            if not audio_url:
                print("  ERROR: no public_url", flush=True)
                fail += 1
                progress[cid] = {"ok": False, "error": "no public_url"}
                save_progress(progress)
                continue

            try:
                # 探活音频
                head = client.head(audio_url, follow_redirects=True, timeout=15.0)
                if head.status_code >= 400:
                    # 有的隧道对 HEAD 不友好，改 GET 前几字节
                    g = client.get(audio_url, headers={"Range": "bytes=0-16"}, timeout=15.0)
                    if g.status_code >= 400:
                        raise RuntimeError(f"audio unreachable HTTP {g.status_code}")

                task_id = submit(client, auth, audio_url)
                print(f"  task={task_id}", flush=True)
                result = poll(client, auth, task_id)
                if result.get("status") != "SUCCESS":
                    raise RuntimeError(f"failed: {result}")
                video_url = result.get("videoUrl") or ""
                if not video_url:
                    raise RuntimeError(f"no videoUrl: {result}")
                download(client, video_url, raw)
                print(f"  downloaded raw {raw.stat().st_size}", flush=True)
                preserve_alpha(raw, final)
                try:
                    raw.unlink(missing_ok=True)
                except OSError:
                    pass
                print(f"  saved {final.name} ({final.stat().st_size})", flush=True)
                progress[cid] = {
                    "ok": True,
                    "taskId": task_id,
                    "videoUrl": video_url,
                    "duration": result.get("duration"),
                    "local": str(final.relative_to(ROOT)).replace("\\", "/"),
                }
                ok += 1
            except Exception as e:
                print(f"  ERROR: {e}", flush=True)
                progress[cid] = {"ok": False, "error": str(e)}
                fail += 1
            save_progress(progress)
            time.sleep(0.8)

    print(f"\nDone. ok={ok} fail={fail} skip={skip}", flush=True)
    print(f"Progress: {PROGRESS}", flush=True)
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
