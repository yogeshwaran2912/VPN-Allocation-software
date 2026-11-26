"""Allocation confirmation emails sent through Gmail SMTP.

Gmail requires an App Password (Google Account > Security > 2-Step
Verification > App passwords); the normal Gmail password is rejected.
"""
import html
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr

import config
from services import date_utils, secret_store
from services.allocation_service import AllocationService
from services.settings_service import SettingsService
from services.validation import validate_gmail

KIND_NEW = "new"
KIND_UPDATED = "updated"

EMAIL_SENT = "Sent"
EMAIL_FAILED = "Failed"
EMAIL_NOT_SENT = "Not sent"
EMAIL_PENDING = "Pending"

KEYS = {
    "enabled": "email_enabled",
    "sender": "email_sender",
    "password": "email_password",
    "sender_name": "email_sender_name",
    "smtp_host": "email_smtp_host",
    "smtp_port": "email_smtp_port",
    "send_on_update": "email_send_on_update",
}


@dataclass
class EmailSettings:
    enabled: bool = False
    sender: str = ""
    app_password: str = ""
    sender_name: str = config.COMPANY_NAME
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    send_on_update: bool = True

    @property
    def ready(self):
        return self.enabled and bool(self.sender) and bool(self.app_password)


def load_email_settings(db):
    s = SettingsService(db)
    defaults = EmailSettings()
    try:
        port = int(s.get(KEYS["smtp_port"], defaults.smtp_port))
    except ValueError:
        port = defaults.smtp_port
    return EmailSettings(
        enabled=s.get(KEYS["enabled"], "0") == "1",
        sender=s.get(KEYS["sender"], ""),
        app_password=secret_store.unprotect(s.get(KEYS["password"], "")),
        sender_name=s.get(KEYS["sender_name"], defaults.sender_name),
        smtp_host=s.get(KEYS["smtp_host"], defaults.smtp_host),
        smtp_port=port,
        send_on_update=s.get(KEYS["send_on_update"], "1") == "1",
    )


def validate_email_settings(settings):
    errors = []
    if settings.enabled:
        sender_error = validate_gmail(settings.sender)
        if sender_error:
            errors.append(sender_error.replace("Gmail ID", "Sender Gmail ID"))
        if not settings.app_password:
            errors.append("App Password is required to send email.")
    if not settings.smtp_host.strip():
        errors.append("SMTP server is required.")
    if not 1 <= int(settings.smtp_port) <= 65535:
        errors.append("SMTP port must be between 1 and 65535.")
    return errors


def save_email_settings(db, settings):
    s = SettingsService(db)
    s.set(KEYS["enabled"], "1" if settings.enabled else "0")
    s.set(KEYS["sender"], settings.sender.strip())
    s.set(KEYS["password"], secret_store.protect(settings.app_password))
    s.set(KEYS["sender_name"], settings.sender_name.strip() or config.COMPANY_NAME)
    s.set(KEYS["smtp_host"], settings.smtp_host.strip())
    s.set(KEYS["smtp_port"], str(int(settings.smtp_port)))
    s.set(KEYS["send_on_update"], "1" if settings.send_on_update else "0")


# --------------------------------------------------------------------- message
NOT_SET = "Will be shared by the lab admin"


def booking_details(a):
    """Every booking detail sent to the candidate (email and WhatsApp)."""
    fmt = date_utils.format_display_date
    has_exam = bool(getattr(a, "exam_date", None))
    exam = fmt(a.exam_date) if has_exam else "Not scheduled"
    return [
        ("Booking ID", f"#{a.id}"),
        ("Candidate Name", a.candidate_name),
        ("Phone Number", a.phone),
        ("Gmail ID", a.gmail),
        ("Course", a.course),
        ("Category", a.category_name),
        ("Machine", a.pc_label),
        ("PC IP Address", a.ip_address),
        ("Username", getattr(a, "pc_username", "") or NOT_SET),
        ("Password", getattr(a, "pc_password", "") or NOT_SET),
        ("Shift", a.shift_label),
        ("Starting Date", fmt(a.starting_date)),
        # Pre-V3 bookings used the ending date as the exam date.
        ("Ending Date" if has_exam else "Exam / Ending Date", fmt(a.ending_date)),
        ("Exam Date", exam),
    ]


def allocation_text(a, sender_name, kind=KIND_NEW):
    """(subject, plain text) of the booking email."""
    action = "Updated" if kind == KIND_UPDATED else "Confirmed"
    intro = ("Your lab slot details have been updated."
             if kind == KIND_UPDATED else "Your lab slot has been booked successfully.")
    from services import vpn_docs
    text = "\n".join(
        [f"Dear {a.candidate_name},", "", intro, ""]
        + [f"{label}: {value}" for label, value in booking_details(a)]
        + ["", vpn_docs.message_line(a)]
        + ["", "Please use this machine during your shift every day from the Starting Date "
               "to the Ending Date. Keep your login details private.", "", "Regards,", sender_name]
    )
    subject = f"{config.COMPANY_NAME}: Lab slot {action} – {a.course} – Shift {a.shift_number}"
    return subject, text


