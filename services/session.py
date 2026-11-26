"""Who is using the software right now.

When no staff accounts exist, login is switched off: everyone acts as an
administrator and actions are recorded under the Windows user name."""
import getpass
from dataclasses import dataclass

ROLE_ADMIN, ROLE_STAFF = "admin", "staff"


@dataclass(frozen=True)
class User:
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool = True
    last_login: str = ""

    @property
    def is_admin(self):
        return self.role == ROLE_ADMIN

    @property
    def role_label(self):
        return "Admin" if self.is_admin else "Front desk"


_current = None


def set_user(user):
    global _current
    _current = user


def current():
    return _current


def username():
    if _current is not None:
        return _current.username
    try:
        return getpass.getuser()
    except Exception:
        return "user"


def display_name():
    return _current.full_name if _current is not None else username()


def is_admin():
    return _current is None or _current.is_admin
