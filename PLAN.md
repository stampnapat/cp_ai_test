# PLAN: เดโมสรุปประชุม (SPEC ข้อ 10)

เป้าหมาย: เดโมที่อัปโหลด transcript แล้วได้สรุป + action item จาก Ollama บนเครื่อง ผู้บริหารแต่ละคนเห็นเฉพาะงานของตัวเอง และรันได้จาก Mac เปล่าใน 15 นาที

## ลำดับและ dependency

```
U0 samples      ✅ (อยู่ที่เดิมแล้ว)
U1 repo + DB    ✅
U2 pipeline + eval ✅    ← ต้องมี Ollama + qwen3:8b
U3 API + visibility ✅   ← ต้องมี U1 และ extract() จาก U2 (test mock extract ได้)
U4 frontend ✅           ← ใช้ API contract ด้านล่าง, ทำคู่ขนานกับ U2/U3 ได้, ตรวจจริงหลัง U3
U5 README ✅             ← หลัง U1–U4
```

ไฟล์ที่แต่ละ unit แตะ (ไม่ทับกัน):

| Unit | ไฟล์ |
|---|---|
| U2 | `backend/app/schemas.py` (ส่วน LLM), `backend/app/llm.py`, `backend/app/extract.py`, `eval/run_eval.py`, `backend/tests/test_extract_*.py` |
| U3 | `backend/app/main.py`, `backend/app/routes/*`, `backend/app/pipeline.py`, `backend/app/schemas.py` (ส่วน API), `backend/tests/*` |
| U4 | `frontend/**` เท่านั้น |
| U5 | `README.md` |

## API contract (U3 สร้าง, U4 ใช้)

ทุก request ยกเว้น `GET /users` ต้องมี header `X-User-Id` (ไม่มีหรือไม่พบ → 401) ข้อมูลที่ไม่มีสิทธิ์ → 404

```ts
type User = { id: number; name: string; role: string }
type ActionItem = {
  id: number; meeting_id: number; task: string;
  owner_id: number | null; owner_is_all: boolean; owner_name_raw: string;
  deadline: string | null /* YYYY-MM-DD */; deadline_text: string;
  approver_id: number | null; status: "draft" | "confirmed"; edited_by_human: boolean
}
type MeetingSummary = { id: number; title: string; meeting_date: string;
  status: "processing" | "ready" | "failed"; processing_seconds: number | null; created_at: string }
type MeetingDetail = MeetingSummary & { summary: string | null; error: string | null;
  attendees: User[]; action_items: ActionItem[] }
type MyActionItem = ActionItem & { meeting_title: string; meeting_date: string }
```

| Method | Path | Body | ตอบ |
|---|---|---|---|
| GET | `/users` | | `User[]` |
| POST | `/meetings` | multipart `file`, `title`, `meeting_date`, `attendee_ids` (ซ้ำได้, ไม่ส่งก็ได้) | 201 `MeetingDetail` (status processing); 422 ถ้าไม่ส่ง `attendee_ids` แล้วอ่านผู้เข้าประชุมจากไฟล์ไม่ได้ หรือคนอัปโหลดไม่อยู่ในรายชื่อ |
| POST | `/meetings/{id}/retry` | | 202 `MeetingDetail`; 409 ถ้าไม่ใช่ failed |
| GET | `/meetings` | | `MeetingSummary[]` ใหม่สุดก่อน |
| GET | `/meetings/{id}` | | `MeetingDetail` |
| PATCH | `/action-items/{id}` | JSON บางส่วนของ `task, owner_id, owner_is_all, deadline, deadline_text, approver_id` | `ActionItem`; 409 ถ้า confirmed; 422 ถ้า owner/approver ไม่ใช่ผู้เข้าประชุม |
| POST | `/meetings/{id}/action-items` | JSON `{task, owner_id?, owner_is_all?, deadline?, deadline_text?, approver_id?}` | 201 `ActionItem` |
| DELETE | `/action-items/{id}` | | 204; 409 ถ้า confirmed |
| POST | `/meetings/{id}/confirm` | | 200 `MeetingDetail` |
| GET | `/me/action-items` | | `MyActionItem[]` เรียง deadline ใกล้สุด, null ท้าย |
| GET | `/me/approvals` | | `MyActionItem[]` |

`owner_is_all = true` → backend ตั้ง `owner_id = null` ให้เอง

## U2 Pipeline + eval

- [x] `ExtractionResult`/`ExtractedItem` ตาม SPEC ไม่มี default
- [x] `llm.chat_json()` เรียก `/api/chat` ผ่าน httpx (timeout 300, `think:false`, `stream:false`, `temperature:0`, `format`=schema) + retry 2 ครั้งด้วย error ของ Pydantic
- [x] `extract()` pure ไม่แตะ DB ใส่วันที่ประชุม + ตารางวันอ้างอิง (วันในสัปดาห์นี้/หน้า, สิ้นเดือน) + รายชื่อผู้เข้าประชุมใน prompt
- [x] `eval/run_eval.py` พิมพ์ recall, precision, deadline ถูก, approver ถูก, must_not_extract, เวลาเฉลี่ย
- **ผลที่เห็น:** `python eval/run_eval.py` พิมพ์ตัวเลขครบ
- **ตรวจ:** unit test ของ matcher/normalizer (ไม่ใช้ LLM) + รัน eval จริงกับ Ollama: recall ≥ 80% และ must_not_extract = 0

