"""Loan emails: requests and the overdue summary to admins, decisions to borrowers.

Each admin chooses which admin emails they receive (User.notify_requests and
User.notify_overdue). Borrowers hear when a request is approved or denied, but
are never emailed about overdue loans; admins decide whether to contact them.
"""

from datetime import timedelta
from sqlalchemy.orm import Session, joinedload

import models
from clock import utcnow
from constants import CLIMBING_LABELS, LOCKER_LABELS, ROLE_LABELS
from mailer import send_loan_decision, send_loan_request, send_overdue_summary


def admin_emails(db: Session, setting: str) -> list[str]:
    """Emails of unlocked admins and developers who have ``setting`` switched on."""
    admins = db.query(models.User).filter(
        models.User.role.in_(["admin", "developer"]),
        getattr(models.User, setting).is_(True),
    ).all()
    return [admin.email for admin in admins if not admin.is_locked]


def borrower_label(user: models.User) -> str:
    return f"{user.name} <{user.email}>" if user.name else user.email


def last_day(loan: models.Loan) -> str:
    # Due dates are midnight at the start of the day after the last booked day.
    return (loan.due_date - timedelta(seconds=1)).strftime("%a %d %b %Y") if loan.due_date else "—"


def item_label(item: models.Item) -> str:
    """Return a concise, recognisable label for an item in an email."""
    label = f"#{item.tag} {item.name}" if item.tag else item.name
    return f"{label} — {item.description}" if item.description else label


def days_overdue(loan: models.Loan) -> str:
    days = (utcnow().date() - (loan.due_date - timedelta(seconds=1)).date()).days
    return f"{days} day{'s' if days != 1 else ''}"


def loan_rows(loan: models.Loan) -> list[tuple[str, str]]:
    if loan.loan_type == "twall":
        # One session at the wall, closed automatically after 24 hours, so a
        # date range would suggest a two-day loan.
        when = ("Date", loan.start_date.strftime("%a %d %b %Y") if loan.start_date else "—")
    else:
        when = ("Dates", f"{loan.start_date.strftime('%a %d %b %Y')} to {last_day(loan)}" if loan.start_date else last_day(loan))
    return [
        ("Type", "Trinity Wall" if loan.loan_type == "twall" else "Outdoor"),
        when,
        ("Lockers", ", ".join(LOCKER_LABELS.get(l, l) for l in loan.lockers or [])),
    ]


def notify_loan_request(db: Session, loan: models.Loan, user: models.User):
    recipients = admin_emails(db, "notify_requests")
    if not recipients:
        return
    rows = [
        ("Borrower", borrower_label(user)),
        ("Account level", ROLE_LABELS.get(user.role, user.role)),
        *loan_rows(loan),
    ]
    if loan.trip:
        rows += [
            ("Where", loan.trip.get("location")),
            ("Who with", loan.trip.get("partners")),
            ("Climbing", ", ".join(CLIMBING_LABELS.get(c, c) for c in loan.trip.get("climbing") or [])),
            ("Notes", loan.trip.get("notes")),
        ]
    for email in recipients:
        send_loan_request(email, borrower_label(user), rows)


def notify_loan_decision(loan: models.Loan, approved: bool):
    if loan.user:
        send_loan_decision(loan.user.email, approved, loan_rows(loan))


def send_overdue_reminders(db: Session, triggered_by: int | None) -> list[str]:
    """Email one summary of every overdue loan to opted-in admins.

    Returns the borrowers' emails (empty when nothing is overdue, in which
    case no email is sent). ``triggered_by`` is None for the daily job.
    """
    overdue_loans = db.query(models.Loan).options(joinedload(models.Loan.user)).filter(
        models.Loan.status == "active",
        models.Loan.due_date < utcnow(),
    ).order_by(models.Loan.due_date).all()
    if not overdue_loans:
        return []

    item_ids = {item_id for loan in overdue_loans for item_id in (loan.item_ids or [])}
    items_by_id = {
        item.id: item for item in db.query(models.Item).filter(models.Item.id.in_(item_ids)).all()
    } if item_ids else {}
    summary = []
    for loan in overdue_loans:
        items = [items_by_id[i] for i in dict.fromkeys(loan.item_ids or []) if i in items_by_id]
        summary.append([
            ("Borrower", borrower_label(loan.user) if loan.user else "?"),
            ("Last day", last_day(loan)),
            ("Overdue by", days_overdue(loan)),
            ("Lockers", ", ".join(LOCKER_LABELS.get(l, l) for l in loan.lockers or [])),
            ("Items", ", ".join(item_label(item) for item in items) or "(no items logged)"),
        ])

    for email in admin_emails(db, "notify_overdue"):
        send_overdue_summary(email, summary)
    borrowers = list(dict.fromkeys(loan.user.email for loan in overdue_loans if loan.user))
    db.add(models.AuditLog(
        user_id=triggered_by,
        action="overdue_summary_sent",
        details=f"Loans {[loan.id for loan in overdue_loans]}",
    ))
    db.commit()
    return borrowers
