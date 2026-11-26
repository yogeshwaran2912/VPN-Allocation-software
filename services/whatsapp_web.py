"""WhatsApp through the company's normal WhatsApp (no Meta business account).

The software opens WhatsApp Web (browser) or the WhatsApp Desktop app with the
candidate's number and the full message already typed; staff press Enter.
Free, allowed by WhatsApp, and no risk to the company number. The automatic
Meta Cloud API stays available as a third option."""
from urllib.parse import quote

from services import date_utils, whatsapp_service
from services.settings_service import SettingsService

MODE_WEB, MODE_APP, MODE_CLOUD = "web", "app", "cloud"
MODES = [(MODE_WEB, "WhatsApp Web in the browser (recommended)"),
         (MODE_APP, "WhatsApp Desktop app on this PC"),
         (MODE_CLOUD, "Automatic: Meta WhatsApp Cloud API (needs a Meta business account)")]
MODE_KEY = "wa_mode"
OPENED = "Opened in WhatsApp"


def get_mode(db):
    mode = SettingsService(db).get(MODE_KEY, MODE_WEB)
    return mode if mode in dict(MODES) else MODE_WEB


def set_mode(db, mode):
    SettingsService(db).set(MODE_KEY, mode if mode in dict(MODES) else MODE_WEB)


def country_code(db):
    return whatsapp_service.load_settings(db).country_code or "91"


WEB_URL_KEY = "wa_web_url"
DEFAULT_WEB_URL = "https://web.whatsapp.com"


def normalize_web_url(url):
    """'web.whatsapp.com/' -> 'https://web.whatsapp.com'. Returns '' if it is not a WhatsApp link."""
    url = (url or "").strip()
    if not url:
        return DEFAULT_WEB_URL
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    if not (host == "whatsapp.com" or host.endswith(".whatsapp.com")):
        return ""
    return f"https://{host}"


def get_web_url(db):
    return normalize_web_url(SettingsService(db).get(WEB_URL_KEY, DEFAULT_WEB_URL)) or DEFAULT_WEB_URL


def set_web_url(db, url):
    SettingsService(db).set(WEB_URL_KEY, normalize_web_url(url) or DEFAULT_WEB_URL)


def chat_url(phone, text, code="91", mode=MODE_WEB, base=None):
    to = whatsapp_service.recipient(phone, code)
    body = quote(text, safe="")
    if mode == MODE_APP:
        return f"whatsapp://send?phone={to}&text={body}"
    return f"{base or DEFAULT_WEB_URL}/send?phone={to}&text={body}"


def booking_message(a, company=""):
    text = whatsapp_service.build_text(a)
    return text + (f"\n\n— {company}" if company else "")


def when(day, today=None):
    """'today', 'tomorrow' or 'on 28-Nov-2026'."""
    from datetime import date
    today = today or date.today()
    delta = (day - today).days
    return "today" if delta == 0 else "tomorrow" if delta == 1 else f"on {date_utils.format_display_date(day)}"


def reminder_message(a, kind, company="", today=None):
    fmt = date_utils.format_display_date
    shift = a.shift_label
    lines = {
        "start": [f"Hello {a.candidate_name},", "",
                  f"Reminder: your lab slot *starts {when(a.starting_date, today)}* ({fmt(a.starting_date)}).",
                  f"*Machine:* {a.pc_label} · {a.ip_address}", f"*Shift:* {shift}",
                  f"*Ends on:* {fmt(a.ending_date)}", "", "Please be on time. All the best!"],
        "end": [f"Hello {a.candidate_name},", "",
                f"Reminder: your lab slot *ends {when(a.ending_date, today)}* ({fmt(a.ending_date)}).",
                f"*Machine:* {a.pc_label} · {a.ip_address}", f"*Shift:* {shift}", "",
                "Please save your work before the last day."],
        "exam": [f"Hello {a.candidate_name},", "",
                 f"Reminder: your *{a.course} exam is {when(a.exam_date, today)}*"
                 f" ({fmt(a.exam_date)}).", "", "All the very best!"] if a.exam_date else [],
    }[kind]
    if company:
        lines += ["", f"— {company}"]
    return "\n".join(lines)
