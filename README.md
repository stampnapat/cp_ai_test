# เดโมสรุปประชุมผู้บริหาร

อัปโหลด transcript การประชุม (`.txt`) แล้ว AI ที่รันบนเครื่องนี้ (Ollama + `qwen3:8b`) จะสรุปประชุมและดึง action item ให้ผู้บริหารตรวจ แก้ และยืนยัน ผู้บริหารแต่ละคนเห็นเฉพาะงานของตัวเองและเรื่องที่ต้องอนุมัติ

**ข้อมูลไม่ออกนอกองค์กร เพราะ AI รันบนเครื่องเราเอง** ระบบเรียกแค่ `localhost` และไม่มี API key ของภายนอก

| ส่วน | ที่อยู่ |
|---|---|
| หน้าเว็บ | http://localhost:5173 |
| API (FastAPI) | http://localhost:8010 (เอกสาร API ที่ `/docs`) |
| PostgreSQL 16 (Docker) | `localhost:${DB_PORT}` ค่าเริ่มต้น 5432 |
| Ollama | http://localhost:11434 |

## รันจาก Mac เปล่า (~15 นาที ส่วนใหญ่คือเวลาดาวน์โหลดโมเดล 5.2 GB)

ต้องใช้ Mac Apple Silicon, RAM 16 GB, ที่ว่างดิสก์ราว 10 GB

### 1. ติดตั้งเครื่องมือ (ครั้งเดียว)

```bash
# Homebrew (ข้ามถ้ามีแล้ว)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

brew install ollama uv node
brew install --cask docker
open -a Docker                 # เปิด Docker Desktop แล้วรอจนไอคอนขึ้นว่า running

brew services start ollama     # ให้ Ollama รันเป็น service
ollama pull qwen3:8b           # ดาวน์โหลดโมเดล (นานที่สุดในขั้นนี้)
```

ถ้าติดตั้ง Ollama จากแอปบน ollama.com อยู่แล้ว ไม่ต้องติดตั้งซ้ำ แค่เปิดแอปแล้ว `ollama pull qwen3:8b`

### 2. ตั้งค่าและฐานข้อมูล

```bash
cd cp-demo
cp .env.example .env
```

ถ้าพอร์ต 5432 ถูกใช้อยู่แล้ว (เช็คด้วย `lsof -iTCP:5432 -sTCP:LISTEN`) ให้แก้ใน `.env` ทั้งสองบรรทัด เช่น `DB_PORT=5435` และ `DATABASE_URL=...@localhost:5435/meetings`

```bash
docker compose up -d --wait    # PostgreSQL 16

cd backend
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
alembic upgrade head
python seed.py                 # สร้างผู้บริหาร 5 คน (รันซ้ำได้ ไม่สร้างซ้ำ)
```

### 3. เปิด backend (หน้าต่าง terminal ที่ 1)

```bash
cd cp-demo/backend
source .venv/bin/activate
uvicorn app.main:app --port 8010
```

### 4. เปิดหน้าเว็บ (หน้าต่าง terminal ที่ 2)

```bash
cd cp-demo/frontend
npm install
npm run dev
```

เปิด http://localhost:5173

## ลองเดโม

1. หน้า **อัปโหลด**: เลือก `samples/meeting_01.txt` ระบบอ่านบรรทัด `ผู้เข้าประชุม:` จากไฟล์แล้วแสดงรายชื่อให้ดู ไม่ต้องติ๊กเอง ตรวจชื่อการประชุม (เติมจากบรรทัดแรกของไฟล์ให้แล้ว) ใส่วันที่ `15/12/2026` แล้วกด "เริ่มสรุป"
2. รอราว 40–60 วินาที (ครั้งแรกนานกว่านี้เพราะต้องโหลดโมเดลเข้าหน่วยความจำ) จะเห็น "สรุปเสร็จใน X วินาที" สรุปเป็น bullet และตาราง action item
3. แก้ไขแถว กด "บันทึก" แล้วป้ายจะเป็น "แก้โดยคน" เพิ่มหรือลบแถวได้ จากนั้นกด "ยืนยันทั้งหมด"
4. มุมบนขวา เปลี่ยน "ดูในฐานะ" เป็น **คุณวิภา** แล้วเปิดหน้า **รออนุมัติ** จะเห็นเรื่องอนุมัติงบโปรโมชันภาคเหนือ และเห็นตัวเลขจำนวนรายการบนเมนู "รออนุมัติ"
5. เปลี่ยน "ดูในฐานะ" เป็น **คุณมาลี** หน้า **รออนุมัติ** จะว่าง พร้อมคำอธิบายว่ารายการขึ้นเมื่อไหร่ ไฟล์ตัวอย่างนี้ไม่มีใครสั่งให้คุณมาลีอนุมัติอะไร
6. หน้าแรก **สรุปการประชุม** (กด **สรุปประชุม** มุมซ้ายบน) และหน้า **รออนุมัติ** จัดกลุ่มตามวันประชุม วันล่าสุดอยู่บนสุด และค้นหาได้จากช่องค้นหา

