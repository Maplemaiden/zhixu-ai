"""根据已合成的内容哈希缓存，生成 plain→/tts/file 映射表。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.services import tts as tts_svc  # noqa: E402
import importlib.util  # noqa: E402

OUT = ROOT / "backend" / "data" / "tts_desk_a_map.json"


def _load_pregen():
    path = ROOT / "scripts" / "pregen_tts_desk_a.py"
    spec = importlib.util.spec_from_file_location("pregen_tts_desk_a", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    settings = get_settings()
    voice = (settings.tts_voice or "Cherry").strip() or "Cherry"
    rate = float(settings.tts_rate or 1.0)
    model = settings.tts_model or "qwen3-tts-flash"
    lang = (settings.tts_language_type or "Chinese").strip() or "Chinese"

    pregen = _load_pregen()
    bucket: dict[str, str] = {}
    pregen.collect_step_and_reading(bucket)
    pregen.collect_frontend_cases(bucket)

    mapping: dict[str, str] = {}
    miss = 0
    for text in bucket:
        url = tts_svc.lookup_cached_url(
            text, voice=voice, language_type=lang, rate=rate, model=model
        )
        if url:
            mapping[text] = url
        else:
            miss += 1

    payload = {
        "ok": True,
        "voice": voice,
        "rate": rate,
        "model": model,
        "count": len(mapping),
        "miss": miss,
        "map": mapping,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {OUT} count={len(mapping)} miss={miss}")


if __name__ == "__main__":
    main()
