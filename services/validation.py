"""Field validation rules and the errors raised by the services."""
import re

# [0-9] rather than \d: \d also matches non-ASCII digits.
PHONE_RE = re.compile(r"^[0-9]{10}$")
EMAIL_RE = re.compile(
    r"^[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}$"
)


class ValidationError(Exception):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


class ConflictError(Exception):
    def __init__(self, conflicts):
        self.conflicts = list(conflicts)
        super().__init__("\n".join(c.describe() for c in self.conflicts))


INTL_MIN, INTL_MAX = 8, 15   # digits after "+" (country code + number, ITU E.164)
FOREIGN_HINT = "For other countries type + and the country code first, e.g. +971 50 123 4567."


def validate_phone(value):
    """Return an error message, or None if valid. The value is never altered
    (run normalize_phone first to accept spaces, dashes and 00 / +91 prefixes).

    Indian number: exactly 10 digits ("9876543210").
    Other countries: "+" then country code and number, 8-15 digits ("+971501234567")."""
    value = value or ""
    if value == "":
        return "Phone Number is required."
    if value.startswith("+"):
        digits = value[1:]
        if not digits.isascii() or not digits.isdigit():
            return "After + type digits only (country code and number)."
        if digits.startswith("0"):
            return "The country code after + cannot start with 0 (e.g. +971, +1, +44)."
        if not INTL_MIN <= len(digits) <= INTL_MAX:
            return (f"An international number has {INTL_MIN} to {INTL_MAX} digits after + "
                    f"(you entered {len(digits)}).")
        return None
    if not value.isascii() or not value.isdigit():
        return "Phone Number must contain digits only (no letters or symbols). " + FOREIGN_HINT
    if len(value) != 10:
        return (f"An Indian number needs exactly 10 digits (you entered {len(value)}). " + FOREIGN_HINT)
    if not PHONE_RE.match(value):
        return "Phone Number is not valid."
    return None


def is_international(phone):
    return (phone or "").startswith("+")


def normalize_whitespace(text):
    """Strip leading/trailing whitespace and collapse internal duplicate spaces."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text).strip())


def normalize_phone(value):
    """One stored form per number, so the same person is always found:

    - spaces, dashes, dots and brackets are removed ("+971 50-123 4567")
    - a leading 00 becomes + ("00971..." -> "+971...")
    - Indian numbers written with +91 are stored as the plain 10 digits
      ("+91 98765 43210" -> "9876543210"), like all older bookings
    Leading zeros of a plain number are kept."""
    if value is None:
        return ""
    v = re.sub(r"[\s\-().]", "", str(value).strip())
    if v.startswith("00") and len(v) > 2:
        v = "+" + v[2:]
    if v.startswith("+91") and len(v) == 13 and v[1:].isdigit():
        v = v[3:]
    return v


def validate_gmail(value):
    """Format check only; accepts valid email addresses from any provider."""
    value = (value or "").strip()
    if value == "":
        return "Gmail ID is required."
    local = value.split("@", 1)[0]
    if (
        not EMAIL_RE.match(value)
        or ".." in value
        or local.startswith(".")
        or local.endswith(".")
    ):
        return "Gmail ID is not a valid email address (example: name@gmail.com)."
    return None


validate_email = validate_gmail

