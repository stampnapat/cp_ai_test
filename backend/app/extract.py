"""prompt + pipeline สรุปประชุม: ฟังก์ชัน extract() ไม่แตะ DB (ทั้ง API และ eval เรียกตัวนี้)"""

import calendar
import re
from datetime import date, timedelta

from app.llm import LLMError, chat_json
from app.schemas import DetailedItem, DetailResult, ExtractedItem, Extraction, ExtractionResult, TopicResult

ALL_OWNER_WORDS = {"ทุกคน", "ทุกฝ่าย", "ทุกท่าน"}
THAI_WEEKDAYS = ["จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์"]
THAI_MONTHS = [
    "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
]


def normalize_name(name: str | None) -> str | None:
    """ตัดคำว่า "คุณ" และช่องว่าง; คำว่า ทุกคน/ทุกฝ่าย/ทุกท่าน รวมเป็น "ทุกคน" """
    if name is None:
        return None
    key = name.replace("คุณ", "").replace(" ", "").strip()
    if key in ALL_OWNER_WORDS:
        return "ทุกคน"
    return key or None


def attendees_from_transcript(transcript: str) -> list[str]:
    """ชื่อผู้เข้าประชุมจากบรรทัด "ผู้เข้าประชุม: ..." ตัดวงเล็บตำแหน่งออก (ทั้ง API และ eval เรียกตัวนี้)"""
    for line in transcript.splitlines():
        if line.startswith("ผู้เข้าประชุม:"):
            names = line.split(":", 1)[1].split(",")
            return [re.sub(r"\(.*?\)", "", n).strip() for n in names if n.strip()]
    return []


def _month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def date_reference(meeting_date: date) -> str:
    """ตารางวันที่อ้างอิง ให้ LLM แปลงคำอย่าง "วันศุกร์นี้" เป็นวันที่จริงโดยไม่ต้องคำนวณเอง"""
    lines = [
        f"- วันประชุม (วันนี้) = {meeting_date.isoformat()} "
        f"(วัน{THAI_WEEKDAYS[meeting_date.weekday()]})"
    ]
    week_start = meeting_date - timedelta(days=meeting_date.weekday())
    for offset, label in ((0, "นี้"), (7, "หน้า")):
        for i, weekday in enumerate(THAI_WEEKDAYS):
            d = week_start + timedelta(days=offset + i)
            if d >= meeting_date:
                lines.append(f"- วัน{weekday}{label} = {d.isoformat()}")
    this_end = _month_end(meeting_date)
    next_end = _month_end(this_end + timedelta(days=1))
    lines.append(f"- สิ้นเดือนนี้ = {this_end.isoformat()}")
    lines.append(f"- สิ้นเดือนหน้า = {next_end.isoformat()}")
    first = meeting_date.replace(day=1)
    for i in range(12):
        m = (first.month - 1 + i) % 12 + 1
        y = first.year + (first.month - 1 + i) // 12
        lines.append(f"- เดือน{THAI_MONTHS[m - 1]} ที่ใกล้ที่สุด = ปี {y} (ค.ศ.) เดือน {m:02d}")
    return "\n".join(lines)


