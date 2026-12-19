"""预合成第 2～10 讲课件全部页口播，拷到 frontend/public，进课件不打云端。

用法：
  backend\\.venv\\Scripts\\python.exe scripts\\pregen_tts_classroom_ch2_9.py
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.services import tts as tts_svc  # noqa: E402

DECKS = ROOT / "frontend" / "src" / "data" / "lectureDecks.generated.json"
CACHE = ROOT / "backend" / "data" / "tts_cache"
PUBLIC_ROOT = ROOT / "frontend" / "public" / "avatar"
OUT_JS = ROOT / "frontend" / "src" / "data" / "classroomCh2to9Tts.js"

DEFAULT_CHAPTERS = [f"ch{i}" for i in range(2, 11)]


def collect_chapter(data: dict, ch: str) -> dict[str, list[str]]:
    slides = (data.get(ch) or {}).get("slides") or []
    by_page: dict[str, list[str]] = {}
    for i, slide in enumerate(slides, 1):
        narr = [str(x).strip() for x in (slide.get("narration") or []) if str(x).strip()]
        by_page[f"p{i:02d}"] = narr
    return by_page


def unique_texts(by_page: dict[str, list[str]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for lines in by_page.values():
        for t in lines:
            if t not in seen:
                seen.add(t)
                out.append(t)
    return out


async def synthesize_one(
    text: str,
    *,
    voice: str,
    lang: str,
    rate: float,
    model: str,
    retries: int = 4,
) -> str:
    hit = tts_svc.lookup_cached_url(
        text, voice=voice, language_type=lang, rate=rate, model=model
    )
    if hit:
        return "HIT"
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            await tts_svc.synthesize(
                text,
                voice=voice,
                language_type=lang,
                rate=rate,
                skip_lock=True,
            )
            return "SYN"
        except Exception as e:  # noqa: BLE001 — 批量预合成要吞掉单句失败再重试
            last = e
            wait = min(2 ** attempt, 20)
            print(f"ERR  try{attempt}/{retries} wait{wait}s {e} | {text[:36]}", flush=True)
            await asyncio.sleep(wait)
    raise RuntimeError(f"合成失败：{last}") from last


async def ensure_synthesized(
    texts: list[str],
    *,
    voice: str,
    lang: str,
    rate: float,
    model: str,
    concurrency: int,
) -> tuple[int, int, list[str]]:
    sem = asyncio.Semaphore(concurrency)
    hits = 0
    syns = 0
    misses: list[str] = []
    done = 0
    total = len(texts)
    t0 = time.time()

    async def one(text: str) -> None:
        nonlocal hits, syns, done
        async with sem:
            try:
                kind = await synthesize_one(
                    text, voice=voice, lang=lang, rate=rate, model=model
                )
                if kind == "HIT":
                    hits += 1
                else:
                    syns += 1
                print(f"{kind}  {len(text):3d}c {text[:36]}", flush=True)
            except Exception as e:  # noqa: BLE001
                misses.append(text)
                print(f"MISS {e} | {text[:36]}", flush=True)
            done += 1
            if done % 25 == 0 or done == total:
                elapsed = time.time() - t0
                print(
                    f"-- {done}/{total} hit={hits} syn={syns} miss={len(misses)} "
                    f"{elapsed:.0f}s",
                    flush=True,
                )

    await asyncio.gather(*[one(t) for t in texts])
    return hits, syns, misses


def cache_file_for(text: str, *, voice: str, lang: str, rate: float, model: str) -> Path | None:
    url = tts_svc.lookup_cached_url(
        text, voice=voice, language_type=lang, rate=rate, model=model
    )
    if not url:
        plain = tts_svc._plain_text(text)
        if plain != text:
            url = tts_svc.lookup_cached_url(
                plain, voice=voice, language_type=lang, rate=rate, model=model
            )
    if not url:
        return None
    name = url.rsplit("/", 1)[-1]
    path = CACHE / name
    return path if path.is_file() else None


def write_js(by_chapter: dict[str, dict[str, list[str]]], mapping: dict[str, str]) -> None:
    payload = {
        "chapters": sorted(by_chapter.keys(), key=lambda x: (len(x), x)),
        "byChapter": by_chapter,
        "map": mapping,
    }
    body = (
        "/** 第 2～10 讲课件全页口播：随前端打包的静态 wav，进课件不打云端。\n"
        " *  重建：backend\\\\.venv\\\\Scripts\\\\python.exe scripts\\\\pregen_tts_classroom_ch2_9.py\n"
        " */\n"
        f"export const CLASSROOM_CH2_9_TTS = {json.dumps(payload, ensure_ascii=False, indent=2)};\n"
        "export const CLASSROOM_CH2_9_MAP = CLASSROOM_CH2_9_TTS.map;\n"
        "export const CLASSROOM_CH2_9_BY_CHAPTER = CLASSROOM_CH2_9_TTS.byChapter;\n"
    )
    OUT_JS.write_text(body, encoding="utf-8")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="预合成课件第 2～10 讲口播")
    p.add_argument(
        "--chapters",
        default=",".join(DEFAULT_CHAPTERS),
        help="逗号分隔，默认 ch2..ch10",
    )
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument(
        "--copy-only",
        action="store_true",
        help="不打云端，只把已有缓存拷到 public 并写 JS",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    chapters = [c.strip() for c in args.chapters.split(",") if c.strip()]
    if not chapters:
        raise SystemExit("没有要处理的讲次")
    if not args.copy_only and not tts_svc.available():
        raise SystemExit("未配置 DASHSCOPE_API_KEY")
    settings = get_settings()
    voice = (settings.tts_voice or "Cherry").strip() or "Cherry"
    lang = (settings.tts_language_type or "Chinese").strip() or "Chinese"
    rate = float(settings.tts_rate or 1.0)
    model = settings.tts_model or "qwen3-tts-flash"

    data = json.loads(DECKS.read_text(encoding="utf-8"))
    by_chapter: dict[str, dict[str, list[str]]] = {}
    unique: list[str] = []
    seen: set[str] = set()
    for ch in chapters:
        by_page = collect_chapter(data, ch)
        if not by_page:
            print(f"WARN {ch} 没有 slides", flush=True)
            continue
        by_chapter[ch] = by_page
        for t in unique_texts(by_page):
            if t not in seen:
                seen.add(t)
                unique.append(t)
        print(f"{ch} {len(by_page)} 页 {sum(len(v) for v in by_page.values())} 句", flush=True)

    print(
        f"合计去重 {len(unique)} 句；voice={voice} rate={rate} conc={args.concurrency}",
        flush=True,
    )

    if not args.copy_only:
        hits, syns, misses = asyncio.run(
            ensure_synthesized(
                unique,
                voice=voice,
                lang=lang,
                rate=rate,
                model=model,
                concurrency=max(1, args.concurrency),
            )
        )
        print(f"合成结束 hit={hits} syn={syns} miss={len(misses)}", flush=True)
        if misses:
            print(f"还有 {len(misses)} 句失败，开始补跑", flush=True)
            h2, s2, misses = asyncio.run(
                ensure_synthesized(
                    misses,
                    voice=voice,
                    lang=lang,
                    rate=rate,
                    model=model,
                    concurrency=1,
                )
            )
            print(f"补跑 hit={h2} syn={s2} miss={len(misses)}", flush=True)
    else:
        misses = []

    mapping: dict[str, str] = {}
    copy_miss = 0
    copied = 0
    for ch, by_page in by_chapter.items():
        public = PUBLIC_ROOT / f"classroom-{ch}"
        public.mkdir(parents=True, exist_ok=True)
        for text in unique_texts(by_page):
            if text in mapping:
                continue
            src = cache_file_for(text, voice=voice, lang=lang, rate=rate, model=model)
            if not src:
                copy_miss += 1
                print(f"NOFILE {ch} {text[:48]}", flush=True)
                continue
            dst = public / src.name
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst)
            mapping[text] = f"/avatar/classroom-{ch}/{src.name}"
            copied += 1

    write_js(by_chapter, mapping)
    print(
        f"wrote {OUT_JS} map={len(mapping)} copied={copied} "
        f"copy_miss={copy_miss} syn_miss={len(misses)}",
        flush=True,
    )
    leftover = copy_miss + len(misses)
    if leftover:
        raise SystemExit(f"还有 {leftover} 句没有音频")


if __name__ == "__main__":
    main()
