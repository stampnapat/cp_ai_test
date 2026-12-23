# SPEC: เดโมระบบสรุปประชุมผู้บริหาร (CP โครงงาน 7)

เอกสารนี้ส่งให้ CLI coding agent ใช้สร้างระบบ ให้อ่านให้จบก่อนเริ่มเขียนโค้ด และทำตามลำดับใน "ลำดับการสร้าง" ทีละขั้น

## 1. เป้าหมาย

เดโมสำหรับ pitch กับ CP ภายใน 2 สัปดาห์ โดยใช้ข้อมูลสมมติเท่านั้น

ผู้ใช้อัปโหลดไฟล์ transcript การประชุม (`.txt`) แล้วระบบจะ:

1. ใช้ LLM ที่รันบนเครื่อง (Ollama) สรุปการประชุมและดึง action item ออกมา
2. ให้ผู้บริหารตรวจ แก้ไข และกดยืนยัน action item
3. แสดงให้ผู้บริหารแต่ละคนเห็นเฉพาะงานของตัวเอง และเรื่องที่ตัวเองต้องอนุมัติ
4. แสดงเวลาที่ระบบใช้ประมวลผล (จุดขายหลัก: ประหยัดเวลาเลขา)

**ข้อความที่ต้องพูดตอน pitch ได้:** "ข้อมูลไม่ออกนอกองค์กร เพราะ AI รันบนเครื่องเราเอง"

### นอกขอบเขต (ห้ามทำในเดโมนี้)

- แปลงเสียงเป็นข้อความ (ASR) และการต่อกับ Teams หรือ Zoom
- การอ่านกล่องอีเมล และการส่งแจ้งเตือนทุกช่องทาง
- cron หรือ scheduler
- login ด้วยรหัสผ่าน
- LLM บนคลาวด์ทุกเจ้า (ห้ามมี API key ของภายนอก)

## 2. Tech stack

| ส่วน | ใช้ |
|---|---|
| LLM | Ollama บนเครื่อง Mac (M3, RAM 16GB) โมเดล `qwen3:8b` |
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, httpx |
| DB | PostgreSQL 16 ใน Docker (`docker-compose.yml` มีแค่ service นี้) |
| Frontend | React + Vite + TypeScript |
| Test | pytest |

Ollama และ Python รันบนเครื่องโดยตรง ไม่อยู่ใน Docker เพราะ Docker บน Mac ใช้ GPU ไม่ได้

ค่าที่ตั้งได้ผ่าน `.env` (มี `.env.example` ให้):

```
DATABASE_URL=postgresql+psycopg://demo:demo@localhost:5432/meetings
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:8b
```

## 3. โครงสร้าง repo

```
backend/
  app/
    main.py          # FastAPI app, CORS ให้ localhost:5173
    models.py        # SQLAlchemy models
    schemas.py       # Pydantic schemas (รวม schema ที่ส่งให้ LLM)
    llm.py           # เรียก Ollama + retry
    extract.py       # prompt + pipeline สรุปประชุม
    routes/
  alembic/
  seed.py            # สร้างผู้บริหาร 5 คน
  tests/
eval/
  run_eval.py        # วัดผลกับชุดทดสอบ
samples/
  meeting_01.txt
  meeting_01_expected.json
frontend/
docker-compose.yml
README.md            # วิธีรันตั้งแต่เครื่องเปล่า
```

## 4. Data model

```
users
  id, name (เช่น "คุณวิภา"), role (เช่น "CFO")

meetings
  id, title, meeting_date (date), transcript (text),
  summary (text), status: processing | ready | failed,
  processing_seconds (float), created_at

meeting_attendees
  meeting_id, user_id

action_items
  id, meeting_id,
  task (text),
  owner_id (FK users, nullable),
  owner_is_all (bool)              -- true = งานของผู้เข้าประชุมทุกคน
  owner_name_raw (text)            -- ชื่อตามที่ LLM ตอบ เช่น "ทีม HR"
  deadline (date, nullable),
  deadline_text (text)             -- คำตามต้นฉบับ เช่น "วันศุกร์นี้"
  approver_id (FK users, nullable) -- คนที่ต้องอนุมัติเรื่องนี้
  status: draft | confirmed,
  edited_by_human (bool)
```

ความหมายของ owner:

- จับคู่ชื่อได้: `owner_id` = คนนั้น และ `owner_is_all = false`
- "ทุกคน", "ทุกฝ่าย" หรือ "ทุกท่าน": `owner_id = null` และ `owner_is_all = true`
- จับคู่ไม่ได้ (เช่น "ทีม HR"): `owner_id = null` และ `owner_is_all = false` หน้าเว็บแสดง `owner_name_raw` พร้อมป้าย "ยังไม่ระบุคน" และงานนี้ไม่เข้า "งานของฉัน" ของใคร

