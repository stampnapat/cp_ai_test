from pydantic import BaseModel

# ---- schema ที่ส่งให้ LLM (ห้ามมีค่า default: ทุก field ต้องอยู่ใน JSON) ----


class ExtractedItem(BaseModel):
    task: str
    owner: str | None
    deadline: str | None
    deadline_text: str
    approver: str | None


class ExtractionResult(BaseModel):
    summary: str
    action_items: list[ExtractedItem]


class DetailedItem(ExtractedItem):
    """item หลังเติมรายละเอียดจาก LLM รอบสอง (ไม่อยู่ใน schema รอบแรก)"""

    detail: str = ""


class TaskDetail(BaseModel):
    task_number: int
    detail: str


class DetailResult(BaseModel):
    tasks: list[TaskDetail]


class TopicDetail(BaseModel):
    topic_number: int
    detail: str


class TopicResult(BaseModel):
    topics: list[TopicDetail]


class Extraction(ExtractionResult):
    """ผลรวมของ extract() (ไม่ได้ส่งเป็น schema ให้ LLM)"""

    topic_details: list[str] = []


# ---- schema ของ API ----
from datetime import date as _date, datetime as _datetime  # noqa: E402
from typing import Literal  # noqa: E402

from pydantic import ConfigDict, field_validator  # noqa: E402


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(_ORM):
    id: int
    name: str
    role: str


class ActionItemOut(_ORM):
    id: int
    meeting_id: int
    task: str
    owner_id: int | None
    owner_is_all: bool
    owner_name_raw: str
    deadline: _date | None
    deadline_text: str
    approver_id: int | None
    status: Literal["draft", "confirmed"]
    edited_by_human: bool
    detail: str
    done: bool
    approved: bool


class MyActionItemOut(ActionItemOut):
    meeting_title: str
    meeting_date: _date


class MeetingSummaryOut(_ORM):
    id: int
    title: str
    meeting_date: _date
    status: Literal["processing", "ready", "failed"]
    processing_seconds: float | None
    created_at: _datetime


class MeetingDetailOut(MeetingSummaryOut):
    summary: str | None
    error: str | None
    topic_details: list[str] | None
    attendees: list[UserOut]
    action_items: list[ActionItemOut]


class _ActionItemFields(BaseModel):
    @field_validator("task", check_fields=False)
    @classmethod
    def _task_not_blank(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("task ต้องไม่ว่าง")
        return v.strip() if v is not None else v


class ActionItemUpdate(_ActionItemFields):
    task: str | None = None
    owner_id: int | None = None
    owner_is_all: bool | None = None
    deadline: _date | None = None
    deadline_text: str | None = None
    approver_id: int | None = None


class DoneUpdate(BaseModel):
    done: bool


class ApprovedUpdate(BaseModel):
    approved: bool


class ActionItemCreate(_ActionItemFields):
    task: str
    owner_id: int | None = None
    owner_is_all: bool = False
    deadline: _date | None = None
    deadline_text: str = ""
    approver_id: int | None = None
