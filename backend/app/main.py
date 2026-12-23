from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import update

from app.db import SessionLocal
from app.models import Meeting
from app.routes import action_items, me, meetings, users


def fail_stuck_meetings() -> None:
    with SessionLocal() as db:
        db.execute(
            update(Meeting)
            .where(Meeting.status == "processing")
            .values(status="failed", error="server restarted")
        )
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    fail_stuck_meetings()
    yield


app = FastAPI(title="เดโมสรุปประชุมผู้บริหาร", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
for module in (users, meetings, action_items, me):
    app.include_router(module.router)
