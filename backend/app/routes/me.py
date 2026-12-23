from sqlalchemy import or_, select

from fastapi import APIRouter

from app.deps import DB, CurrentUser, attended_by
from app.models import ActionItem, Meeting
from app.schemas import ActionItemOut, MyActionItemOut

router = APIRouter(prefix="/me")


def _rows(db: DB, condition) -> list[MyActionItemOut]:
    rows = db.execute(
        select(ActionItem, Meeting.title, Meeting.meeting_date)
        .join(Meeting)
        .where(Meeting.status == "ready", condition)
        .order_by(ActionItem.deadline.asc().nulls_last(), ActionItem.id)
    ).all()
    return [
        MyActionItemOut(
            **ActionItemOut.model_validate(item).model_dump(), meeting_title=title, meeting_date=d
        )
        for item, title, d in rows
    ]


@router.get("/action-items", response_model=list[MyActionItemOut])
def my_action_items(db: DB, user: CurrentUser):
    mine = or_(
        ActionItem.owner_id == user.id,
        ActionItem.owner_is_all.is_(True) & ActionItem.meeting_id.in_(attended_by(user.id)),
    )
    return _rows(db, mine)


@router.get("/approvals", response_model=list[MyActionItemOut])
def my_approvals(db: DB, user: CurrentUser):
    return _rows(db, ActionItem.approver_id == user.id)
