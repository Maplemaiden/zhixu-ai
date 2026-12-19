import base64

import pytest

from app.routers.notes import decode_snap_jpeg
from app.services import user_db

JPEG_FAKE = b"\xff\xd8" + b"\x00" * 40 + b"\xff\xd9"


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    db = tmp_path / "users.db"
    snaps = tmp_path / "note_snaps"
    monkeypatch.setattr(user_db, "_db_path", lambda: db)
    monkeypatch.setattr(user_db, "snaps_root", lambda: snaps)
    user_db.init_db()
    return user_db.register_user("noteuser", "note123", "标注同学")


def test_decode_snap_jpeg_accepts_data_url():
    blob = decode_snap_jpeg("data:image/jpeg;base64," + base64.b64encode(JPEG_FAKE).decode("ascii"))
    assert blob[:2] == b"\xff\xd8"
    assert blob[-2:] == b"\xff\xd9"


def test_decode_snap_jpeg_rejects_png_header():
    png = b"\x89PNG" + b"\x00" * 40
    with pytest.raises(ValueError, match="JPEG"):
        decode_snap_jpeg(base64.b64encode(png).decode("ascii"))


def test_ppt_note_stores_and_deletes_snapshot(isolated_db):
    user = isolated_db
    note = user_db.create_note(
        user["id"],
        method_id="overview_elements",
        quote="第3页 · 课程用书",
        section_index=2,
        color="rose",
        tag="课件",
        source="ppt",
        image_bytes=JPEG_FAKE,
    )
    assert note["source"] == "ppt"
    assert note["image_name"].endswith(".jpg")
    path = user_db.note_image_path(user["id"], note["id"])
    assert path is not None
    assert path.read_bytes() == JPEG_FAKE

    items = user_db.list_notes(user["id"], method_id="overview_elements")
    assert items[0]["id"] == note["id"]

    assert user_db.delete_note(user["id"], note["id"]) is True
    assert user_db.note_image_path(user["id"], note["id"]) is None
    assert not path.exists()


def test_text_note_rejects_image_bytes(isolated_db):
    user = isolated_db
    with pytest.raises(ValueError, match="课件截图"):
        user_db.create_note(
            user["id"],
            method_id="expected_value",
            quote="期望值准则",
            image_bytes=JPEG_FAKE,
        )
