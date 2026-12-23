from app.main import fail_stuck_meetings
from app.db import SessionLocal
from app.models import Meeting
from tests.conftest import as_user, transcript_with, upload

LLM_RESULT = {
    "summary": "- ยอดขายต่ำกว่าเป้า\n- ของบโปรโมชัน\n- ERP เลื่อน",
    "action_items": [
        {"task": "ทำแผนขนส่ง", "owner": "คุณธนา", "deadline": None, "deadline_text": "ที่ประชุมครั้งหน้า", "approver": None},
        {"task": "อนุมัติงบโปรโมชัน", "owner": "คุณวิภา", "deadline": "2026-12-22", "deadline_text": "วันที่ 22", "approver": "คุณวิภา"},
        {"task": "ใบเสนอราคา vendor", "owner": "ปิยะ", "deadline": "2026-12-31", "deadline_text": "สิ้นเดือนนี้", "approver": "คุณอนันต์"},
        {"task": "ส่งงบปีหน้า", "owner": "ทุกฝ่าย", "deadline": "2027-01-10", "deadline_text": "10 มกรา", "approver": None},
        {"task": "จัดงานเลี้ยง", "owner": "ทีม HR", "deadline": "ไม่แน่ใจ", "deadline_text": "", "approver": "คุณคนนอก"},
    ],
}


def tasks(rows) -> list[str]:
    return [r["task"] for r in rows]


def make_meeting(client, fake_llm, users, attendees=("อนันต์", "วิภา", "ธนา", "มาลี", "ปิยะ"), result=LLM_RESULT):
    fake_llm(result)
    r = upload(client, users[attendees[0]], [users[a] for a in attendees])
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- pipeline ----------


def test_upload_returns_processing_then_pipeline_saves_drafts(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["อนันต์"], list(users.values()))
    assert r.status_code == 201
    assert r.json()["status"] == "processing"

    m = client.get(f"/meetings/{r.json()['id']}", headers=as_user(users["อนันต์"])).json()
    assert m["status"] == "ready"
    assert m["summary"].startswith("- ")
    assert m["processing_seconds"] is not None
    items = {i["task"]: i for i in m["action_items"]}
    assert all(i["status"] == "draft" and not i["edited_by_human"] for i in items.values())

    assert items["ทำแผนขนส่ง"]["owner_id"] == users["ธนา"]
    assert items["ใบเสนอราคา vendor"]["owner_id"] == users["ปิยะ"]  # จับคู่ได้แม้ไม่มี "คุณ"
    assert items["ใบเสนอราคา vendor"]["approver_id"] == users["อนันต์"]
    assert items["ส่งงบปีหน้า"]["owner_is_all"] is True
    assert items["ส่งงบปีหน้า"]["owner_id"] is None
    hr = items["จัดงานเลี้ยง"]
    assert (hr["owner_id"], hr["owner_is_all"], hr["owner_name_raw"]) == (None, False, "ทีม HR")
    assert hr["approver_id"] is None  # approver จับคู่ไม่ได้ → null
    assert hr["deadline"] is None  # parse ไม่ได้ → null
    assert items["อนุมัติงบโปรโมชัน"]["deadline"] == "2026-12-22"


def test_pipeline_receives_attendee_names(client, fake_llm, users):
    state = fake_llm(LLM_RESULT)
    upload(client, users["อนันต์"], [users["อนันต์"], users["วิภา"]])
    assert sorted(state["attendee_names"]) == sorted(["คุณอนันต์", "คุณวิภา"])


def test_owner_not_attending_is_unassigned(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users, attendees=("อนันต์", "วิภา"))
    items = client.get(f"/meetings/{mid}", headers=as_user(users["อนันต์"])).json()["action_items"]
    thana = next(i for i in items if i["task"] == "ทำแผนขนส่ง")
    assert thana["owner_id"] is None and thana["owner_name_raw"] == "คุณธนา"


def test_llm_failure_sets_failed_and_retry_reruns(client, fake_llm, users):
    fake_llm(RuntimeError("ollama down"))
    mid = upload(client, users["อนันต์"], list(users.values())).json()["id"]
    m = client.get(f"/meetings/{mid}", headers=as_user(users["อนันต์"])).json()
    assert m["status"] == "failed" and "ollama down" in m["error"]

    fake_llm(LLM_RESULT)
    r = client.post(f"/meetings/{mid}/retry", headers=as_user(users["อนันต์"]))
    assert r.status_code == 202
    m = client.get(f"/meetings/{mid}", headers=as_user(users["อนันต์"])).json()
    assert m["status"] == "ready" and m["error"] is None and len(m["action_items"]) == 5

    assert client.post(f"/meetings/{mid}/retry", headers=as_user(users["อนันต์"])).status_code == 409


