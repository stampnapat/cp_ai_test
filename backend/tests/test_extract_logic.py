"""ส่วนที่ไม่ใช้ LLM ของ pipeline และ eval"""

import sys
from datetime import date
from pathlib import Path

from app.extract import date_reference, normalize_name

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval"))
from run_eval import attendees_from_transcript, match, score  # noqa: E402


def test_normalize_name():
    assert normalize_name("คุณ วิภา") == "วิภา"
    assert normalize_name("วิภา") == "วิภา"
    assert normalize_name("ทุกฝ่าย") == normalize_name("ทุกท่าน") == normalize_name("ทุกคน")
    assert normalize_name(None) is None


def test_date_reference_resolves_relative_days():
    ref = date_reference(date(2026, 12, 15))  # วันอังคาร
    assert "วันศุกร์นี้ = 2026-12-18" in ref
    assert "วันจันทร์หน้า = 2026-12-21" in ref
    assert "สิ้นเดือนนี้ = 2026-12-31" in ref
    assert "เดือนมกราคม ที่ใกล้ที่สุด = ปี 2027" in ref


def item(task, owner, deadline=None, approver=None):
    return {"task": task, "owner": owner, "deadline": deadline, "deadline_text": "", "approver": approver}


def test_match_requires_same_owner_and_ratio():
    expected = [item("ส่งงบประมาณปีหน้า", "ทุกคน")]
    assert len(match(expected, [item("ส่งงบประมาณปีหน้า", "ทุกฝ่าย")])) == 1
    assert match(expected, [item("ส่งงบประมาณปีหน้า", "คุณวิภา")]) == []
    assert match(expected, [item("จัดงานเลี้ยง", "ทุกคน")]) == []


def test_match_is_one_to_one_best_first():
    expected = [item("ทำแผนขนส่งภาคเหนือ", "ธนา"), item("ทำแผนขนส่ง", "ธนา")]
    got = [item("ทำแผนขนส่งภาคเหนือ", "คุณธนา")]
    pairs = match(expected, got)
    assert len(pairs) == 1 and pairs[0][0]["task"] == "ทำแผนขนส่งภาคเหนือ"


def test_score_metrics():
    expected = {
        "action_items": [item("ก ข ค ง", "ธนา", "2026-12-18", "อนันต์"), item("จ ฉ ช ซ", "วิภา")],
        "must_not_extract": ["งานเลี้ยง"],
    }
    got = [item("ก ข ค ง", "ธนา", "2026-12-18", "คุณอนันต์"), item("จัดงานเลี้ยง", "HR")]
    s = score(expected, got)
    assert (s.recall, s.precision, s.deadline_ok, s.approver_ok) == (0.5, 0.5, 1.0, 1.0)
    assert s.forbidden_hits == ["งานเลี้ยง"]


def test_attendees_from_transcript():
    text = "หัวเรื่อง\nผู้เข้าประชุม: คุณอนันต์ (CEO), คุณวิภา (CFO)\n[10:00] ..."
    assert attendees_from_transcript(text) == ["คุณอนันต์", "คุณวิภา"]


def test_clean_drops_guessed_deadline_and_sets_self_approver():
    from app.extract import _clean
    from app.schemas import ExtractionResult

    r = _clean(ExtractionResult.model_validate({"summary": "- x", "action_items": [
        {"task": "ทำแผน", "owner": "คุณธนา", "deadline": "2027-01-15", "deadline_text": "ที่ประชุมครั้งหน้า", "approver": None},
        {"task": "พิจารณาอนุมัติงบ", "owner": "คุณวิภา", "deadline": "2026-12-22", "deadline_text": "วันที่ 22", "approver": "คุณอนันต์"},
        {"task": "ทำใบเสนอราคาให้คุณอนันต์อนุมัติ", "owner": "คุณปิยะ", "deadline": None, "deadline_text": "", "approver": "คุณอนันต์"},
    ]}))
    a, b, c = r.action_items
    assert a.deadline is None
    assert (b.deadline, b.approver) == ("2026-12-22", "คุณวิภา")
    assert c.approver == "คุณอนันต์"


def test_add_details_matches_by_task_number(monkeypatch):
    from app import extract as ex
    from app.schemas import DetailResult, ExtractedItem

    items = [ExtractedItem(task=t, owner=None, deadline=None, deadline_text="", approver=None) for t in ("ก", "ข")]
    reply = DetailResult(tasks=[{"task_number": 2, "detail": " ของข้อสอง "}, {"task_number": 9, "detail": "เกิน"}])
    monkeypatch.setattr(ex, "chat_json", lambda messages, model: reply)
    assert [i.detail for i in ex.add_details("x", items)] == ["", "ของข้อสอง"]


def test_add_details_failure_keeps_items(monkeypatch):
    from app import extract as ex
    from app.llm import LLMError
    from app.schemas import ExtractedItem

    def boom(messages, model):
        raise LLMError("x")

    monkeypatch.setattr(ex, "chat_json", boom)
    items = [ExtractedItem(task="ก", owner=None, deadline=None, deadline_text="", approver=None)]
    assert [(i.task, i.detail) for i in ex.add_details("x", items)] == [("ก", "")]


def test_topic_details_align_with_summary_lines(monkeypatch):
    from app import extract as ex
    from app.schemas import TopicResult

    reply = TopicResult(topics=[{"topic_number": 2, "detail": " ของข้อสอง "}, {"topic_number": 9, "detail": "เกิน"}])
    monkeypatch.setattr(ex, "chat_json", lambda messages, model: reply)
    assert ex.topic_details("x", "- ก\n\n- ข") == ["", "ของข้อสอง"]
