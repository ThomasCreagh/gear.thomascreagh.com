from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import hashlib
import secrets

from database import get_db
import models
import schemas
from auth import verify_password, create_access_token, get_current_user, hash_password
from services.users import find_user_by_email
from mailer import send_password_reset

router = APIRouter(prefix="/auth", tags=["auth"])

RESET_TOKEN_EXPIRE_MINUTES = 60
# Reset emails allowed per account within RESET_RATE_WINDOW.
RESET_RATE_LIMIT = 3
RESET_RATE_WINDOW = timedelta(hours=1)
RESET_BASE_URL = "https://gear.thomascreagh.com/reset.html"


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/login", response_model=schemas.TokenResponse)
def login(request: schemas.LoginRequest, db: Session = Depends(get_db)):
    # Accepts JSON: {"email": "...", "password": "..."}
    user = find_user_by_email(db, request.email)
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=401, detail="Incorrect email or password")

    token = create_access_token({"sub": str(user.id)})

    # Audit log
    log = models.AuditLog(user_id=user.id, action="login",
                          details=f"Login from {user.email}")
    db.add(log)
    db.commit()

    return {"access_token": token}


@router.get("/me", response_model=schemas.UserOut)
def me(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.post("/change-password")
def change_password(
    old_password: str,
    new_password: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_password(old_password, current_user.password_hash):
        raise HTTPException(
            status_code=400, detail="Incorrect current password")
    current_user.password_hash = hash_password(new_password)
    db.commit()
    return {"message": "Password changed"}


@router.post("/forgot-password")
def forgot_password(
    request: schemas.PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    # Same response whether or not the account exists or is rate limited, so
    # this endpoint can't be used to discover which emails have accounts.
    response = {"message": "If that email has an account, a reset link has been sent."}

    user = find_user_by_email(db, request.email)
    if not user:
        return response

    now = datetime.utcnow()
    recent = db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.user_id == user.id,
        models.PasswordResetToken.created_at > now - RESET_RATE_WINDOW,
    ).count()
    if recent >= RESET_RATE_LIMIT:
        return response

    token = secrets.token_urlsafe(32)
    db.add(models.PasswordResetToken(
        user_id=user.id,
        token_hash=_hash_reset_token(token),
        created_at=now,
        expires_at=now + timedelta(minutes=RESET_TOKEN_EXPIRE_MINUTES),
    ))
    db.add(models.AuditLog(user_id=user.id, action="password_reset_requested"))
    db.commit()

    # Send after responding so SMTP time doesn't reveal that the account exists.
    background_tasks.add_task(
        send_password_reset, user.email, f"{RESET_BASE_URL}?token={token}")
    return response


@router.post("/reset-password")
def reset_password(request: schemas.PasswordResetConfirm, db: Session = Depends(get_db)):
    reset = db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.token_hash == _hash_reset_token(request.token)
    ).first()
    now = datetime.utcnow()
    if not reset or reset.used_at or reset.expires_at < now:
        raise HTTPException(
            status_code=400, detail="This reset link is invalid or has expired")

    user = db.get(models.User, reset.user_id)
    user.password_hash = hash_password(request.new_password)
    # Using one link cancels any other outstanding links for the account.
    db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.user_id == user.id,
        models.PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now})
    db.add(models.AuditLog(user_id=user.id, action="password_reset_self"))
    db.commit()
    return {"message": "Password reset"}
