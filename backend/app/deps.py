from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ActionItem, Meeting, MeetingAttendee, User

DB = Annotated[Session, Depends(get_db)]


def current_user(db: DB, x_user_id: Annotated[str | None, Header()] = None) -> User:
    user = db.get(User, int(x_user_id)) if x_user_id and x_user_id.isdigit() else None
    if user is None:
        raise HTTPException(401, "ต้องระบุ X-User-Id ของผู้ใช้ที่มีอยู่จริง")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def attended_by(user_id: int):
    return select(MeetingAttendee.meeting_id).where(MeetingAttendee.user_id == user_id)


def visible_to(user_id: int):
    """เงื่อนไข SQL: เข้าร่วมประชุม หรือเป็น approver ของ action item ใดในการประชุมนั้น"""
    approves = select(ActionItem.meeting_id).where(ActionItem.approver_id == user_id)
    return or_(Meeting.id.in_(attended_by(user_id)), Meeting.id.in_(approves))


def get_visible_meeting(db: Session, meeting_id: int, user: User) -> Meeting:
    meeting = db.scalar(select(Meeting).where(Meeting.id == meeting_id, visible_to(user.id)))
    if meeting is None:
        raise HTTPException(404, "ไม่พบการประชุม")
    return meeting


def require_attendee(meeting: Meeting, user: User) -> None:
    if user not in meeting.attendees:
        raise HTTPException(403, "เฉพาะผู้เข้าประชุมเท่านั้นที่แก้ไขได้")