# ------------------------------------------------------ Gmail in the browser
# No App Password / SMTP needed: Gmail opens in the browser (signed in with the
# office Gmail) with the email already written; staff click Send.
GMAIL_OPENED = "Opened in Gmail"


def gmail_web_ready(settings):
    return bool(settings.sender) and not validate_gmail(settings.sender)


def gmail_compose_url(sender, to, subject, body):
    from urllib.parse import urlencode
    query = {"view": "cm", "fs": "1", "to": to, "su": subject, "body": body}
    if sender:
        query["authuser"] = sender  # opens the office Gmail account, not another signed-in one
    return "https://mail.google.com/mail/?" + urlencode(query)


def allocation_gmail_url(a, settings, kind=KIND_NEW):
    subject, text = allocation_text(a, settings.sender_name, kind)
    return gmail_compose_url(settings.sender, a.gmail, subject, text)


def build_allocation_email(allocation, settings, kind=KIND_NEW):
    a = allocation
    action = "Updated" if kind == KIND_UPDATED else "Confirmed"
    from services import vpn_docs
    details = booking_details(a)
    intro = ("Your lab slot details have been updated."
             if kind == KIND_UPDATED else "Your lab slot has been booked successfully.")
    _, text = allocation_text(a, settings.sender_name, kind)

    title = f"Lab slot {action.lower()}"
    msg = _branded_message(
        settings, a.gmail, f"{config.COMPANY_NAME}: Lab slot {action} – {a.course} – Shift {a.shift_number}",
        text, title, a.candidate_name, intro, details,
        "Please use this machine during your shift every day from the Starting Date to the Ending Date. "
        "Your booking slip (PDF) is attached. Keep your login details private. "
        + vpn_docs.message_line(a))
    attach_vpn_document(msg, a)
    return msg


def attach_vpn_document(msg, allocation):
    """Attach the course's VPN connection document (.docx). False if the file is missing."""
    from services import vpn_docs
    path = vpn_docs.document_path(allocation)
    if path is None:
        return False
    try:
        msg.add_attachment(path.read_bytes(), maintype="application",
                           subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
                           filename=path.name)
        return True
    except OSError:
        return False


# --------------------------------------------------------------- branding
HIGHLIGHT = {"PC IP Address", "Username", "Password", "Shift", "Machine"}


def _logo_bytes():
    path = config.resource_path(config.LOGO_FILENAME)
    try:
        return path.read_bytes() if path.exists() else None
    except OSError:
        return None


def _branded_message(settings, to, subject, text, title, name, intro, details, note):
    """Light, mobile-friendly HTML email with the company logo inline."""
    esc = html.escape
    rows = "".join(
        f'<tr><td style="padding:10px 16px;color:#6B7280;font-size:13px;border-bottom:1px solid #EEEAE2;'
        f'width:42%">{esc(label)}</td>'
        f'<td style="padding:10px 16px;font-size:14px;font-weight:600;border-bottom:1px solid #EEEAE2;'
        f'color:{"#0E9C90" if label in HIGHLIGHT else "#1C2433"}">{esc(str(value))}</td></tr>'
        for label, value in details)
    logo = _logo_bytes()
    logo_html = ('<img src="cid:company-logo" width="64" height="64" alt="" '
                 'style="display:block;border-radius:50%;border:0">' if logo else "")
    body = f"""<!doctype html>
<html><body style="margin:0;padding:0;background:#F2F0EB;font-family:'Segoe UI',Arial,sans-serif;color:#1C2433">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#F2F0EB;padding:28px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"
       style="max-width:600px;background:#FFFFFF;border-radius:16px;overflow:hidden;border:1px solid #E1DDD3">
<tr><td style="padding:22px 26px;border-bottom:4px solid #0E9C90">
  <table role="presentation" cellspacing="0" cellpadding="0"><tr>
    <td style="padding-right:14px">{logo_html}</td>
    <td><div style="font-size:20px;font-weight:700;color:#1C2433">{esc(config.COMPANY_NAME)}</div>
        <div style="font-size:12px;color:#6B7280;letter-spacing:.5px">{esc(config.COMPANY_TAGLINE)}</div></td>
  </tr></table>
</td></tr>
<tr><td style="padding:24px 26px 6px">
  <div style="display:inline-block;background:#EAF7F5;color:#0E9C90;font-size:12px;font-weight:700;
              padding:5px 12px;border-radius:20px;letter-spacing:.4px">{esc(title.upper())}</div>
  <p style="margin:16px 0 4px;font-size:16px">Dear <b>{esc(name)}</b>,</p>
  <p style="margin:0 0 18px;font-size:14px;color:#4B566B">{esc(intro)}</p>
</td></tr>
<tr><td style="padding:0 26px">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
         style="background:#FAF9F6;border:1px solid #EEEAE2;border-radius:12px">{rows}</table>
</td></tr>
<tr><td style="padding:18px 26px 24px;font-size:13px;color:#4B566B">
  <p style="margin:0 0 16px">{esc(note)}</p>
  <p style="margin:0">Regards,<br><b style="color:#0E9C90">{esc(settings.sender_name)}</b></p>
</td></tr>
<tr><td style="background:#FAF9F6;padding:12px 26px;font-size:11px;color:#9AA1AE;text-align:center">
  {esc(config.COMPANY_NAME)} · {esc(config.COMPANY_TAGLINE)}
</td></tr>
</table></td></tr></table></body></html>"""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.sender_name, settings.sender))
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    if logo:
        msg.get_payload()[1].add_related(logo, maintype="image", subtype="png", cid="<company-logo>")
    return msg


