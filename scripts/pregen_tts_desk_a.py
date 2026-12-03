"""预合成学习台 A 范围固定口播（步骤卡 + 讲义切片 + 案例/现场 + 段壳）。

依赖：后端 .env 已配 DASHSCOPE_API_KEY；可直连云端，不要求 uvicorn 已开。

用法：
  backend\\.venv\\Scripts\\python.exe scripts\\pregen_tts_desk_a.py
  backend\\.venv\\Scripts\\python.exe scripts\\pregen_tts_desk_a.py --limit 5   # 试跑
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services import tts as tts_svc  # noqa: E402
from app.services.lesson_reading import get_lesson_reading  # noqa: E402
from app.services.step_cards import STEP_CARDS, get_step_card  # noqa: E402
from app.config import get_settings  # noqa: E402

OUT_MANIFEST = ROOT / "backend" / "data" / "tts_pregen_desk_a_manifest.json"
LINES_DUMP = ROOT / "backend" / "data" / "tts_pregen_desk_a_lines.json"

# 与 catalog 十讲主 methodId 对齐
LECTURE_METHOD_IDS = [
    "overview_elements",
    "expected_value",
    "uncertainty_criteria",
    "utility_combine",
    "dea",
    "goal_programming",
    "ahp",
    "markov",
    "madm",
    "discrete_sim",
]


def plain(s: str) -> str:
    return tts_svc._plain_text(s)


def add_line(bucket: dict[str, str], text: str, tag: str) -> None:
    t = plain(text)
    if not t:
        return
    if t not in bucket:
        bucket[t] = tag


def collect_step_and_reading(bucket: dict[str, str]) -> None:
    for mid in LECTURE_METHOD_IDS:
        card = get_step_card(mid) or {}
        add_line(bucket, card.get("speak_intro") or "", f"step:{mid}:intro")
        for i, para in enumerate(card.get("intro_story") or []):
            add_line(bucket, para, f"step:{mid}:story.{i}")
        for i, step in enumerate(card.get("steps") or []):
            add_line(bucket, f"第{i + 1}步：{step}", f"step:{mid}:step.{i}")
            add_line(bucket, step, f"step:{mid}:step_raw.{i}")
        for i, d in enumerate(card.get("step_details") or []):
            title = d.get("title") or ""
            add_line(bucket, f"第{i + 1}部分：{title}。", f"step:{mid}:detail.{i}.title")
            for j, p in enumerate(d.get("points") or []):
                add_line(bucket, p, f"step:{mid}:detail.{i}.p.{j}")

        reading = get_lesson_reading(mid) or {}
        sections = reading.get("sections") or []
        add_line(bucket, "下面按课程讲义讲解。", "shell:reading")
        for i, sec in enumerate(sections[:2]):
            title = tts_svc.reading_title_for_speak(sec.get("title") or "")
            body = tts_svc.reading_body_for_speak(
                sec.get("text") or "",
                max_len=220,
                omit_title=title,
            )
            add_line(bucket, title, f"reading:{mid}:{i}:title")
            add_line(bucket, body, f"reading:{mid}:{i}:body")

    # 其它步骤卡（细知识点）也预合成，避免旧入口/答疑跳转漏播
    for mid, card in STEP_CARDS.items():
        add_line(bucket, card.get("speak_intro") or "", f"step_all:{mid}:intro")
        for i, step in enumerate(card.get("steps") or []):
            add_line(bucket, f"第{i + 1}步：{step}", f"step_all:{mid}:step.{i}")


def collect_frontend_cases(bucket: dict[str, str]) -> None:
    cmd = [
        "node",
        str(ROOT / "scripts" / "dump_desk_speak_lines.mjs"),
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT / "frontend"),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"dump_desk_speak_lines 失败：{proc.stderr or proc.stdout}")
    data = json.loads(proc.stdout)
    LINES_DUMP.parent.mkdir(parents=True, exist_ok=True)
    LINES_DUMP.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in data.get("lines") or []:
        add_line(bucket, row.get("text") or "", row.get("tag") or "fe")


async def synthesize_all(lines: list[tuple[str, str]], *, limit: int | None, concurrency: int) -> dict:
    settings = get_settings()
    voice = (settings.tts_voice or "Cherry").strip() or "Cherry"
    rate = float(settings.tts_rate or 1.0)
    model = settings.tts_model or "qwen3-tts-flash"
    lang = (settings.tts_language_type or "Chinese").strip() or "Chinese"

    sem = asyncio.Semaphore(max(1, concurrency))
    results: list[dict] = []
    done = 0
    total = len(lines) if limit is None else min(limit, len(lines))

    async def one(text: str, tag: str) -> None:
        nonlocal done
        async with sem:
            try:
                hit = tts_svc.lookup_cached_url(
                    text,
                    voice=voice,
                    language_type=lang,
                    rate=rate,
                    model=model,
                )
                if hit:
                    rec = {
                        "tag": tag,
                        "chars": len(text),
                        "audio_url": hit,
                        "cache_hit": True,
                        "ok": True,
                    }
                else:
                    res = await tts_svc.synthesize(text, voice=voice, language_type=lang, rate=rate)
                    rec = {
                        "tag": tag,
                        "chars": len(text),
                        "audio_url": res.get("audio_url"),
                        "cache_hit": False,
                        "ok": True,
                        "rate_mode": res.get("rate_mode"),
                    }
            except Exception as e:
                rec = {"tag": tag, "chars": len(text), "ok": False, "error": str(e)}
            results.append(rec)
            done += 1
            status = "HIT" if rec.get("cache_hit") else ("OK" if rec.get("ok") else "FAIL")
            print(f"[{done}/{total}] {status} {tag} ({rec.get('chars')}字)", flush=True)

    tasks = []
    for i, (text, tag) in enumerate(lines):
        if limit is not None and i >= limit:
            break
        tasks.append(asyncio.create_task(one(text, tag)))
    if tasks:
        await asyncio.gather(*tasks)
    return {
        "ok": True,
        "voice": voice,
        "rate": rate,
        "model": model,
        "total_unique": len(lines),
        "processed": len(results),
        "cache_hits": sum(1 for r in results if r.get("cache_hit")),
        "synthesized": sum(1 for r in results if r.get("ok") and not r.get("cache_hit")),
        "failed": sum(1 for r in results if not r.get("ok")),
        "items": results,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="只处理前 N 条（试跑）")
    ap.add_argument("--concurrency", type=int, default=2, help="并发合成数")
    args = ap.parse_args()

    if not tts_svc.available():
        raise SystemExit("未配置 DASHSCOPE_API_KEY")

    bucket: dict[str, str] = {}
    print("收集步骤卡 / 讲义切片…", flush=True)
    collect_step_and_reading(bucket)
    print("收集前端案例 / 段壳…", flush=True)
    collect_frontend_cases(bucket)

    lines = sorted(bucket.items(), key=lambda x: (-len(x[0]), x[1]))
    chars = sum(len(t) for t, _ in lines)
    print(f"去重后 {len(lines)} 句 / {chars} 字", flush=True)

    manifest = asyncio.run(synthesize_all(lines, limit=args.limit, concurrency=args.concurrency))
    OUT_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    OUT_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"完成：命中 {manifest['cache_hits']} · 新合成 {manifest['synthesized']} · 失败 {manifest['failed']}",
        flush=True,
    )
    print(f"清单：{OUT_MANIFEST}", flush=True)


if __name__ == "__main__":
    main()
