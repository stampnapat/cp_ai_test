from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from sqlalchemy import select, update

from app.deps import DB, CurrentUser, get_visible_meeting, require_attendee, visible_to
from app.models import ActionItem, Meeting, User
from app.pipeline import run_pipeline
from app.routes.action_items import apply_fields
from app.schemas import ActionItemCreate, ActionItemOut, MeetingDetailOut, MeetingSummaryOut

router = APIRouter()


@router.post("/meetings", response_model=MeetingDetailOut, status_code=201)
async def create_meeting(
    db: DB,
    user: CurrentUser,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1)],
    meeting_date: Annotated[date, Form()],
    attendee_ids: Annotated[list[int], Form()],
):
    try:
        transcript = (await file.read()).decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(422, "ไฟล์ต้องเป็นข้อความ UTF-8")
    attendees = db.scalars(select(User).where(User.id.in_(attendee_ids))).all()
    if len(attendees) != len(set(attendee_ids)):
        raise HTTPException(422, "attendee_ids มีผู้ใช้ที่ไม่มีอยู่จริง")
    meeting = Meeting(
        title=title.strip(),
        meeting_date=meeting_date,
        transcript=transcript,
        status="processing",
        attendees=list(attendees),
    )
    db.add(meeting)
    db.commit()
    background.add_task(run_pipeline, meeting.id)
    return meeting


@router.post("/meetings/{meeting_id}/retry", response_model=MeetingDetailOut, status_code=202)
def retry_meeting(meeting_id: int, db: DB, user: CurrentUser, background: BackgroundTasks):
    meeting = get_visible_meeting(db, meeting_id, user)
    require_attendee(meeting, user)
    if meeting.status != "failed":
        raise HTTPException(409, "ลองใหม่ได้เฉพาะการประชุมที่สถานะ failed")
    meeting.action_items.clear()
    meeting.summary = meeting.error = meeting.processing_seconds = None
    meeting.status = "processing"
    db.commit()
    background.add_task(run_pipeline, meeting.id)
    return meeting


@router.get("/meetings", response_model=list[MeetingSummaryOut])
def list_meetings(db: DB, user: CurrentUser):
    return db.scalars(
        select(Meeting).where(visible_to(user.id)).order_by(Meeting.created_at.desc(), Meeting.id.desc())
    ).all()


@router.get("/meetings/{meeting_id}", response_model=MeetingDetailOut)
def get_meeting(meeting_id: int, db: DB, user: CurrentUser):
    return get_visible_meeting(db, meeting_id, user)


@router.post("/meetings/{meeting_id}/action-items", response_model=ActionItemOut, status_code=201)
def add_action_item(meeting_id: int, body: ActionItemCreate, db: DB, user: CurrentUser):
    meeting = get_visible_meeting(db, meeting_id, user)
    require_attendee(meeting, user)
    item = ActionItem(meeting=meeting, status="draft", owner_name_raw="")
    apply_fields(item, meeting, body.model_dump())
    db.add(item)
    db.commit()
    return item


@router.post("/meetings/{meeting_id}/confirm", response_model=MeetingDetailOut)
def confirm_meeting(meeting_id: int, db: DB, user: CurrentUser):
    meeting = get_visible_meeting(db, meeting_id, user)
    require_attendee(meeting, user)
    db.execute(
        update(ActionItem)
        .where(ActionItem.meeting_id == meeting.id, ActionItem.status == "draft")
        .values(status="confirmed")
    )
    db.commit()
    db.refresh(meeting)
    return meeting
