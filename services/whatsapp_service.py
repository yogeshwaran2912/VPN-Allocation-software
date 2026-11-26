"""Booking confirmations over WhatsApp using the Meta WhatsApp Cloud API.

Setup (Settings -> WhatsApp): a Meta Business app with WhatsApp, its
Phone Number ID and a permanent access token. The token is stored encrypted
(Windows DPAPI).

Meta only delivers free-form text to a number that has messaged the business
in the last 24 hours. For guaranteed delivery create an approved message
template and enter its name: the template body must take these 9 variables
in order: {{1}} name, {{2}} course, {{3}} machine IP, {{4}} username,
{{5}} password, {{6}} shift, {{7}} starting date, {{8}} ending date,
{{9}} exam date.
"""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from services import date_utils, secret_store
from services.allocation_service import AllocationService
from services.settings_service import SettingsService

WA_SENT, WA_FAILED, WA_NOT_SENT, WA_PENDING = "Sent", "Failed", "Not sent", "Pending"

KEYS = {
    "enabled": "wa_enabled", "phone_number_id": "wa_phone_number_id", "token": "wa_token",
    "country_code": "wa_country_code", "api_version": "wa_api_version",
    "template": "wa_template", "language": "wa_language",
}


@dataclass
class WhatsAppSettings:
    enabled: bool = False
    phone_number_id: str = ""
    token: str = ""
    country_code: str = "91"
    api_version: str = "v21.0"
    template: str = ""
    language: str = "en"

    @property
    def ready(self):
        return self.enabled and bool(self.phone_number_id) and bool(self.token)


def load_settings(db):
    s = SettingsService(db)
    d = WhatsAppSettings()
    return WhatsAppSettings(
        enabled=s.get(KEYS["enabled"], "0") == "1",
        phone_number_id=s.get(KEYS["phone_number_id"], ""),
        token=secret_store.unprotect(s.get(KEYS["token"], "")),
        country_code=s.get(KEYS["country_code"], d.country_code),
        api_version=s.get(KEYS["api_version"], d.api_version),
        template=s.get(KEYS["template"], ""),
        language=s.get(KEYS["language"], d.language),
    )


def validate_settings(st):
    errors = []
    if st.enabled:
        if not st.phone_number_id.strip().isdigit():
            errors.append("Phone Number ID must contain digits only.")
        if not st.token.strip():
            errors.append("Access token is required.")
    if not st.country_code.strip().isdigit():
        errors.append("Country code must be digits only (e.g. 91).")
    return errors


def save_settings(db, st):
    s = SettingsService(db)
    s.set(KEYS["enabled"], "1" if st.enabled else "0")
    s.set(KEYS["phone_number_id"], st.phone_number_id.strip())
    s.set(KEYS["token"], secret_store.protect(st.token.strip()))
    s.set(KEYS["country_code"], st.country_code.strip() or "91")
    s.set(KEYS["api_version"], st.api_version.strip() or "v21.0")
    s.set(KEYS["template"], st.template.strip())
    s.set(KEYS["language"], st.language.strip() or "en")


def recipient(phone, country_code):
    """WhatsApp number: international numbers (+...) keep their own country
    code; a plain 10-digit number gets the default code (91 for India)."""
    phone = (phone or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if phone.startswith("+"):
        return digits
    return country_code + digits if len(digits) == 10 else digits


def build_text(a):
    from services.email_service import booking_details
    lines = [f"Hello {a.candidate_name},", "", "Your lab slot is booked. Details:", ""]
    lines += [f"*{label}:* {value}" for label, value in booking_details(a)]
    from services import vpn_docs
    lines += ["", f"*{vpn_docs.message_line(a)}*", "", "Please keep your login details private."]
    return "\n".join(lines)


def build_payload(a, st):
    to = recipient(a.phone, st.country_code)
    if st.template:
        from services.email_service import NOT_SET
        fmt = date_utils.format_display_date
        params = [a.candidate_name, a.course, a.ip_address, a.pc_username or NOT_SET,
                  a.pc_password or NOT_SET, a.shift_label, fmt(a.starting_date), fmt(a.ending_date),
                  fmt(a.exam_date) if a.exam_date else "Not scheduled"]
        return {"messaging_product": "whatsapp", "to": to, "type": "template",
                "template": {"name": st.template, "language": {"code": st.language},
                             "components": [{"type": "body", "parameters": [
                                 {"type": "text", "text": str(v)} for v in params]}]}}
    return {"messaging_product": "whatsapp", "to": to, "type": "text",
            "text": {"preview_url": False, "body": build_text(a)}}


def post(st, payload, timeout=30):
    url = f"https://graph.facebook.com/{st.api_version}/{st.phone_number_id}/messages"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Authorization": f"Bearer {st.token}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        raise RuntimeError(f"WhatsApp API error {exc.code}: {detail or exc.reason}") from None
    except urllib.error.URLError:
        raise RuntimeError("Could not reach the WhatsApp API. Check the internet connection.") from None


def send_booking_whatsapp(db, allocation_id, sender=post):
    """Send the confirmation and record the result. Returns (ok, message)."""
    service = AllocationService(db)
    a = service.get_allocation(allocation_id)
    if a is None:
        return False, f"Booking #{allocation_id} no longer exists."
    st = load_settings(db)
    if not st.ready:
        msg = "WhatsApp is not set up (Settings → WhatsApp)."
        service.set_whatsapp_status(allocation_id, WA_NOT_SENT, msg)
        return False, msg
    try:
        sender(st, build_payload(a, st))
    except Exception as exc:
        msg = str(exc)[:200]
        service.set_whatsapp_status(allocation_id, WA_FAILED, msg)
        return False, f"WhatsApp to {a.phone} failed: {msg}"
    service.set_whatsapp_status(allocation_id, WA_SENT)
    return True, f"WhatsApp sent to {a.phone}"


def send_test(st, phone):
    payload = {"messaging_product": "whatsapp", "to": recipient(phone, st.country_code), "type": "text",
               "text": {"body": "Test message from VPN Allocation Software V3. WhatsApp sending works."}}
    return post(st, payload)