`meetings` มีคอลัมน์เพิ่ม `error` (text, nullable) ไว้เก็บสาเหตุเมื่อ `failed`

`seed.py` สร้างผู้บริหาร 5 คนตาม `samples/meeting_01.txt` ได้แก่ คุณอนันต์ (CEO), คุณวิภา (CFO), คุณธนา (COO), คุณมาลี (CMO) และคุณปิยะ (CTO)

## 5. กฎการมองเห็น (สำคัญ)

ผู้ใช้ "ปัจจุบัน" ส่งมากับทุก request ใน header `X-User-Id` (เดโมไม่มี login หน้าเว็บมี dropdown เลือกผู้บริหาร)

- **การประชุม:** เห็นได้เมื่อตัวเองเข้าร่วม หรือเป็น approver ของ action item ใดในการประชุมนั้น
- **"งานของฉัน":** action item ที่ `owner_id` = ตัวเอง หรือ `owner_is_all = true` ในการประชุมที่ตัวเองเข้าร่วม
- **"รออนุมัติ":** action item ที่ `approver_id` = ตัวเอง ถ้าคนเดียวกันเป็นทั้ง owner และ approver ให้แสดงในทั้งสองรายการ
- ทั้งสองรายการแสดงเฉพาะการประชุมที่สถานะ `ready` ทั้ง `draft` และ `confirmed`
- เรียกดูข้อมูลที่ไม่มีสิทธิ์ต้องได้ 404 (ไม่ใช่ 403 เพื่อไม่บอกว่ามีข้อมูลนั้นอยู่)
- ไม่มี `X-User-Id` หรือ id ไม่มีอยู่จริง: ได้ 401 ยกเว้น `GET /users` ที่ไม่ต้องใช้ header
- ต้องกรองที่ query ใน backend ห้ามกรองที่ frontend
- ต้องมี test ครอบกฎทุกข้อ

## 6. Pipeline สรุปประชุม

แกนของ pipeline เป็นฟังก์ชันเดียว `extract(transcript, meeting_date, attendee_names) -> ExtractionResult` ที่ไม่แตะ DB ทั้ง API และ eval เรียกฟังก์ชันนี้

1. `POST /meetings` อ่านไฟล์เป็น UTF-8 (ถ้า decode ไม่ได้ตอบ 422) สร้าง meeting สถานะ `processing` แล้วตอบกลับทันที จากนั้นรันขั้น 2–5 ด้วย FastAPI `BackgroundTasks` เป็นฟังก์ชัน sync ที่เปิด DB session ของตัวเอง
2. เรียก Ollama `POST /api/chat` ด้วย httpx (timeout 300 วินาที) โดย:
   - ส่ง `format` เป็น `ExtractionResult.model_json_schema()` (structured output ของ Ollama)
   - ตั้ง `think: false` (qwen3 เป็นโมเดลที่มีโหมดคิด ต้องปิด) `stream: false` และ `options.temperature: 0`
   - ใส่ `meeting_date` และรายชื่อผู้เข้าประชุมใน prompt เพื่อให้แปลงวันแบบ "วันศุกร์นี้" หรือ "สิ้นเดือนนี้" เป็นวันที่จริงได้
3. ตรวจผลด้วย `ExtractionResult.model_validate_json` ถ้าไม่ผ่าน ให้ต่อ messages ด้วยคำตอบเดิม (role assistant) และข้อความ error ของ Pydantic (role user: "แก้ JSON ให้ถูกตาม schema: ...") ลองใหม่ได้อีก 2 ครั้ง ถ้ายังไม่ผ่าน ตั้งสถานะ `failed` และเก็บ error
4. จับคู่ชื่อ owner และ approver กับผู้เข้าประชุม โดยตัดคำว่า "คุณ" และช่องว่างก่อนเทียบ แล้วตั้งค่า owner ตามข้อ 4 ส่วน approver ที่จับคู่ไม่ได้ให้เป็น null
5. บันทึกทุก action item เป็นสถานะ `draft` ตั้งสถานะ meeting เป็น `ready` และเก็บ `processing_seconds` โดยจับเวลาตั้งแต่ขั้น 2 เริ่มจนจบขั้น 5

ตอน server เริ่มทำงาน ให้เปลี่ยน meeting ที่ค้างสถานะ `processing` เป็น `failed` พร้อม error "server restarted"

```python
class ExtractedItem(BaseModel):
    task: str
    owner: str | None              # ชื่อตาม transcript หรือ "ทุกคน"
    deadline: str | None           # "YYYY-MM-DD" หรือ null ถ้าไม่ใช่วันที่แน่นอน
    deadline_text: str             # คำตามต้นฉบับ ถ้าไม่มีให้เป็น ""
    approver: str | None

class ExtractionResult(BaseModel):
    summary: str            # ภาษาไทย 3–5 บรรทัด แต่ละบรรทัดขึ้นต้นด้วย "- " คั่นด้วย \n
    action_items: list[ExtractedItem]
```

