import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.config import ROOT, get_settings
from app.services import tts as tts_svc

router = APIRouter(prefix="/tts", tags=["tts"])

_PREVIEW_HTML = ROOT / "frontend" / "public" / "tts-voices.html"
_DESK_MAP = ROOT / "backend" / "data" / "tts_desk_a_map.json"
_desk_map_cache: dict | None = None


class TtsBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice: str | None = Field(default=None, max_length=64)
    language_type: str | None = Field(default=None, max_length=32)
    rate: float | None = Field(default=None, ge=0.5, le=2.0, description="语速，1.0 正常；≠1 时本地 atempo")


@router.get("/preview")
def voice_preview_page():
    """女声音色试听页（同句对比）。"""
    if not _PREVIEW_HTML.is_file():
        raise HTTPException(status_code=404, detail="找不到 tts-voices.html")
    return FileResponse(_PREVIEW_HTML, media_type="text/html; charset=utf-8")


@router.get("/file/{name}")
def get_cached_audio(name: str):
    """本地变速后的缓存音频。"""
    path = tts_svc.resolve_cached_file(name)
    if not path:
        raise HTTPException(status_code=404, detail="音频不存在或已过期")
    suffix = path.suffix.lower()
    if suffix == ".mp3":
        media = "audio/mpeg"
    elif suffix == ".wav":
        media = "audio/wav"
    else:
        media = "application/octet-stream"
    return FileResponse(path, media_type=media, filename=path.name)


@router.get("/voices")
def list_voices():
    settings = get_settings()
    return {
        "ok": True,
        "configured": tts_svc.available(),
        "model": settings.tts_model,
        "default_voice": settings.tts_voice,
        "default_rate": settings.tts_rate,
        "voices": [{"id": k, "label": v} for k, v in tts_svc.VOICE_PRESETS.items()],
        "note": "默认 Cherry（芊悦）。按文本内容哈希缓存到 /tts/file/…；命中不打云端。rate≠1 时本地 atempo。",
    }


@router.get("/desk_map")
def desk_speak_map():
    """学习台 A 范围固定口播：plain → /tts/file/…，前端可跳过逐句 POST。"""
    global _desk_map_cache
    if _desk_map_cache is None:
        if not _DESK_MAP.is_file():
            raise HTTPException(status_code=404, detail="尚未生成 tts_desk_a_map.json，请先跑 build_tts_desk_map.py")
        _desk_map_cache = json.loads(_DESK_MAP.read_text(encoding="utf-8"))
    return JSONResponse(_desk_map_cache)


@router.post("/speak")
async def speak(body: TtsBody):
    if not tts_svc.available():
        raise HTTPException(status_code=503, detail="未配置 DASHSCOPE_API_KEY，无法使用云 TTS")
    try:
        result = await tts_svc.synthesize(
            body.text,
            voice=body.voice,
            language_type=body.language_type,
            rate=body.rate,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
