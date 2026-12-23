"""สร้างผู้บริหาร 5 คนตาม samples/meeting_01.txt (รันซ้ำได้ ไม่สร้างซ้ำ)"""

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User

EXECUTIVES = [
    ("คุณอนันต์", "CEO"),
    ("คุณวิภา", "CFO"),
    ("คุณธนา", "COO"),
    ("คุณมาลี", "CMO"),
    ("คุณปิยะ", "CTO"),
]


def seed() -> None:
    with SessionLocal() as db:
        existing = {u.name: u for u in db.scalars(select(User))}
        for name, role in EXECUTIVES:
            if name in existing:
                existing[name].role = role
            else:
                db.add(User(name=name, role=role))
        db.commit()
        count = len(db.scalars(select(User)).all())
    print(f"seed เสร็จ: ตาราง users มี {count} แถว")


if __name__ == "__main__":
    seed()
