"""预合成十讲课件第 1 页口播，拷到 frontend/public，进课件即可本地播。

用法：
  backend\\.venv\\Scripts\\python.exe scripts\\pregen_tts_classroom_page1.py
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.services import tts as tts_svc  # noqa: E402

DECKS = ROOT / "frontend" / "src" / "data" / "lectureDecks.generated.json"
CACHE = ROOT / "backend" / "data" / "tts_cache"
PUBLIC = ROOT / "frontend" / "public" / "avatar" / "classroom-p1"
OUT_JS = ROOT / "frontend" / "src" / "data" / "classroomPage1Tts.js"


def collect_page1() -> dict[str, list[str]]:
    data = json.loads(DECKS.read_text(encoding="utf-8"))
    by_ch: dict[str, list[str]] = {}
    for ch, deck in data.items():
        slides = deck.get("slides") or []
        narr = (slides[0].get("narration") or []) if slides else []
        by_ch[ch] = [str(x).strip() for x in narr if str(x).strip()]
    return dict(sorted(by_ch.items(), key=lambda x: (len(x[0]), x[0])))


async def ensure_synthesized(texts: list[str], *, voice: str, lang: str, rate: float, model: str) -> None:
    sem = asyncio.Semaphore(2)

    async def one(text: str) -> None:
        async with sem:
            hit = tts_svc.lookup_cached_url(
                text, voice=voice, language_type=lang, rate=rate, model=model
            )
            if hit:
                print(f"HIT  {len(text):3d}c {text[:28]}", flush=True)
                return
            print(f"SYN  {len(text):3d}c {text[:28]}", flush=True)
            await tts_svc.synthesize(text, voice=voice, language_type=lang, rate=rate)

    await asyncio.gather(*[one(t) for t in texts])


def cache_file_for(text: str, *, voice: str, lang: str, rate: float, model: str) -> Path | None:
    url = tts_svc.lookup_cached_url(text, voice=voice, language_type=lang, rate=rate, model=model)
    if not url:
        return None
    name = url.rsplit("/", 1)[-1]
    path = CACHE / name
    return path if path.is_file() else None


def write_js(by_ch: dict[str, list[str]], mapping: dict[str, str]) -> None:
    payload = {
        "byChapter": by_ch,
        "map": mapping,
    }
    body = (
        "/** 十讲课件第 1 页口播：随前端打包的静态 wav，进课件不打云端。\n"
        " *  重建：backend\\\\.venv\\\\Scripts\\\\python.exe scripts\\\\pregen_tts_classroom_page1.py\n"
        " */\n"
        f"export const CLASSROOM_PAGE1_TTS = {json.dumps(payload, ensure_ascii=False, indent=2)};\n"
        "export const CLASSROOM_PAGE1_MAP = CLASSROOM_PAGE1_TTS.map;\n"
        "export const CLASSROOM_PAGE1_BY_CHAPTER = CLASSROOM_PAGE1_TTS.byChapter;\n"
    )
    OUT_JS.write_text(body, encoding="utf-8")


def main() -> None:
    if not tts_svc.available():
        raise SystemExit("未配置 DASHSCOPE_API_KEY")
    settings = get_settings()
    voice = (settings.tts_voice or "Cherry").strip() or "Cherry"
    lang = (settings.tts_language_type or "Chinese").strip() or "Chinese"
    rate = float(settings.tts_rate or 1.0)
    model = settings.tts_model or "qwen3-tts-flash"

    by_ch = collect_page1()
    unique: list[str] = []
    seen: set[str] = set()
    for lines in by_ch.values():
        for t in lines:
            if t not in seen:
                seen.add(t)
                unique.append(t)
    print(f"十讲第 1 页去重 {len(unique)} 句", flush=True)

    asyncio.run(ensure_synthesized(unique, voice=voice, lang=lang, rate=rate, model=model))

    PUBLIC.mkdir(parents=True, exist_ok=True)
    mapping: dict[str, str] = {}
    miss = 0
    for text in unique:
        src = cache_file_for(text, voice=voice, lang=lang, rate=rate, model=model)
        if not src:
            miss += 1
            print(f"MISS {text}", flush=True)
            continue
        dst = PUBLIC / src.name
        shutil.copy2(src, dst)
        mapping[text] = f"/avatar/classroom-p1/{src.name}"
        print(f"COPY {src.name}  {len(text)}c", flush=True)

    write_js(by_ch, mapping)
    print(f"wrote {OUT_JS} map={len(mapping)} miss={miss} dir={PUBLIC}", flush=True)
    if miss:
        raise SystemExit(f"还有 {miss} 句没有音频")


if __name__ == "__main__":
    main()
