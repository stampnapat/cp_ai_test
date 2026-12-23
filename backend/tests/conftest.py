"""test ใช้ฐานข้อมูลแยก meetings_test และ mock extract() (ไม่เรียก Ollama)"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import settings

_main_url = make_url(settings.database_url)
settings.database_url = _main_url.set(database="meetings_test").render_as_string(hide_password=False)

with create_engine(_main_url, isolation_level="AUTOCOMMIT").connect() as conn:
    if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = 'meetings_test'")):
        conn.execute(text("CREATE DATABASE meetings_test"))

from fastapi.testclient import TestClient  # noqa: E402

from app import pipeline  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User  # noqa: E402
from app.schemas import ExtractionResult  # noqa: E402

EXECUTIVES = [("คุณอนันต์", "CEO"), ("คุณวิภา", "CFO"), ("คุณธนา", "COO"), ("คุณมาลี", "CMO"), ("คุณปิยะ", "CTO")]


@pytest.fixture(autouse=True)
def db_schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        db.add_all(User(name=n, role=r) for n, r in EXECUTIVES)
        db.commit()
    yield


@pytest.fixture
def users() -> dict[str, int]:
    with SessionLocal() as db:
        return {u.name.removeprefix("คุณ"): u.id for u in db.query(User)}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fake_llm(monkeypatch):
    """ตั้งผลที่ extract() จะคืน: fake_llm(dict) หรือ fake_llm(Exception)"""
    state = {}

    def fake_extract(transcript, meeting_date, attendee_names):
        state["attendee_names"] = attendee_names
        if isinstance(state["result"], Exception):
            raise state["result"]
        return ExtractionResult.model_validate(state["result"])

    monkeypatch.setattr(pipeline, "extract", fake_extract)

    def set_result(result):
        state["result"] = result
        return state

    return set_result


def as_user(user_id: int) -> dict:
    return {"X-User-Id": str(user_id)}


def upload(
    client,
    uploader: int,
    attendee_ids: list[int] | None = None,
    content: bytes = "ประชุม".encode(),
    title="ประชุมทดสอบ",
):
    """attendee_ids = None → ให้ backend อ่านผู้เข้าประชุมจากหัวไฟล์เอง"""
    data = {"title": title, "meeting_date": "2026-12-15"}
    if attendee_ids is not None:
        data["attendee_ids"] = attendee_ids
    return client.post(
        "/meetings",
        headers=as_user(uploader),
        data=data,
        files={"file": ("m.txt", content, "text/plain")},
    )


def transcript_with(*names: str) -> bytes:
    """ไฟล์ประชุมจำลองที่มีบรรทัดหัวเรื่องผู้เข้าประชุมแบบเดียวกับ samples/"""
    header = ", ".join(f"{n} (ผู้บริหาร)" for n in names)
    return f"ประชุมทดสอบ\nวันที่: 15 ธันวาคม 2569\nผู้เข้าประชุม: {header}\n\n[10:00] เริ่มประชุม\n".encode()
