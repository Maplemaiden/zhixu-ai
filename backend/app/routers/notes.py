from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.deps import require_user
from app.services import user_db

router = APIRouter(prefix="/notes", tags=["notes"])

_MAX_SNAP = 1_500_000


class NoteCreate(BaseModel):
    method_id: str = Field(min_length=1, max_length=80)
    quote: str = Field(min_length=1, max_length=2000)
    section_index: int = Field(default=0, ge=0, le=400)
    color: str = Field(default="amber", max_length=20)
    tag: str = Field(default="", max_length=40)
    remark: str = Field(default="", max_length=500)
    source: str = Field(default="", max_length=20)
    image_base64: str | None = Field(default=None, max_length=2_000_000)


class NoteUpdate(BaseModel):
    color: str | None = Field(default=None, max_length=20)
    tag: str | None = Field(default=None, max_length=40)
    remark: str | None = Field(default=None, max_length=500)


def decode_snap_jpeg(data_url: str) -> bytes:
    raw = (data_url or "").strip()
    if not raw:
        raise ValueError("截图为空")
    if "," in raw and raw.lower().startswith("data:"):
        header, raw = raw.split(",", 1)
        if "jpeg" not in header.lower() and "jpg" not in header.lower():
            raise ValueError("请使用 JPEG 截图")
    try:
        blob = base64.b64decode(raw, validate=False)
    except (binascii.Error, ValueError) as e:
        raise ValueError("截图格式无效") from e
    if len(blob) < 32 or len(blob) > _MAX_SNAP:
        raise ValueError("截图过大或无效")
    if blob[:2] != b"\xff\xd8" or blob[-2:] != b"\xff\xd9":
        raise ValueError("请使用 JPEG 截图")
    return blob


@router.get("")
def list_notes(
    method_id: str | None = Query(default=None),
    user=Depends(require_user),
):
    items = user_db.list_notes(user["id"], method_id=method_id)
    return {"items": items, "count": len(items)}


@router.post("")
def create_note(body: NoteCreate, user=Depends(require_user)):
    image_bytes = None
    source = (body.source or "").strip()
    if body.image_base64:
        try:
            image_bytes = decode_snap_jpeg(body.image_base64)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        source = source or "ppt"
    try:
        note = user_db.create_note(
            user["id"],
            method_id=body.method_id,
            quote=body.quote,
            section_index=body.section_index,
            color=body.color,
            tag=body.tag,
            remark=body.remark,
            source=source,
            image_bytes=image_bytes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"item": note}


@router.get("/{note_id}/image")
def get_note_image(note_id: str, user=Depends(require_user)):
    path = user_db.note_image_path(user["id"], note_id)
    if not path:
        raise HTTPException(status_code=404, detail="截图不存在")
    return FileResponse(path, media_type="image/jpeg", filename=path.name)


@router.patch("/{note_id}")
def patch_note(note_id: str, body: NoteUpdate, user=Depends(require_user)):
    note = user_db.update_note(
        user["id"],
        note_id,
        color=body.color,
        tag=body.tag,
        remark=body.remark,
    )
    if not note:
        raise HTTPException(status_code=404, detail="标注不存在")
    return {"item": note}


@router.delete("/{note_id}")
def remove_note(note_id: str, user=Depends(require_user)):
    ok = user_db.delete_note(user["id"], note_id)
    if not ok:
        raise HTTPException(status_code=404, detail="标注不存在")
    return {"ok": True}