def attach_slip(msg, allocation):
    """Attach the PDF booking slip when a Qt GUI application is running."""
    try:
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.instance() is None:
            return False
        from services import slip_service
        msg.add_attachment(slip_service.pdf_bytes(allocation), maintype="application", subtype="pdf",
                           filename=slip_service.filename(allocation))
        return True
    except Exception:
        return False  # the email still goes out without the slip


REMINDER_SUBJECTS = {"start": "Your lab slot starts {when}", "end": "Your lab slot ends {when}",
                     "exam": "Your exam is {when}"}


def build_reminder_email(a, settings, kind, today=None):
    from services.whatsapp_web import reminder_message, when
    day = {"start": a.starting_date, "end": a.ending_date, "exam": a.exam_date}[kind]
    subject = f"{config.COMPANY_NAME}: " + REMINDER_SUBJECTS[kind].format(when=when(day, today))
    text = reminder_message(a, kind, settings.sender_name, today).replace("*", "")
    intro = text.split("\n")[2] if len(text.split("\n")) > 2 else ""
    fmt = date_utils.format_display_date
    details = [("Booking ID", f"#{a.id}"), ("Course", a.course), ("Machine", a.pc_label),
               ("PC IP Address", a.ip_address), ("Shift", a.shift_label),
               ("Starting Date", fmt(a.starting_date)), ("Ending Date", fmt(a.ending_date))]
    if a.exam_date:
        details.append(("Exam Date", fmt(a.exam_date)))
    return _branded_message(settings, a.gmail, subject, text, "Reminder", a.candidate_name, intro, details,
                            "This is an automatic reminder. Reply to this email if anything needs to change.")


# ------------------------------------------------------------------- sending
def send_message(settings, msg):
    context = ssl.create_default_context()
    password = settings.app_password.replace(" ", "")  # Google shows it in groups of 4
    if int(settings.smtp_port) == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=30) as smtp:
            smtp.login(settings.sender, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            smtp.starttls(context=context)
            smtp.login(settings.sender, password)
            smtp.send_message(msg)


def friendly_error(exc):
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return ("Gmail rejected the sign-in. Use a Google App Password (not your normal "
                "Gmail password) and check the sender Gmail ID in Settings → Email.")
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "The candidate's email ID was refused by the mail server."
    if isinstance(exc, (OSError, smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected)):
        return "Could not reach the mail server. Please check the network connection and email settings."
    msg = str(exc)
    if len(msg) > 140:
        msg = msg[:140] + "..."
    return msg or exc.__class__.__name__



def send_allocation_email(db, allocation_id, kind=KIND_NEW):
    """Send the confirmation email and record the result on the allocation.
    Returns (ok, message)."""
    service = AllocationService(db)
    allocation = service.get_allocation(allocation_id)
    if allocation is None:
        return False, f"Allocation #{allocation_id} no longer exists."
    settings = load_email_settings(db)
    if not settings.ready:
        message = "Email is not set up (Settings → Email)."
        service.set_email_status(allocation_id, EMAIL_NOT_SENT, message)
        return False, message
    try:
        msg = build_allocation_email(allocation, settings, kind)
        attach_slip(msg, allocation)
        send_message(settings, msg)
    except Exception as exc:
        message = friendly_error(exc)
        service.set_email_status(allocation_id, EMAIL_FAILED, message)
        return False, f"Email to {allocation.gmail} failed: {message}"
    service.set_email_status(allocation_id, EMAIL_SENT)
    return True, f"Email sent to {allocation.gmail}"


def send_test_email(settings, to_address):
    msg = EmailMessage()
    msg["Subject"] = "VPN Allocation Software – test email"
    msg["From"] = formataddr((settings.sender_name, settings.sender))
    msg["To"] = to_address
    msg.set_content("This is a test email from VPN Allocation Software. Email sending is working.")
    send_message(settings, msg)