def test_non_utf8_upload_is_422(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["อนันต์"], [users["อนันต์"]], content="ประชุม".encode("tis-620"))
    assert r.status_code == 422


def test_startup_fails_stuck_processing_meetings(client, users):
    with SessionLocal() as db:
        db.add(Meeting(title="ค้าง", meeting_date="2026-12-15", transcript="x", status="processing"))
        db.commit()
    fail_stuck_meetings()
    with SessionLocal() as db:
        m = db.query(Meeting).one()
        assert (m.status, m.error) == ("failed", "server restarted")


# ---------- ผู้เข้าประชุมที่อ่านจากหัวไฟล์ ----------


def attendee_names(client, mid: int, uid: int) -> list[str]:
    m = client.get(f"/meetings/{mid}", headers=as_user(uid)).json()
    return sorted(a["name"] for a in m["attendees"])


def test_attendees_read_from_transcript_header(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    content = transcript_with("คุณอนันต์", "คุณวิภา", "คุณธนา", "คุณมาลี", "คุณปิยะ")
    r = upload(client, users["อนันต์"], content=content)
    assert r.status_code == 201, r.text
    assert attendee_names(client, r.json()["id"], users["อนันต์"]) == sorted(
        ["คุณอนันต์", "คุณวิภา", "คุณธนา", "คุณมาลี", "คุณปิยะ"]
    )


def test_partial_header_gives_exactly_those_attendees(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["อนันต์"], content=transcript_with("คุณอนันต์", "ธนา"))
    assert r.status_code == 201, r.text
    # "ธนา" ไม่มีคำว่า คุณ ก็ยังจับคู่ได้ ส่วนคนที่ไม่อยู่ในบรรทัดไม่ถูกเพิ่ม
    assert attendee_names(client, r.json()["id"], users["อนันต์"]) == ["คุณธนา", "คุณอนันต์"]


def test_unknown_names_in_header_are_ignored(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["อนันต์"], content=transcript_with("คุณอนันต์", "คุณคนนอก"))
    assert r.status_code == 201, r.text
    assert attendee_names(client, r.json()["id"], users["อนันต์"]) == ["คุณอนันต์"]


def test_missing_attendee_line_is_422(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["อนันต์"], content="ประชุมที่ไม่มีหัวรายชื่อ".encode())
    assert r.status_code == 422
    assert "ผู้เข้าประชุม" in r.json()["detail"]


def test_header_with_no_known_name_is_422(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["อนันต์"], content=transcript_with("คุณคนนอก", "คุณใครก็ไม่รู้"))
    assert r.status_code == 422


def test_uploader_not_in_header_is_422(client, fake_llm, users):
    fake_llm(LLM_RESULT)
    r = upload(client, users["มาลี"], content=transcript_with("คุณอนันต์", "คุณวิภา"))
    assert r.status_code == 422
    assert "คุณไม่อยู่ในรายชื่อ" in r.json()["detail"]


# ---------- 401 ----------


def test_users_needs_no_header(client):
    r = client.get("/users")
    assert r.status_code == 200 and len(r.json()) == 5


def test_missing_or_unknown_user_is_401(client):
    for path in ("/meetings", "/me/action-items", "/me/approvals", "/meetings/1"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=as_user(999)).status_code == 401
        assert client.get(path, headers={"X-User-Id": "abc"}).status_code == 401


# ---------- การมองเห็นการประชุม ----------


def test_meeting_visible_to_attendee_and_approver_only(client, fake_llm, users):
    # ปิยะเข้าประชุม, อนันต์เป็น approver แต่ไม่ได้เข้าประชุม, มาลีไม่เกี่ยว
    result = {"summary": "- x", "action_items": [
        {"task": "ใบเสนอราคา", "owner": "คุณปิยะ", "deadline": None, "deadline_text": "", "approver": "คุณอนันต์"}]}
    mid = make_meeting(client, fake_llm, users, attendees=("ปิยะ", "อนันต์"), result=result)
    # ตัดอนันต์ออกจากผู้เข้าประชุมเพื่อให้เห็นได้เพราะเป็น approver อย่างเดียว
    with SessionLocal() as db:
        m = db.get(Meeting, mid)
        m.attendees = [u for u in m.attendees if u.id != users["อนันต์"]]
        db.commit()

    for who in ("ปิยะ", "อนันต์"):
        assert client.get(f"/meetings/{mid}", headers=as_user(users[who])).status_code == 200
        assert [m["id"] for m in client.get("/meetings", headers=as_user(users[who])).json()] == [mid]

    assert client.get(f"/meetings/{mid}", headers=as_user(users["มาลี"])).status_code == 404
    assert client.get("/meetings", headers=as_user(users["มาลี"])).json() == []


def test_unknown_and_forbidden_meeting_look_the_same(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users, attendees=("อนันต์",), result={"summary": "- x", "action_items": []})
    other = as_user(users["มาลี"])
    assert client.get(f"/meetings/{mid}", headers=other).status_code == 404
    assert client.get("/meetings/99999", headers=other).status_code == 404
    for path in (f"/meetings/{mid}/confirm", f"/meetings/{mid}/retry", f"/meetings/{mid}/action-items"):
        assert client.post(path, headers=other, json={"task": "x"}).status_code == 404


def test_hidden_action_item_is_404(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users, attendees=("อนันต์", "ธนา"))
    item_id = client.get(f"/meetings/{mid}", headers=as_user(users["อนันต์"])).json()["action_items"][0]["id"]
    other = as_user(users["มาลี"])
    assert client.patch(f"/action-items/{item_id}", headers=other, json={"task": "x"}).status_code == 404
    assert client.delete(f"/action-items/{item_id}", headers=other).status_code == 404


# ---------- งานของฉัน ----------


def test_my_action_items_rules(client, fake_llm, users):
    make_meeting(client, fake_llm, users, attendees=("อนันต์", "วิภา", "ธนา"))

    thana = tasks(client.get("/me/action-items", headers=as_user(users["ธนา"])).json())
    assert sorted(thana) == sorted(["ทำแผนขนส่ง", "ส่งงบปีหน้า"])  # ของตัวเอง + ของทุกคน

    # มาลีไม่ได้เข้าประชุม: ไม่ได้งาน "ทุกคน"
    assert client.get("/me/action-items", headers=as_user(users["มาลี"])).json() == []

    # งาน "ทีม HR" (ยังไม่ระบุคน) ไม่เข้างานของใครเลย
    for uid in users.values():
        assert "จัดงานเลี้ยง" not in tasks(client.get("/me/action-items", headers=as_user(uid)).json())


def test_my_action_items_sorted_by_deadline_nulls_last(client, fake_llm, users):
    result = {"summary": "- x", "action_items": [
        {"task": "ไม่มีกำหนด", "owner": "คุณธนา", "deadline": None, "deadline_text": "", "approver": None},
        {"task": "ช้า", "owner": "คุณธนา", "deadline": "2027-02-01", "deadline_text": "", "approver": None},
        {"task": "เร็ว", "owner": "คุณธนา", "deadline": "2026-12-20", "deadline_text": "", "approver": None},
    ]}
    make_meeting(client, fake_llm, users, attendees=("ธนา",), result=result)
    rows = client.get("/me/action-items", headers=as_user(users["ธนา"])).json()
    assert tasks(rows) == ["เร็ว", "ช้า", "ไม่มีกำหนด"]
    assert rows[0]["meeting_title"] == "ประชุมทดสอบ"


# ---------- รออนุมัติ ----------


def test_approvals_and_owner_who_is_also_approver(client, fake_llm, users):
    make_meeting(client, fake_llm, users)
    wipa_approvals = tasks(client.get("/me/approvals", headers=as_user(users["วิภา"])).json())
    wipa_work = tasks(client.get("/me/action-items", headers=as_user(users["วิภา"])).json())
    assert wipa_approvals == ["อนุมัติงบโปรโมชัน"]
    assert "อนุมัติงบโปรโมชัน" in wipa_work  # เป็นทั้ง owner และ approver → อยู่ทั้งสองรายการ

    assert tasks(client.get("/me/approvals", headers=as_user(users["อนันต์"])).json()) == ["ใบเสนอราคา vendor"]
    assert client.get("/me/approvals", headers=as_user(users["มาลี"])).json() == []


def test_lists_include_draft_and_confirmed(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users)
    headers = as_user(users["วิภา"])
    assert client.get("/me/approvals", headers=headers).json()[0]["status"] == "draft"
    client.post(f"/meetings/{mid}/confirm", headers=headers)
    assert client.get("/me/approvals", headers=headers).json()[0]["status"] == "confirmed"


def test_lists_only_show_ready_meetings(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users)
    with SessionLocal() as db:
        db.get(Meeting, mid).status = "failed"
        db.commit()
    for uid in users.values():
        assert client.get("/me/action-items", headers=as_user(uid)).json() == []
        assert client.get("/me/approvals", headers=as_user(uid)).json() == []


# ---------- แก้ / เพิ่ม / ลบ / ยืนยัน ----------


def first_item(client, mid, uid, task):
    items = client.get(f"/meetings/{mid}", headers=as_user(uid)).json()["action_items"]
    return next(i for i in items if i["task"] == task)


def test_patch_sets_fields_and_edited_by_human(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users)
    item = first_item(client, mid, users["อนันต์"], "ทำแผนขนส่ง")
    r = client.patch(f"/action-items/{item['id']}", headers=as_user(users["อนันต์"]),
                     json={"task": "ทำแผนขนส่งฉบับใหม่", "deadline": "2027-01-05", "approver_id": users["อนันต์"]})
    assert r.status_code == 200
    body = r.json()
    assert (body["task"], body["deadline"], body["approver_id"], body["edited_by_human"]) == (
        "ทำแผนขนส่งฉบับใหม่", "2027-01-05", users["อนันต์"], True)

    r = client.patch(f"/action-items/{item['id']}", headers=as_user(users["อนันต์"]), json={"owner_is_all": True})
    assert (r.json()["owner_is_all"], r.json()["owner_id"]) == (True, None)
    r = client.patch(f"/action-items/{item['id']}", headers=as_user(users["อนันต์"]),
                     json={"owner_id": users["มาลี"], "owner_is_all": False})
    assert (r.json()["owner_is_all"], r.json()["owner_id"]) == (False, users["มาลี"])


def test_patch_owner_or_approver_must_attend(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users, attendees=("อนันต์", "ธนา"))
    item = first_item(client, mid, users["อนันต์"], "ทำแผนขนส่ง")
    for field in ("owner_id", "approver_id"):
        r = client.patch(f"/action-items/{item['id']}", headers=as_user(users["อนันต์"]), json={field: users["มาลี"]})
        assert r.status_code == 422
    r = client.post(f"/meetings/{mid}/action-items", headers=as_user(users["อนันต์"]),
                    json={"task": "x", "owner_id": users["มาลี"]})
    assert r.status_code == 422


def test_only_attendees_can_change(client, fake_llm, users):
    result = {"summary": "- x", "action_items": [
        {"task": "ใบเสนอราคา", "owner": "คุณปิยะ", "deadline": None, "deadline_text": "", "approver": "คุณอนันต์"}]}
    mid = make_meeting(client, fake_llm, users, attendees=("ปิยะ", "อนันต์"), result=result)
    with SessionLocal() as db:
        m = db.get(Meeting, mid)
        m.attendees = [u for u in m.attendees if u.id != users["อนันต์"]]
        db.commit()
    approver = as_user(users["อนันต์"])  # เห็นได้ แต่ไม่ได้เข้าประชุม
    item_id = first_item(client, mid, users["ปิยะ"], "ใบเสนอราคา")["id"]
    assert client.patch(f"/action-items/{item_id}", headers=approver, json={"task": "y"}).status_code == 403
    assert client.delete(f"/action-items/{item_id}", headers=approver).status_code == 403
    assert client.post(f"/meetings/{mid}/action-items", headers=approver, json={"task": "y"}).status_code == 403
    assert client.post(f"/meetings/{mid}/confirm", headers=approver).status_code == 403


def test_add_and_delete_action_item(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users)
    h = as_user(users["อนันต์"])
    r = client.post(f"/meetings/{mid}/action-items", headers=h, json={"task": "งานที่ AI ตกหล่น", "owner_id": users["มาลี"]})
    assert r.status_code == 201
    new = r.json()
    assert (new["status"], new["edited_by_human"], new["owner_name_raw"]) == ("draft", True, "คุณมาลี")
    assert client.delete(f"/action-items/{new['id']}", headers=h).status_code == 204
    assert all(i["id"] != new["id"] for i in client.get(f"/meetings/{mid}", headers=h).json()["action_items"])


def test_confirm_is_idempotent_and_locks_items(client, fake_llm, users):
    mid = make_meeting(client, fake_llm, users)
    h = as_user(users["อนันต์"])
    r = client.post(f"/meetings/{mid}/confirm", headers=h)
    assert r.status_code == 200
    assert all(i["status"] == "confirmed" for i in r.json()["action_items"])
    assert client.post(f"/meetings/{mid}/confirm", headers=h).status_code == 200

    item_id = r.json()["action_items"][0]["id"]
    assert client.patch(f"/action-items/{item_id}", headers=h, json={"task": "x"}).status_code == 409
    assert client.delete(f"/action-items/{item_id}", headers=h).status_code == 409

    # เพิ่มได้ตลอด และเริ่มเป็น draft จนกดยืนยันอีกครั้ง
    new = client.post(f"/meetings/{mid}/action-items", headers=h, json={"task": "งานเพิ่มหลังยืนยัน"}).json()
    assert new["status"] == "draft"
    statuses = {i["id"]: i["status"] for i in client.post(f"/meetings/{mid}/confirm", headers=h).json()["action_items"]}
    assert statuses[new["id"]] == "confirmed"