ทุก field ต้องมีใน JSON ที่ตอบ (ห้ามใส่ค่า default) แต่ค่าเป็น null ได้ตามที่ระบุ `deadline` รับเป็น string เพราะ grammar ของ Ollama อาจไม่รองรับ format date ตอนบันทึกลง DB ค่อย parse เป็น `date` ถ้า parse ไม่ได้ให้เป็น null

### กฎใน prompt

- ดึงเฉพาะงานที่มีคนรับไปทำ หรือที่ประธานสั่งชัดเจน
- เรื่องที่ที่ประชุมบอกว่า "ไม่ต้องมีมติ" ไม่นับเป็น action item
- `approver` คือคนที่ต้องอนุมัติ ตัวอย่าง: "ทำใบเสนอราคามาให้ผมอนุมัติ" ให้ approver เป็นคนพูด ส่วน "คุณวิภาพิจารณาอนุมัติงบ" ให้ approver เป็นคุณวิภา
- ปีใน transcript อาจเป็น พ.ศ. ให้แปลงเป็น ค.ศ. (ลบ 543)
- ตอบเป็นภาษาไทย

## 7. API

| Method | Path | หน้าที่ |
|---|---|---|
| GET | `/users` | รายชื่อผู้บริหาร (สำหรับ dropdown) |
| POST | `/meetings` | multipart: `file`, `title`, `meeting_date`, `attendee_ids` (ส่งซ้ำหลายครั้ง เช่น `attendee_ids=1&attendee_ids=2`) |
| POST | `/meetings/{id}/retry` | รัน pipeline ใหม่เมื่อสถานะ `failed` |
| GET | `/meetings` | การประชุมที่ผู้ใช้เห็นได้ |
| GET | `/meetings/{id}` | รายละเอียด, summary, action items, `processing_seconds`, status |
| PATCH | `/action-items/{id}` | แก้ task, owner_id, owner_is_all, deadline, deadline_text, approver_id แล้วตั้ง `edited_by_human = true` |
| POST | `/meetings/{id}/action-items` | เพิ่ม action item ที่ AI ตกหล่น (`edited_by_human = true`) |
| DELETE | `/action-items/{id}` | ลบ action item ที่ AI ดึงมาผิด |
| POST | `/meetings/{id}/confirm` | เปลี่ยน action item ที่ยังเป็น `draft` ทุกข้อเป็น `confirmed` ตอบ 200 เสมอ รวมทั้งตอนเรียกซ้ำ |
| GET | `/me/action-items` | "งานของฉัน" ตามกฎข้อ 5 |
| GET | `/me/approvals` | "รออนุมัติ" ตามกฎข้อ 5 |

ผู้ที่แก้ เพิ่ม ลบ หรือยืนยันได้คือผู้เข้าประชุมนั้นเท่านั้น PATCH กับ DELETE ทำได้เฉพาะ action item ที่สถานะ `draft` ถ้าเป็น `confirmed` แล้วให้ตอบ 409 ส่วน action item ที่เพิ่มใหม่เริ่มเป็น `draft` เสมอ และเพิ่มได้ตลอด (กด "ยืนยันทั้งหมด" อีกครั้งเพื่อยืนยัน) ส่วน `owner_id` และ `approver_id` ที่แก้ ต้องเป็นผู้เข้าประชุม ถ้าไม่ใช่ตอบ 422

## 8. หน้าเว็บ

ใช้ react-router และ CSS ธรรมดา ไม่ใช้ UI library ทุกหน้ามี dropdown "ดูในฐานะ: [ชื่อผู้บริหาร]" มุมบนขวา เลือกแล้วเก็บไว้ใน localStorage และส่งเป็น `X-User-Id`

1. **อัปโหลด:** เลือกไฟล์ `.txt` ใส่ชื่อการประชุม วันที่ และติ๊กผู้เข้าประชุม (ติ๊กทุกคนไว้ก่อน)
2. **ผลการประชุม:** ระหว่าง `processing` แสดงตัวโหลดและ poll ทุก 2 วินาที ถ้าเป็น `failed` ให้หยุด poll แสดง error และปุ่ม "ลองใหม่" เมื่อ `ready` แสดง:
   - กล่องตัวเลขใหญ่ "สรุปเสร็จใน X วินาที"
   - สรุปเป็น bullet
   - ตาราง action item: งาน, คนรับผิดชอบ (dropdown มีผู้เข้าประชุมทุกคนกับตัวเลือก "ทุกคน"), deadline, ผู้อนุมัติ แก้ได้ทีละแถว และมีปุ่มเพิ่มแถวกับลบแถว
   - ป้ายต่อแถว: "แก้โดยคน" เมื่อ `edited_by_human = true` ไม่อย่างนั้นแสดง "AI ร่าง" และป้าย "ยืนยันแล้ว" เมื่อ `confirmed`
   - ปุ่ม "ยืนยันทั้งหมด"
