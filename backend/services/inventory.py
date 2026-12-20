"""Batch inventory queries shared by loan and administration workflows."""

from sqlalchemy import func
from sqlalchemy.orm import Session

import models


def latest_locker_codes(db: Session, lockers):
    latest_ids = db.query(func.max(models.LockerCode.id)).filter(
        models.LockerCode.locker.in_(lockers)
    ).group_by(models.LockerCode.locker)
    return {
        row.locker: row
        for row in db.query(models.LockerCode).filter(
            models.LockerCode.id.in_(latest_ids)
        ).all()
    }


def held_item_ids(db: Session) -> set[int]:
    """Items logged on any active loan."""
    return {
        item_id
        for (ids,) in db.query(models.Loan.item_ids).filter(models.Loan.status == "active")
        for item_id in ids or []
    }


def refresh_availability(db: Session, item_ids):
    """Make each item available only when no active loan holds it.

    Used instead of marking a loan's items available, so an item that somehow
    ended up on two loans stays out until both are returned.
    """
    ids = set(item_ids or [])
    if not ids:
        return
    db.flush()  # sessions don't autoflush; the query must see the loan's new status
    held = held_item_ids(db)
    set_items_available(db, ids - held, True)
    set_items_available(db, ids & held, False)


def set_items_available(db: Session, item_ids, available: bool):
    ids = set(item_ids or [])
    if ids:
        db.query(models.Item).filter(models.Item.id.in_(ids)).update(
            {models.Item.available: available}, synchronize_session="fetch"
        )
