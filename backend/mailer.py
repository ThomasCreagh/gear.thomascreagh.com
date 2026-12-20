import logging
import smtplib
from concurrent.futures import ThreadPoolExecutor
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from html import escape

from config import read_secret

logger = logging.getLogger("uvicorn.error")

# An empty SMTP_HOST turns email off (tests and local development).
SMTP_HOST = read_secret("SMTP_HOST", "localhost")
SMTP_PORT = int(read_secret("SMTP_PORT", "587"))
SMTP_USER = read_secret("SMTP_USER", "gear@thomascreagh.com")
SMTP_PASS = read_secret("SMTP_PASS", "")
SITE_URL = "https://gear.thomascreagh.com"

# Send in the background so requests never wait on the mail server.
_outbox = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mail")


def _deliver(to: str, subject: str, body: str):
    msg = MIMEMultipart()
    msg["From"] = SMTP_USER
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "html"))
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, to, msg.as_string())
    except Exception:
        # Logged rather than emailed to developers: the mail server is what failed.
        logger.exception("Email to %s failed: %s", to, subject)


def send_email(to: str, subject: str, body: str):
    if not SMTP_HOST:
        logger.info("Email disabled, not sending to %s: %s", to, subject)
        return
    _outbox.submit(_deliver, to, subject, body)


def send_account_created(email: str, password: str):
    send_email(email, "Your Gear Account", f"""
        <p>Your account at <a href="{SITE_URL}">gear.thomascreagh.com</a> has been created.</p>
        <p><b>Email:</b> {escape(email)}<br><b>Password:</b> {escape(password)}</p>
        <p>Log in, then read <a href="{SITE_URL}/about.html">How It Works</a> to see how borrowing and returning gear works.
        If you ever need a new password, use <b>Forgot password?</b> on the login page.</p>
    """)


def send_new_password(email: str, password: str):
    send_email(email, "Your new Gear password", f"""
        <p>Your password at <a href="{SITE_URL}">gear.thomascreagh.com</a> has been reset.</p>
        <p><b>Email:</b> {escape(email)}<br><b>New password:</b> {escape(password)}</p>
        <p>Your old password no longer works. If you weren't expecting this, talk to Tom.</p>
    """)


def send_password_reset(email: str, link: str):
    send_email(email, "Reset your Gear password", f"""
        <p>Someone asked for a new password for your account at gear.thomascreagh.com.</p>
        <p><a href="{escape(link)}">Get a new password</a></p>
        <p>This link works once and expires in an hour. Your current password keeps working until you use it.
        If you didn't ask for this, you can ignore this email.</p>
    """)


def details_table(rows: list[tuple[str, str]]) -> str:
    """Label/value rows as an HTML table; values are escaped here."""
    cells = "".join(
        f"<tr><th align='left' style='padding-right:1em'>{label}</th><td>{escape(value or '—')}</td></tr>"
        for label, value in rows)
    return f"<table>{cells}</table>"


def send_loan_request(to: str, borrower: str, rows: list[tuple[str, str]]):
    send_email(to, f"Gear request from {borrower}", f"""
        <p>A loan is waiting for approval.</p>
        {details_table(rows)}
        <p><a href="{SITE_URL}/admin.html">Open the admin panel</a> to approve or deny it.</p>
    """)


def send_loan_decision(to: str, approved: bool, rows: list[tuple[str, str]]):
    # Codes are left out on purpose: they're shown on the site, not in inboxes.
    if approved:
        subject, message = "Your gear request was approved", \
            (f'<p>Your request was approved. <a href="{SITE_URL}/myloans.html">Open My Loans</a> to see your codes.</p>'
             "<p>Log each item you take on the loan, and return everything on time.</p>")
    else:
        subject, message = "Your gear request was denied", \
            "<p>Your request was denied. Talk to Tom if you'd like to know why.</p>"
    send_email(to, subject, f"""
        {message}
        {details_table(rows)}
    """)


def send_overdue_summary(to: str, loans: list[list[tuple[str, str]]]):
    sections = "<hr>".join(details_table(rows) for rows in loans)
    send_email(to, f"Overdue gear: {len(loans)} loan{'s' if len(loans) != 1 else ''}", f"""
        <p>These loans are past their due date. Contact the borrowers if appropriate.</p>
        {sections}
        <p><a href="{SITE_URL}/admin.html">Open the admin panel</a></p>
    """)


def send_error_report(to: str, summary: str, details: str):
    send_email(to, f"Gear site error: {summary[:80]}", f"""
        <p>The gear site hit an unexpected error.</p>
        <pre style="white-space:pre-wrap">{escape(details)}</pre>
    """)