SYSTEM_PROMPT = """คุณเป็นเลขานุการที่สรุปการประชุมผู้บริหารเป็นภาษาไทย ตอบเป็น JSON ตาม schema เท่านั้น

summary:
- ภาษาไทย 3 ถึง 5 บรรทัดเท่านั้น (ห้ามเกิน 5 บรรทัด) แต่ละบรรทัดขึ้นต้นด้วย "- " คั่นด้วย \\n
- หนึ่งบรรทัดต่อหนึ่งวาระสำคัญ เขียนสั้น ๆ พร้อมตัวเลขสำคัญ ไม่ต้องลงรายละเอียดว่าใครทำอะไร

action_items (กฎ):
1. ดึงเฉพาะงานที่มีคนรับไปทำ หรือที่ประธานสั่งชัดเจน เป็นงานที่ต้องทำหลังประชุม
2. ถ้าวาระใดประธานบอกว่า "ไม่ต้องมีมติ" หรือแค่ให้ทีมอื่น "ดำเนินการต่อ" ไปตามปกติ ห้ามสร้าง action item จากวาระนั้นเลยแม้แต่ข้อเดียว
3. คำขอ ข้อสงสัย หรือการรายงานสถานะ ไม่ใช่ action item จนกว่าจะมีการสั่งงานหรือรับงาน
4. ถ้าประโยคเดียวสั่งหลายคนทำหลายงาน ให้แยกเป็นหนึ่ง item ต่อหนึ่งงาน
   งานที่ประธานบอกให้ "ทุกคน" หรือ "ทุกฝ่าย" ทำหรือรับทราบเพื่อปฏิบัติ (เช่น ส่งเอกสารภายในวันที่กำหนด) เป็น action item ที่ owner = "ทุกคน" ต้องดึงออกมาเสมอ
5. task: เขียนสั้น ๆ ขึ้นต้นด้วยคำกริยา บอกว่าทำอะไรเรื่องอะไร
6. owner: ชื่อคนที่ต้องทำ เขียนตามรายชื่อผู้เข้าประชุม เช่น "คุณสมชาย" ถ้าเป็นงานของทุกคน/ทุกฝ่ายให้ตอบ "ทุกคน" ถ้าเป็นทีมหรือคนที่ไม่อยู่ในรายชื่อให้เขียนตามที่พูด
7. approver: คนที่มีหน้าที่ "อนุมัติ" เรื่องนี้ ใช้เฉพาะเมื่อมีคำว่าอนุมัติเกี่ยวกับงานนั้นโดยตรง
   - "คุณสมชายทำแผนมาให้ผมอนุมัติ" → owner คุณสมชาย, approver คือคนพูดประโยคนี้
   - "คุณสมหญิงพิจารณาอนุมัติงบ X" → owner คุณสมหญิง และ approver ก็คือคุณสมหญิง (คนที่อนุมัติคือตัวเอง)
   - "ส่งเอกสาร/งบ/รายละเอียดให้คุณสมหญิง หรือให้ฝ่ายการเงิน" → เป็นแค่การส่ง ไม่ใช่การอนุมัติ approver = null
   - งานที่ไม่มีคำว่าอนุมัติ → approver = null
8. deadline_text: คำบอกกำหนดเวลาที่ผูกกับงานนั้นในประโยคเดียวกัน ตามต้นฉบับ เช่น "วันศุกร์นี้", "ที่ประชุมครั้งหน้า" ห้ามยืมกำหนดเวลาของงานอื่น ถ้าไม่มีให้เป็น ""
9. deadline: วันที่ "YYYY-MM-DD" (ค.ศ.) ที่แปลงจาก deadline_text ของงานนั้นเท่านั้น โดยดูตารางวันที่อ้างอิงด้านล่าง
   - "วันที่ N" ที่ไม่บอกเดือน หมายถึงวันที่ N ของเดือนเดียวกับวันประชุม
   - ชื่อเดือนที่ไม่บอกปี หมายถึงเดือนนั้นที่ใกล้ที่สุดหลังวันประชุม (ดูตาราง)
   - ปี พ.ศ. ให้ลบ 543 เป็น ค.ศ.
   - deadline_text ที่ไม่ใช่วันที่แน่นอน เช่น "ที่ประชุมครั้งหน้า" หรือ "เร็ว ๆ นี้" หรือ "" → deadline = null
10. ตอบเป็นภาษาไทย"""


