from fastapi import APIRouter
from sqlalchemy import select

from app.deps import DB
from app.models import User
from app.schemas import UserOut

router = APIRouter()


@router.get("/users", response_model=list[UserOut])
def list_users(db: DB):
    return db.scalars(select(User).order_by(User.id)).all()
