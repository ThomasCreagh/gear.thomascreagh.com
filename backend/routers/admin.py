from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload, selectinload
from typing import List

from database import get_db
import models, schemas
from auth import get_admin_user, get_developer_user, generate_password, hash_password
from mailer import send_account_created, send_new_password
from services.notifications import send_overdue_reminders
from services.inventory import latest_locker_codes
from services.users import find_user_by_email, normalise_email

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=List[schemas.UserOut])
def list_users(db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    return db.query(models.User).all()


def check_role_change(admin: models.User, role: str, user: models.User | None = None):
    """Raise unless ``admin`` may give ``user`` (or a new account) ``role``."""
    if role not in models.ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    if user is not None and user.id == admin.id:
        raise HTTPException(status_code=400, detail="You can't change your own role")
    if not admin.is_developer and "developer" in (role, user.role if user else None):
        raise HTTPException(status_code=403, detail="Only developers can grant or remove developer access")


def get_user_or_404(db: Session, user_id: int) -> models.User:
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/users", response_model=schemas.UserOut)
def create_user(new_user: schemas.UserCreate, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    email = normalise_email(str(new_user.email))
    if find_user_by_email(db, email):
        raise HTTPException(status_code=400, detail="Email already exists")
    check_role_change(admin, new_user.role)
    password = generate_password()
    user = models.User(
        email=email,
        name=(new_user.name or "").strip() or None,
        role=new_user.role,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.add(models.AuditLog(user_id=admin.id, action="user_created", details=f"Created: {email} ({new_user.role})"))
    db.commit()
    db.refresh(user)
    send_account_created(email, password)
    return user


@router.put("/users/{user_id}", response_model=schemas.UserOut)
def update_user(user_id: int, update: schemas.UserUpdate, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    user = get_user_or_404(db, user_id)
    if update.email is not None:
        email = normalise_email(str(update.email))
        existing = find_user_by_email(db, email)
        if existing and existing.id != user_id:
            raise HTTPException(status_code=400, detail="Email already exists")
        user.email = email
    if update.name is not None:
        user.name = update.name.strip() or None
    db.add(models.AuditLog(user_id=admin.id, action="user_updated", details=f"User {user_id}"))
    db.commit()
    db.refresh(user)
    return user


@router.put("/users/{user_id}/role", response_model=schemas.UserOut)
def set_role(user_id: int, update: schemas.RoleUpdate, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    user = get_user_or_404(db, user_id)
    check_role_change(admin, update.role, user)
    old_role, user.role = user.role, update.role
    db.add(models.AuditLog(user_id=admin.id, action="role_changed", details=f"User {user_id}: {old_role} → {update.role}"))
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/lock", response_model=schemas.UserOut)
def lock_user(user_id: int, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    user = get_user_or_404(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You can't lock your own account")
    user.is_locked = not user.is_locked
    db.add(models.AuditLog(user_id=admin.id, action="user_locked" if user.is_locked else "user_unlocked", details=f"User {user_id}"))
    db.commit()
    db.refresh(user)
    return user


@router.put("/notifications", response_model=schemas.UserOut)
def update_notifications(settings: schemas.NotificationSettings, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    """Choose which emails the signed-in admin receives."""
    admin.notify_requests = settings.notify_requests
    admin.notify_overdue = settings.notify_overdue
    db.commit()
    db.refresh(admin)
    return admin


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    user = get_user_or_404(db, user_id)
    password = generate_password()
    user.password_hash = hash_password(password)
    db.add(models.AuditLog(user_id=admin.id, action="password_reset", details=f"User {user_id}"))
    db.commit()
    send_new_password(user.email, password)
    return {"message": "New password emailed"}


@router.get("/loans")
def list_loans(active_only: bool = False, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    q = db.query(models.Loan).options(joinedload(models.Loan.user), selectinload(models.Loan.photos))
    if active_only:
        q = q.filter(models.Loan.status.in_(["pending_review", "active"]))
    loans = q.order_by(models.Loan.created_at.desc()).all()
    item_ids = {item_id for loan in loans for item_id in (loan.item_ids or [])}
    items_by_id = {
        item.id: item for item in db.query(models.Item).filter(models.Item.id.in_(item_ids)).all()
    } if item_ids else {}
    result = []
    for loan in loans:
        user = loan.user
        items = [items_by_id.get(i) for i in (loan.item_ids or [])]
        result.append({
            "id": loan.id,
            "user_email": user.email if user else "?",
            "user_id": loan.user_id,
            "item_ids": loan.item_ids,
            "item_names": [i.name for i in items if i],
            "lockers": loan.lockers,
            "due_date": loan.due_date,
            "start_date": loan.start_date,
            "status": loan.status,
            "loan_type": loan.loan_type,
            "trip": loan.trip,
            "created_at": loan.created_at,
            "returned_at": loan.returned_at,
            "photos": [
                {
                    "id": p.id,
                    "locker": p.locker,
                    "photo_type": p.photo_type,
                    "file_path": p.file_path,
                    "uploaded_at": p.uploaded_at,
                }
                for p in loan.photos
            ],
        })
    return result


@router.post("/locker-code")
def update_locker_code(update: schemas.LockerCodeUpdate, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    managed_lockers = tuple(locker for locker in models.LOCKERS if locker != "pad") + ("twall_door",)
    if update.locker not in managed_lockers:
        raise HTTPException(status_code=400, detail="Invalid locker")
    code = update.code.strip()
    if not code:
        raise HTTPException(status_code=400, detail="A locker code is required")
    db.add(models.LockerCode(locker=update.locker, code=code, updated_by=admin.id))
    db.add(models.AuditLog(user_id=admin.id, action="locker_code_updated", details=f"Locker: {update.locker}"))
    db.commit()
    label = "Trinity Wall Door" if update.locker == "twall_door" else models.LOCKER_LABELS[update.locker]
    return {"message": f"{label} code updated"}


@router.get("/locker-code")
def get_locker_codes(db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    result = {}
    lockers = tuple(locker for locker in models.LOCKERS if locker != "pad") + ("twall_door",)
    codes = latest_locker_codes(db, lockers)
    for locker in lockers:
        row = codes.get(locker)
        result[locker] = {"code": row.code if row else None, "updated_at": row.updated_at if row else None}
    return result


@router.get("/audit-log")
def audit_log(limit: int = 100, db: Session = Depends(get_db), developer: models.User = Depends(get_developer_user)):
    logs = db.query(models.AuditLog).order_by(models.AuditLog.timestamp.desc()).limit(limit).all()
    return [{"id": l.id, "user_id": l.user_id, "action": l.action, "details": l.details, "timestamp": l.timestamp} for l in logs]


# --- Notes: shared by admins, e.g. advice for the next gear officer ---

def note_out(note: models.Note) -> schemas.NoteOut:
    editor = note.editor
    return schemas.NoteOut(id=note.id, title=note.title, body=note.body, authors=note.authors,
                           is_public=note.is_public, updated_at=note.updated_at,
                           updated_by_name=(editor.name or editor.email) if editor else None)


def apply_note(db_note: models.Note, note: schemas.NoteIn, admin: models.User):
    title = note.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="A note needs a title")
    db_note.title, db_note.body = title, note.body.strip()
    db_note.authors = note.authors.strip() or None
    db_note.is_public = note.is_public
    db_note.updated_by = admin.id


def get_note_or_404(db: Session, note_id: int) -> models.Note:
    note = db.get(models.Note, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    return note


@router.get("/notes", response_model=List[schemas.NoteOut])
def list_notes(db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    notes = db.query(models.Note).options(joinedload(models.Note.editor)).order_by(models.Note.title).all()
    return [note_out(note) for note in notes]


@router.post("/notes", response_model=schemas.NoteOut)
def create_note(note: schemas.NoteIn, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    db_note = models.Note()
    apply_note(db_note, note, admin)
    db.add(db_note)
    db.flush()
    db.add(models.AuditLog(user_id=admin.id, action="note_created",
                           details=f"Note {db_note.id}: {db_note.title} ({'public' if db_note.is_public else 'private'})"))
    db.commit()
    db.refresh(db_note)
    return note_out(db_note)


@router.put("/notes/{note_id}", response_model=schemas.NoteOut)
def update_note(note_id: int, note: schemas.NoteIn, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    db_note = get_note_or_404(db, note_id)
    apply_note(db_note, note, admin)
    db.add(models.AuditLog(user_id=admin.id, action="note_updated",
                           details=f"Note {note_id}: {db_note.title} ({'public' if db_note.is_public else 'private'})"))
    db.commit()
    db.refresh(db_note)
    return note_out(db_note)


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    db_note = get_note_or_404(db, note_id)
    db.add(models.AuditLog(user_id=admin.id, action="note_deleted", details=f"Note {note_id}: {db_note.title}"))
    db.delete(db_note)
    db.commit()
    return {"message": "Note deleted"}


@router.post("/check-overdue")
def check_overdue(db: Session = Depends(get_db), admin: models.User = Depends(get_admin_user)):
    borrowers = send_overdue_reminders(db, admin.id)
    return {"borrowers": borrowers, "count": len(borrowers)}