## U3 API + กฎการมองเห็น

- [x] routes ตาม contract, กรองที่ query ทั้งหมด
- [x] background pipeline เปิด session เอง, startup เปลี่ยน processing → failed "server restarted"
- [x] test DB แยก (`meetings_test`) และ mock `extract()`
- **ผลที่เห็น:** `pytest` ผ่านทั้งหมด
- **ตรวจ:** test ครอบกฎข้อ 5 ทุกข้อ (เห็นประชุมเพราะเข้าร่วม/เป็น approver, งานของฉัน, owner_is_all, ยังไม่ระบุคน, รออนุมัติ, owner=approver, เฉพาะ ready, 404, 401) + ข้อ 7 (409, 422, confirm ซ้ำ) + live: curl อัปโหลด meeting_01 กับ Ollama จริง

## U4 หน้าเว็บ

- [x] Vite + React + TS + react-router, CSS ธรรมดา, ข้อความไทยทั้งหมด
- [x] dropdown "ดูในฐานะ" เก็บ localStorage ส่ง `X-User-Id`
- [x] หน้า อัปโหลด / ผลการประชุม (poll 2 วิ) / งานของฉัน / รออนุมัติ
- **ผลที่เห็น:** `npm run build` ผ่าน
- **ตรวจ live:** ใน browser อัปโหลด meeting_01 → เห็น "สรุปเสร็จใน X วินาที", bullet, ตาราง, ป้าย; สลับเป็นคุณวิภา → "รออนุมัติ" มีงบโปรโมชัน

## U5 README

- [x] จาก Mac เปล่า: Homebrew → Docker Desktop, Ollama, uv, Node → `.env` → compose → migrate → seed → backend → frontend
- **ตรวจ:** ทำตาม README ทีละบรรทัดในโฟลเดอร์ copy ใหม่ (ฐานข้อมูลใหม่) แล้วเดโมทำงาน

## สิ่งที่ยังพิสูจน์ไม่ได้

- เวลา 15 นาทีบน Mac เปล่าจริง (เครื่องนี้ติดตั้งอยู่แล้วบางส่วน; เวลาดาวน์โหลดโมเดล ~5GB ขึ้นกับเน็ต)
- eval มีแค่ 1 ไฟล์ ตัวเลขจึงไม่ได้บอกคุณภาพทั่วไป

## U6 ผู้เข้าประชุมอ่านจากไฟล์ + หน้าว่างที่อธิบายตัวเอง

ผู้ใช้ตัดสินใจเอง หลังลองเดโม

- [x] ย้าย `attendees_from_transcript` เข้า `backend/app/extract.py` ให้ API และ `eval/run_eval.py` ใช้ตัวเดียวกัน
- [x] `POST /meetings` รับ `attendee_ids` แบบไม่บังคับ ถ้าไม่ส่งจะอ่านบรรทัด `ผู้เข้าประชุม:` แล้วจับคู่ผู้ใช้ด้วย `normalize_name`
- [x] หน้าอัปโหลดเอาช่องติ๊กออก อ่านไฟล์ฝั่ง browser แล้วแสดงรายชื่อแบบอ่านอย่างเดียว ปิดปุ่ม "เริ่มสรุป" เมื่อไม่มีชื่อที่ตรง
- [x] หน้า "รออนุมัติ" และ "งานของฉัน" ตอนว่าง อธิบายว่ารายการขึ้นเมื่อไหร่ พร้อมตัวอย่างประโยค และบอกให้สลับ "ดูในฐานะ"
- [x] เมนู "รออนุมัติ" มีตัวเลขจำนวนรายการของคนที่กำลังดูอยู่ ซ่อนเมื่อเป็น 0
- **ผลที่เห็น:** `pytest` ผ่าน 34 ข้อ (เพิ่ม 6 ข้อเรื่องการอ่านรายชื่อจากไฟล์), `npm run build` ผ่าน, `run_eval.py` ยังรันได้หลังย้าย parser
- **ต่างจาก SPEC:** SPEC ข้อ 8.1 ให้ "ติ๊กผู้เข้าประชุม" ที่หน้าอัปโหลด เดโมนี้ไม่มีช่องติ๊กแล้ว เพราะรายชื่ออยู่ในหัวไฟล์ transcript อยู่แล้ว การให้ติ๊กซ้ำเป็นงานที่ผู้ใช้ต้องทำเองโดยไม่ได้อะไรเพิ่ม API ยังรับ `attendee_ids` ได้เหมือนเดิมสำหรับ client ที่อยากกำหนดเอง