### ผู้เข้าประชุมมาจากไหน

ไฟล์ transcript ต้องมีบรรทัดขึ้นต้นว่า `ผู้เข้าประชุม:` แล้วตามด้วยชื่อคั่นด้วยจุลภาค วงเล็บตำแหน่งใส่ได้ ระบบจะตัดออกเอง

```
ผู้เข้าประชุม: คุณอนันต์ (CEO), คุณวิภา (CFO), คุณธนา (COO), คุณมาลี (CMO), คุณปิยะ (CTO)
```

ชื่อที่ไม่มีในระบบจะถูกข้าม ถ้าไม่มีบรรทัดนี้ หรือไม่มีชื่อไหนตรงกับผู้ใช้ในระบบเลย ระบบตอบ 422 และถ้าคนที่อัปโหลดไม่อยู่ในรายชื่อก็ตอบ 422 เช่นกัน เพราะจะเปิดดูการประชุมที่ตัวเองไม่ได้เข้าไม่ได้

## ทดสอบ

```bash
cd cp-demo/backend && source .venv/bin/activate

pytest                        # API + กฎการมองเห็น (ใช้ DB meetings_test แยก และไม่เรียก Ollama)

cd .. && python eval/run_eval.py   # วัดผล AI กับ samples/ (เรียก Ollama จริง ~40–80 วินาที/ไฟล์)
```

`run_eval.py` พิมพ์ recall, precision, deadline ถูก, approver ถูก, คำต้องห้ามที่หลุด และเวลาเฉลี่ย เป้าของเดโมคือ recall ≥ 80% และไม่มีคำใน `must_not_extract` หลุด เพิ่มชุดทดสอบได้โดยวาง `samples/X.txt` คู่กับ `samples/X_expected.json`

## โครงสร้าง

```
backend/app/
  extract.py     prompt + extract() (ไม่แตะ DB; API และ eval ใช้ตัวเดียวกัน)
  llm.py         เรียก Ollama /api/chat (structured output) + retry 2 ครั้ง
  pipeline.py    รัน extract() ใน background แล้วบันทึกลง DB
  deps.py        X-User-Id และกฎการมองเห็น (กรองใน SQL)
  routes/        API ตาม SPEC ข้อ 7
backend/alembic/ migration
backend/seed.py  ผู้บริหาร 5 คน
backend/tests/   pytest
eval/run_eval.py วัดผล
frontend/        React + Vite + TypeScript
```

## แก้ปัญหา

| อาการ | ทำอย่างไร |
|---|---|
| การประชุมขึ้น "failed" ว่าเรียก Ollama ไม่สำเร็จ | `brew services start ollama` แล้ว `ollama list` ต้องเห็น `qwen3:8b` จากนั้นกด "ลองใหม่" |
| หน้าเว็บขึ้น "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้" | backend ยังไม่รันที่พอร์ต 8010 ถ้าต้องใช้พอร์ตอื่น ให้รัน frontend ด้วย `VITE_API_URL=http://localhost:<พอร์ต> npm run dev` |
| `docker compose` ต่อไม่ได้ | เปิด Docker Desktop ให้ขึ้น running ก่อน |
| `alembic` ต่อ DB ไม่ได้ | เช็คว่า `DB_PORT` กับพอร์ตใน `DATABASE_URL` ใน `.env` ตรงกัน |
| ปิด server ระหว่างประมวลผล | ตอนเปิดใหม่ การประชุมที่ค้างจะเป็น "failed" (server restarted) กด "ลองใหม่" ได้ |

ล้างข้อมูลทั้งหมด: `docker compose down -v`
