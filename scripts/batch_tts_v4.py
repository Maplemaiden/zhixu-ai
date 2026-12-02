"""批量合成 v4 口播句（跳过 X 系列）：Cherry / rate=1.0，落盘并尽量上传公网直链。

用法（需后端 8001 已开且 TTS 可用）：
  backend\\.venv\\Scripts\\python.exe scripts\\batch_tts_v4.py
  backend\\.venv\\Scripts\\python.exe scripts\\batch_tts_v4.py --skip-upload
  backend\\.venv\\Scripts\\python.exe scripts\\batch_tts_v4.py --public-base https://xxxx.ngrok-free.app
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "backend" / "data" / "avatar_tts_v4"
MANIFEST_JSON = OUT_DIR / "manifest.json"
MANIFEST_MD = ROOT / "docs" / "数字人短视频口播句-v4-音频直链.md"
MANIFEST_CSV = OUT_DIR / "manifest.csv"
TTS_API = "http://127.0.0.1:8001/tts/speak"
VOICE = "Cherry"
RATE = 1.0

# v4 清单（跳过 X01～X04）
ITEMS: list[dict[str, str]] = [
    # G 全局
    {"id": "G01a", "scene": "宣传页/首次见面·早", "text": "早上好，我是知知。让我们一起学习决策理论这门课程吧。"},
    {"id": "G01b", "scene": "宣传页/首次见面·晚", "text": "晚上好，我是知知。让我们一起学习决策理论这门课程吧。"},
    {"id": "G03", "scene": "答疑空间开场", "text": "这里是答疑空间。可以解答你对于这门课的所有问题；左边能翻到以前的对话。"},
    {"id": "G04", "scene": "进入做题答疑", "text": "来做一道小测吧。卡住了可以直接问我"},
    {"id": "G05", "scene": "选完方案·确认", "text": "好，就选这个。"},
    {"id": "G06", "scene": "选对·与计算一致", "text": "按计算结果，也是这个方案。下面把过程拆开看。"},
    {"id": "G07", "scene": "选错·与计算不一致", "text": "按计算结果，最优是另一个。"},
    {"id": "G09", "scene": "打平·无唯一最优", "text": "这一次差不多打平，没有唯一最优。"},
    {"id": "G10", "scene": "小测答对", "text": "答对啦，我们继续吧。"},
    {"id": "G11", "scene": "小测答错", "text": "答错了，再接再厉。"},
    {"id": "G12", "scene": "加载/稍等", "text": "稍等片刻，马上就好。"},
    {"id": "G13", "scene": "进入案例·统一", "text": "一起来看看教材里面是怎么说的。"},
    # L1
    {"id": "L1A", "scene": "进讲解·第1讲", "text": "我们来学习第一讲：决策理论与方法概述。"},
    {"id": "L1C1", "scene": "决策现场·带伞", "text": "你是一个即将出门的南方人。不确定下雨的情况下，要不要带伞呢？"},
    # L2
    {"id": "L2A", "scene": "进讲解·第2讲", "text": "我们来学习第二讲：风险型决策。"},
    {"id": "L2C1", "scene": "决策现场·化工厂扩建", "text": "你是化工厂的厂长，要定扩建规模。选大型、中型，还是小型？"},
    {"id": "L2C2", "scene": "决策现场·生产线改造", "text": "你要改造一条生产线。全部改造，还是部分改造？"},
    # L3
    {"id": "L3A", "scene": "进讲解·第3讲", "text": "我们来学习第三讲：不确定型决策分析。"},
    {"id": "L3C1", "scene": "决策现场·乐观准则", "text": "你是厂长，要定生产线怎么建。只盯最好结果，选哪个规模？"},
    {"id": "L3C2", "scene": "决策现场·悲观准则", "text": "还是这条生产线。只盯最坏结果，你选新建两条、新建一条，还是扩建？"},
    {"id": "L3C3", "scene": "决策现场·折中准则", "text": "还是这条生产线。按折中看法，好坏都看一点，你选哪个规模？"},
    {"id": "L3C4", "scene": "决策现场·后悔值准则", "text": "还是这条生产线。想少留后悔，你选新建两条、新建一条，还是扩建？"},
    {"id": "L3C5", "scene": "决策现场·等概率准则", "text": "还是这条生产线。三种需求都当一样可能，你选哪个规模？"},
    # L4–L10
    {"id": "L4A", "scene": "进讲解·第4讲", "text": "我们来学习第四讲：多维效用并合模型。"},
    {"id": "L4C1", "scene": "决策现场·效用并合", "text": "你要把两个目标合成一个满意度。一个零点八、一个零点五，谁更像短板？"},
    {"id": "L5A", "scene": "进讲解·第5讲", "text": "我们来学习第五讲：数据包络分析。"},
    {"id": "L5C1", "scene": "决策现场·三工厂效率", "text": "你在评三个工厂谁更有效。单位投入产出摆在这，你觉得谁最高？"},
    {"id": "L6A", "scene": "进讲解·第6讲", "text": "我们来学习第六讲：多目标线性规划。"},
    {"id": "L6C1", "scene": "决策现场·目标偏差", "text": "你盯着利润和员工两个目标。利润刚好、员工过头，谁在拖后腿？"},
    {"id": "L7A", "scene": "进讲解·第7讲", "text": "我们来学习第七讲：层次分析法。"},
    {"id": "L7C1", "scene": "决策现场·因素权重", "text": "三个因素已经两两比过了。你觉得权重会排第一的是哪一个？"},
    {"id": "L8A", "scene": "进讲解·第8讲", "text": "我们来学习第八讲：马尔可夫决策。"},
    {"id": "L8C1", "scene": "决策现场·销路两步", "text": "本月还是畅销。走两步之后，你猜更可能畅销，还是滞销？"},
    {"id": "L9A", "scene": "进讲解·第9讲", "text": "我们来学习第九讲：多属性决策。"},
    {"id": "L9C1", "scene": "决策现场·研究生院", "text": "你要评五所研究生院。四项属性摆在这，你现在会选哪一所？"},
    {"id": "L9C2", "scene": "决策现场·选笔记本", "text": "你要买一台笔记本。性能、续航、价格摆在这，你选哪一台？"},
    {"id": "L10A", "scene": "进讲解·第10讲", "text": "我们来学习第十讲：离散事件系统与仿真。"},
    {"id": "L10C1", "scene": "决策现场·报童订货", "text": "你是报童，开卖前就得定订货量。订五件、六件，还是七件？"},
]


def upload_catbox(client: httpx.Client, path: Path) -> str | None:
    try:
        with path.open("rb") as f:
            res = client.post(
                "https://catbox.moe/user/api.php",
                data={"reqtype": "fileupload"},
                files={"fileToUpload": (path.name, f, "audio/mpeg")},
                timeout=20.0,
            )
        text = (res.text or "").strip()
        if res.status_code < 400 and text.startswith("http"):
            return text
        print(f"  [upload catbox] fail {res.status_code}: {text[:200]}")
    except Exception as e:
        print(f"  [upload catbox] error: {e}")
    return None


def upload_0x0(client: httpx.Client, path: Path) -> str | None:
    try:
        with path.open("rb") as f:
            res = client.post(
                "https://0x0.st",
                files={"file": (path.name, f, "audio/mpeg")},
                timeout=20.0,
            )
        text = (res.text or "").strip()
        if res.status_code < 400 and text.startswith("http"):
            return text.split()[0]
        print(f"  [upload 0x0] fail {res.status_code}: {text[:200]}")
    except Exception as e:
        print(f"  [upload 0x0] error: {e}")
    return None


def upload_litterbox(client: httpx.Client, path: Path) -> str | None:
    """litterbox：临时 72h，国内偶发比 catbox 通。"""
    try:
        with path.open("rb") as f:
            res = client.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                data={"reqtype": "fileupload", "time": "72h"},
                files={"fileToUpload": (path.name, f, "audio/mpeg")},
                timeout=20.0,
            )
        text = (res.text or "").strip()
        if res.status_code < 400 and text.startswith("http"):
            return text
        print(f"  [upload litterbox] fail {res.status_code}: {text[:200]}")
    except Exception as e:
        print(f"  [upload litterbox] error: {e}")
    return None


def upload_tmpfiles(client: httpx.Client, path: Path) -> str | None:
    try:
        with path.open("rb") as f:
            res = client.post(
                "https://tmpfiles.org/api/v1/upload",
                files={"file": (path.name, f, "audio/mpeg")},
                timeout=30.0,
            )
        data = res.json() if res.content else {}
        url = ((data.get("data") or {}).get("url") or "").strip()
        if res.status_code < 400 and url.startswith("http"):
            # 页面链接 → 直链
            return url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
        print(f"  [upload tmpfiles] fail {res.status_code}: {str(data)[:200]}")
    except Exception as e:
        print(f"  [upload tmpfiles] error: {e}")
    return None


def try_upload(client: httpx.Client, path: Path) -> str | None:
    return (
        upload_tmpfiles(client, path)
        or upload_catbox(client, path)
        or upload_litterbox(client, path)
        or upload_0x0(client, path)
    )


def synthesize_one(client: httpx.Client, text: str) -> dict:
    res = client.post(
        TTS_API,
        json={"text": text, "voice": VOICE, "rate": RATE, "language_type": "Chinese"},
        timeout=90.0,
    )
    data = res.json() if res.content else {}
    if res.status_code >= 400:
        detail = data.get("detail") or data or res.text
        raise RuntimeError(f"TTS HTTP {res.status_code}: {detail}")
    url = data.get("audio_url") or ""
    if not url:
        raise RuntimeError(f"TTS 无 audio_url: {data}")
    return data


def download(client: httpx.Client, url: str, dest: Path) -> None:
    # 本地 /tts/file/… 走 8001
    if url.startswith("/"):
        url = f"http://127.0.0.1:8001{url}"
    res = client.get(url, timeout=90.0, follow_redirects=True)
    res.raise_for_status()
    dest.write_bytes(res.content)
    # 百炼常返回 WAV；转成真 MP3 便于百度音频驱动
    ensure_real_mp3(dest)


def ensure_real_mp3(path: Path) -> None:
    raw = path.read_bytes()[:12]
    if not raw.startswith(b"RIFF"):
        return
    import subprocess

    import imageio_ffmpeg

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    tmp = path.with_suffix(".tmp.mp3")
    cmd = [exe, "-y", "-i", str(path), "-codec:a", "libmp3lame", "-q:a", "2", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"WAV→MP3 失败：{(r.stderr or '')[-200:]}")
    path.unlink(missing_ok=True)
    tmp.rename(path)


def write_manifest(rows: list[dict], *, note: str = "") -> None:
    MANIFEST_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with MANIFEST_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["id", "scene", "chars", "local_path", "public_url", "dashscope_url", "text"],
        )
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in w.fieldnames})

    lines = [
        "# 知序 AI · v4 口播句音频直链（Cherry · 1.0×，不含 X 系列）",
        "",
        f"> 生成时间：{time.strftime('%Y-%m-%d %H:%M')}  ",
        f"> 音色：`{VOICE}` · 语速：`{RATE}` · 模型：百炼 `qwen3-tts-flash`  ",
        f"> 本地目录：`backend/data/avatar_tts_v4/`  ",
        "> 用途：百度数字人「音频驱动」上传用公网 mp3 直链。",
    ]
    if note:
        lines.append(f"> {note}")
    lines.extend(
        [
            "",
            "| 编号 | 场景 | 公网直链 | 口播原文 |",
            "|------|------|----------|----------|",
        ]
    )
    for r in rows:
        url = r.get("public_url") or "（暂无公网直链）"
        text = (r.get("text") or "").replace("|", "\\|")
        scene = (r.get("scene") or "").replace("|", "\\|")
        lines.append(f"| {r['id']} | {scene} | {url} | {text} |")
    lines.extend(
        [
            "",
            "## 说明",
            "",
            "- 已跳过 X01～X04（拖概率翻转加料）。",
            "- 优先图床直链；否则可用 `--public-base <ngrok地址>` 生成临时公网路径。",
            "- 本地 mp3 / `manifest.json` / `manifest.csv` 在 `backend/data/avatar_tts_v4/`。",
            "",
        ]
    )
    MANIFEST_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-upload", action="store_true", help="只合成落盘，不上传图床")
    parser.add_argument(
        "--public-base",
        default="",
        help="公网根地址（如 https://xxx.ngrok-free.app），拼成 /G01a.mp3 等直链",
    )
    parser.add_argument("--force", action="store_true", help="已有 mp3 也重新合成")
    args = parser.parse_args()
    public_base = (args.public_base or "").rstrip("/")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    ok = 0
    fail = 0
    note = ""
    if public_base:
        note = f"公网根：`{public_base}`（静态托管本地 mp3）"

    with httpx.Client(timeout=120.0) as client:
        # 探活
        try:
            h = client.get("http://127.0.0.1:8001/health", timeout=10.0)
            health = h.json()
            if not health.get("tts_configured"):
                print("后端 TTS 未配置（DASHSCOPE_API_KEY）", file=sys.stderr)
                return 2
        except Exception as e:
            print(f"无法连接后端 8001：{e}", file=sys.stderr)
            return 2

        for i, item in enumerate(ITEMS, 1):
            cid = item["id"]
            text = item["text"]
            dest = OUT_DIR / f"{cid}.mp3"
            print(f"[{i}/{len(ITEMS)}] {cid} …")
            row = {
                "id": cid,
                "scene": item["scene"],
                "text": text,
                "chars": len(text),
                "local_path": str(dest.relative_to(ROOT)).replace("\\", "/"),
                "public_url": "",
                "dashscope_url": "",
            }
            try:
                if (not args.force) and dest.is_file() and dest.stat().st_size > 500:
                    print(f"  skip synth (exists {dest.stat().st_size} bytes)")
                else:
                    data = synthesize_one(client, text)
                    src_url = data["audio_url"]
                    row["dashscope_url"] = src_url if src_url.startswith("http") else ""
                    download(client, src_url, dest)
                    print(f"  saved {dest.name} ({dest.stat().st_size} bytes)")
                    time.sleep(0.35)  # 轻微限速，避免打爆百炼

                if public_base:
                    row["public_url"] = f"{public_base}/{cid}.mp3"
                    print(f"  public {row['public_url']}")
                elif not args.skip_upload:
                    pub = try_upload(client, dest)
                    if pub:
                        row["public_url"] = pub
                        print(f"  public {pub}")
                    else:
                        print("  public upload failed")
                ok += 1
            except Exception as e:
                fail += 1
                row["error"] = str(e)
                print(f"  ERROR: {e}")
            rows.append(row)
            write_manifest(rows, note=note)  # 增量落盘，中断可续

    print(f"\nDone. ok={ok} fail={fail}")
    print(f"Manifest: {MANIFEST_MD}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