def build_messages(transcript: str, meeting_date: date, attendee_names: list[str]) -> list[dict]:
    user = (
        f"ผู้เข้าประชุม: {', '.join(attendee_names)}\n\n"
        f"ตารางวันที่อ้างอิง:\n{date_reference(meeting_date)}\n\n"
        f"transcript:\n{transcript}"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


# คำที่บอกว่า deadline_text อ้างถึงวันจริง (ตัวเลข ชื่อวัน ชื่อเดือน หรือสิ้นเดือน)
_DATE_HINT = re.compile(
    r"\d|สิ้นเดือน|พรุ่งนี้|วัน(" + "|".join(THAI_WEEKDAYS) + r")|"
    + "|".join(m[:4] for m in THAI_MONTHS)
)
_APPROVE_TASK = re.compile(r"^(พิจารณา)?อนุมัติ")


def _clean(result: ExtractionResult) -> ExtractionResult:
    """กฎที่ตรวจได้แน่นอน ใช้ซ้ำบนคำตอบของ LLM (โมเดล 8B ทำพลาดบ่อยในสองจุดนี้)"""
    for item in result.action_items:
        # deadline ต้องมาจากคำที่อ้างถึงวันจริง ไม่อย่างนั้นเป็นวันที่ที่โมเดลเดาเอง
        if not _DATE_HINT.search(item.deadline_text):
            item.deadline = None
        # งานที่ตัวงานคือ "อนุมัติ ..." คนอนุมัติก็คือคนรับงาน
        if item.owner and _APPROVE_TASK.match(item.task.strip()):
            item.approver = item.owner
    return result


DETAIL_PROMPT = """คุณจะได้ transcript การประชุมและรายการงานที่มีหมายเลขกำกับ ตอบเป็น JSON ตาม schema เท่านั้น
สำหรับงานแต่ละข้อ เขียน detail เป็นภาษาไทย 1 ถึง 3 ประโยค อธิบายที่มาของงานจากบทสนทนาในวาระเดียวกัน
เช่นเกิดปัญหาอะไร ตัวเลขหรืองบประมาณเท่าไร และมีข้อกังวลอะไร
- ห้ามเขียนแค่ทวนชื่องาน คนรับผิดชอบ หรือกำหนดส่ง
- ห้ามนำเรื่องของวาระอื่นมาใส่ ห้ามแต่งหรือเดา
- ถ้าในบทสนทนาไม่มีข้อมูลอื่น ให้ detail เป็น """""


def add_details(transcript: str, items: list[ExtractedItem]) -> list[DetailedItem]:
    """เรียก LLM รอบสองเพื่อเขียนรายละเอียดของแต่ละงาน แยกจากรอบแรกไม่ให้กระทบการดึง action item"""
    detailed = [DetailedItem(**item.model_dump()) for item in items]
    if not detailed:
        return detailed
    numbered = "\n".join(f"{n}. {i.task} (คนรับผิดชอบ: {i.owner or '-'})" for n, i in enumerate(detailed, 1))
    messages = [
        {"role": "system", "content": DETAIL_PROMPT},
        {"role": "user", "content": f"transcript:\n{transcript}\n\nรายการงาน:\n{numbered}"},
    ]
    try:
        result = chat_json(messages, DetailResult)
    except LLMError:
        return detailed  # รายละเอียดเป็นส่วนเสริม ถ้าไม่สำเร็จยังใช้รายการงานได้
    by_number = {t.task_number: t.detail.strip() for t in result.tasks}
    for n, item in enumerate(detailed, 1):
        item.detail = by_number.get(n, "")
    return detailed


TOPIC_PROMPT = """คุณจะได้ transcript การประชุมและหัวข้อการประชุมที่มีหมายเลขกำกับ ตอบเป็น JSON ตาม schema เท่านั้น
สำหรับหัวข้อแต่ละข้อ เขียน detail เป็นภาษาไทย 2 ถึง 4 ประโยค เล่าว่าในวาระนั้นคุยอะไรกัน
เช่นปัญหาหรือที่มา ตัวเลข ข้อกังวล ข้อสรุป และใครต้องทำอะไรต่อ
- ห้ามเขียนแค่ทวนชื่อหัวข้อ
- ห้ามนำเรื่องของวาระอื่นมาใส่ ห้ามแต่งหรือเดา
- ถ้าในบทสนทนาไม่มีข้อมูลอื่น ให้ detail เป็น """""


def split_topics(summary: str) -> list[str]:
    """หัวข้อทีละบรรทัดจาก summary (ต้องตัดแบบเดียวกับหน้าเว็บ เพราะรายละเอียดจับคู่ตามลำดับ)"""
    lines = (re.sub(r"^\s*-\s*", "", line).strip() for line in summary.split("\n"))
    return [line for line in lines if line]


def topic_details(transcript: str, summary: str) -> list[str]:
    """เรียก LLM เขียนรายละเอียดของแต่ละหัวข้อ คืนรายการยาวเท่าจำนวนหัวข้อ"""
    topics = split_topics(summary)
    if not topics:
        return []
    numbered = "\n".join(f"{n}. {t}" for n, t in enumerate(topics, 1))
    messages = [
        {"role": "system", "content": TOPIC_PROMPT},
        {"role": "user", "content": f"transcript:\n{transcript}\n\nหัวข้อ:\n{numbered}"},
    ]
    try:
        result = chat_json(messages, TopicResult)
    except LLMError:
        return [""] * len(topics)  # เป็นส่วนเสริม ถ้าไม่สำเร็จยังใช้สรุปได้
    by_number = {t.topic_number: t.detail.strip() for t in result.topics}
    return [by_number.get(n, "") for n in range(1, len(topics) + 1)]


def extract(transcript: str, meeting_date: date, attendee_names: list[str]) -> Extraction:
    result = _clean(chat_json(build_messages(transcript, meeting_date, attendee_names), ExtractionResult))
    return Extraction(
        summary=result.summary,
        action_items=add_details(transcript, result.action_items),
        topic_details=topic_details(transcript, result.summary),
    )
