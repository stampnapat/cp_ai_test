from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from app.deps import DB, CurrentUser, require_attendee, visible_to
from app.models import ActionItem, Meeting
from app.schemas import ActionItemOut, ActionItemUpdate, ApprovedUpdate, DoneUpdate

router = APIRouter()


def apply_fields(item: ActionItem, meeting: Meeting, fields: dict) -> None:
    """ตั้งค่าที่คนแก้ ตรวจว่า owner/approver เป็นผู้เข้าประชุม แล้วตั้ง edited_by_human"""
    by_id = {u.id: u for u in meeting.attendees}
    for key in ("owner_id", "approver_id"):
        if fields.get(key) is not None and fields[key] not in by_id:
            raise HTTPException(422, f"{key} ต้องเป็นผู้เข้าประชุมนี้")
    if "approver_id" in fields and fields["approver_id"] != item.approver_id:
        item.approved = False  # เปลี่ยนผู้อนุมัติ ต้องอนุมัติใหม่
    for key, value in fields.items():
        setattr(item, key, value)
    if fields.get("owner_is_all"):
        item.owner_id = None
        item.owner_name_raw = "ทุกคน"
    elif item.owner_id is not None:
        item.owner_is_all = False
        item.owner_name_raw = by_id[item.owner_id].name
    elif item.owner_name_raw == "ทุกคน":
        item.owner_name_raw = ""
    item.edited_by_human = True


def _get_visible_item(db: DB, item_id: int, user) -> ActionItem:
    item = db.scalar(
        select(ActionItem).join(Meeting).where(ActionItem.id == item_id, visible_to(user.id))
    )
    if item is None:
        raise HTTPException(404, "ไม่พบ action item")
    return item


def _get_draft_item(db: DB, item_id: int, user) -> ActionItem:
    item = _get_visible_item(db, item_id, user)
    require_attendee(item.meeting, user)
    if item.status == "confirmed":
        raise HTTPException(409, "action item นี้ยืนยันแล้ว แก้ไขหรือลบไม่ได้")
    return item


@router.patch("/action-items/{item_id}", response_model=ActionItemOut)
def update_action_item(item_id: int, body: ActionItemUpdate, db: DB, user: CurrentUser):
    item = _get_draft_item(db, item_id, user)
    fields = body.model_dump(exclude_unset=True)
    for key in ("task", "owner_is_all", "deadline_text"):
        if key in fields and fields[key] is None:
            raise HTTPException(422, f"{key} เป็น null ไม่ได้")
    apply_fields(item, item.meeting, fields)
    db.commit()
    return item


@router.delete("/action-items/{item_id}", status_code=204)
def delete_action_item(item_id: int, db: DB, user: CurrentUser):
    item = _get_draft_item(db, item_id, user)
    db.delete(item)
    db.commit()
    return Response(status_code=204)


@router.put("/action-items/{item_id}/done", response_model=ActionItemOut)
def set_done(item_id: int, body: DoneUpdate, db: DB, user: CurrentUser):
    item = _get_visible_item(db, item_id, user)
    require_attendee(item.meeting, user)
    item.done = body.done
    db.commit()
    return item


@router.put("/action-items/{item_id}/approved", response_model=ActionItemOut)
def set_approved(item_id: int, body: ApprovedUpdate, db: DB, user: CurrentUser):
    item = _get_visible_item(db, item_id, user)
    if item.approver_id != user.id:
        raise HTTPException(403, "เฉพาะผู้อนุมัติเท่านั้นที่อนุมัติได้")
    item.approved = body.approved
    db.commit()
    return item
