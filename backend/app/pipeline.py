"""ส่วนที่แตะ DB ของ pipeline: เรียก extract() แล้วบันทึกผล (รันใน BackgroundTasks)"""

import time
from datetime import date

from app.db import SessionLocal
from app.extract import extract, normalize_name
from app.models import ActionItem, Meeting


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def run_pipeline(meeting_id: int) -> None:
    with SessionLocal() as db:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None or meeting.status != "processing":
            return
        by_name = {normalize_name(u.name): u for u in meeting.attendees}
        started = time.perf_counter()
        try:
            result = extract(
                meeting.transcript, meeting.meeting_date, [u.name for u in meeting.attendees]
            )
            for item in result.action_items:
                owner_key = normalize_name(item.owner)
                owner = by_name.get(owner_key)
                approver = by_name.get(normalize_name(item.approver))
                meeting.action_items.append(
                    ActionItem(
                        task=item.task,
                        detail=getattr(item, "detail", ""),
                        owner_id=owner.id if owner else None,
                        owner_is_all=owner_key == "ทุกคน",
                        owner_name_raw=item.owner or "",
                        deadline=_parse_date(item.deadline),
                        deadline_text=item.deadline_text,
                        approver_id=approver.id if approver else None,
                        status="draft",
                        edited_by_human=False,
                    )
                )
            meeting.summary = result.summary
            meeting.topic_details = getattr(result, "topic_details", None)
            meeting.status = "ready"
            db.flush()
            meeting.processing_seconds = round(time.perf_counter() - started, 1)
            db.commit()
        except Exception as exc:  # noqa: BLE001 — ทุกความผิดพลาดต้องจบที่ failed ไม่ใช่ค้าง processing
            db.rollback()
            meeting = db.get(Meeting, meeting_id)
            meeting.status = "failed"
            meeting.error = str(exc) or exc.__class__.__name__
            db.commit()