3. **งานของฉัน:** รายการเรียงตาม deadline ที่ใกล้ที่สุด รายการที่ไม่มี deadline อยู่ท้ายสุด และแสดงเป็นสีแดงเมื่อเลยวันที่ปัจจุบันจริงแล้ว
4. **รออนุมัติ:** รายการที่ผู้ใช้ต้องอนุมัติ พร้อมลิงก์กลับไปที่การประชุม

ข้อความบนหน้าเว็บเป็นภาษาไทยทั้งหมด

## 9. ชุดทดสอบ (eval)

`eval/run_eval.py` เรียก `extract()` ตรง ๆ (ไม่ผ่าน API และ DB) กับทุกไฟล์ `samples/X.txt` ที่มี `samples/X_expected.json` คู่กัน โดยใช้ `meeting_date` จากไฟล์ expected และรายชื่อผู้เข้าประชุมจากบรรทัด "ผู้เข้าประชุม:" ใน transcript

รูปแบบของไฟล์ expected ตรงกับ `ExtractionResult` และมี field เพิ่มคือ `meeting_date` กับ `must_not_extract` (รายการคำที่ห้ามอยู่ใน task ของ action item ใดเลย)

วิธีจับคู่:

- ทำ owner ให้อยู่ในรูปเดียวกันก่อน (ตัดคำว่า "คุณ" กับช่องว่าง) และถือว่า "ทุกคน", "ทุกฝ่าย", "ทุกท่าน" เป็นค่าเดียวกัน
- คู่ที่นับได้ต้องมี owner ตรงกัน และ `difflib.SequenceMatcher` ratio ของ task (เทียบ string ภาษาไทยดิบ) ≥ 0.5
- จับคู่แบบหนึ่งต่อหนึ่ง โดยเลือกคู่ที่ ratio สูงสุดก่อน
- **recall** = จำนวนคู่ ÷ จำนวนใน expected และ **precision** = จำนวนคู่ ÷ จำนวนที่ระบบดึงมา
- **deadline ถูก** = คู่ที่ deadline ตรงกัน ÷ จำนวนคู่ทั้งหมด (ถ้า expected เป็น null ถือว่าตรงเมื่อระบบตอบ null)
- **approver ถูก:** ทำให้อยู่ในรูปเดียวกันแบบเดียวกับ owner แล้วเทียบ (null ต้องตรงกับ null)
- **เวลาเฉลี่ย** ต่อการประชุม

เป้าหมายของเดโม: recall ≥ 80% และไม่มีคำใน `must_not_extract` ปรากฏใน action item

## 10. ลำดับการสร้าง

ทำทีละขั้น จบแต่ละขั้นต้องผ่านเกณฑ์ก่อนไปขั้นต่อไป

0. **ก่อนเริ่ม:** ไฟล์ `meeting_01.txt` และ `meeting_01_expected.json` ต้องอยู่ใน `samples/` ถ้าอยู่ที่อื่นให้ย้ายเข้าไป (นี่เป็นครั้งเดียวที่แตะโฟลเดอร์ `samples/` ได้)
1. **โครง repo + DB:** `docker compose up -d` แล้ว `alembic upgrade head` กับ `python seed.py` ผ่าน รัน seed ซ้ำแล้วต้องไม่มีผู้ใช้ซ้ำ และตาราง users มี 5 แถว
2. **Pipeline + eval:** `python eval/run_eval.py` รันกับ `meeting_01` ได้และพิมพ์ตัวเลขครบ (ปรับ prompt จนถึงเป้าในข้อ 9)
3. **API + กฎการมองเห็น:** `pytest` ผ่านทั้งหมด รวม test ข้อ 5
4. **หน้าเว็บ:** อัปโหลด `meeting_01.txt` แล้วเห็นผลครบตามข้อ 8 สลับ dropdown เป็นคุณวิภาแล้วเห็นเรื่องอนุมัติงบโปรโมชันในหน้า "รออนุมัติ"
5. **README:** คนที่มีแค่ Mac เปล่ากับ Ollama ทำตามแล้วรันเดโมได้ภายใน 15 นาที

## 11. ข้อห้าม

- ห้ามส่งข้อมูลไปที่ใดนอกจาก `localhost`
- ห้ามแก้เนื้อหาไฟล์ใน `samples/`
- ห้ามใช้ agent framework (LangChain, LangGraph) ในเดโมนี้ ใช้ httpx เรียก Ollama ตรง ๆ
