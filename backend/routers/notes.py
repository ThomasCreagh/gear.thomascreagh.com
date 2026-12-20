"""Notes members can read. Admins write them in the admin panel (routers/admin.py)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List

from database import get_db
import models
import schemas
from auth import get_current_user

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("", response_model=List[schemas.PublicNoteOut])
def list_public_notes(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return db.query(models.Note).filter(models.Note.is_public.is_(True)).order_by(models.Note.title).all()
