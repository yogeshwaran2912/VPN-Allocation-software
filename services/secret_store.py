"""Encrypts the email password with Windows DPAPI before it is stored.

Only the same Windows user on the same computer can decrypt it, so the
password is not readable from the database file or from a backup copy.
"""
import base64
import ctypes
import hashlib
import hmac
import os
import sys

PREFIX = "dpapi:"


if sys.platform == "win32":
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32

    def _call(func, data):
        buffer = ctypes.create_string_buffer(data, len(data))
        blob_in = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DataBlob()
        if not func(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
            raise OSError("Windows could not encrypt/decrypt the stored password.")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))

    def _protect(data):
        return _call(_crypt32.CryptProtectData, data)

    def _unprotect(data):
        return _call(_crypt32.CryptUnprotectData, data)
else:  # pragma: no cover - the application targets Windows
    def _protect(data):
        raise OSError("Password encryption requires Windows.")

    _unprotect = _protect


# ---------------------------------------------------------------- shared key
# With the shared online database, passwords stored IN the database (machine
# logins, email / WhatsApp keys) must open on every PC and on the phone app,
# which DPAPI cannot do. They are then encrypted with a key made from the
# shared database token (HMAC-SHA256 stream + HMAC tag, same in the phone app).
SHARED_PREFIX = "shk1:"
_shared_key = None


def set_shared_key(secret):
    """Called when the shared database is opened (None switches it off)."""
    global _shared_key
    if secret is None:
        _shared_key = None
    else:
        _shared_key = hashlib.sha256(("vpn-allocation-shared:" + secret).encode("utf-8")).digest()


def _sub_key(key, label):
    return hmac.new(key, label, hashlib.sha256).digest()


def _keystream(key, nonce, length):
    out = b""
    counter = 0
    while len(out) < length:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:length]


def shared_encrypt(text, key):
    data = text.encode("utf-8")
    nonce = os.urandom(16)
    enc, mac = _sub_key(key, b"enc"), _sub_key(key, b"mac")
    ct = bytes(a ^ b for a, b in zip(data, _keystream(enc, nonce, len(data))))
    tag = hmac.new(mac, nonce + ct, hashlib.sha256).digest()[:16]
    return SHARED_PREFIX + base64.b64encode(nonce + ct + tag).decode("ascii")


def shared_decrypt(stored, key):
    raw = base64.b64decode(stored[len(SHARED_PREFIX):])
    nonce, ct, tag = raw[:16], raw[16:-16], raw[-16:]
    enc, mac = _sub_key(key, b"enc"), _sub_key(key, b"mac")
    if not hmac.compare_digest(hmac.new(mac, nonce + ct, hashlib.sha256).digest()[:16], tag):
        raise ValueError("wrong key")
    return bytes(a ^ b for a, b in zip(ct, _keystream(enc, nonce, len(ct)))).decode("utf-8")


def protect(text):
    """For values saved in the database."""
    if not text:
        return ""
    if _shared_key is not None:
        return shared_encrypt(text, _shared_key)
    return protect_local(text)


def protect_local(text):
    """Only this Windows user on this PC can read it (files that never leave the PC)."""
    if not text:
        return ""
    return PREFIX + base64.b64encode(_protect(text.encode("utf-8"))).decode("ascii")


def unprotect(stored):
    """Return the password, or "" if it cannot be decrypted (for example a
    database restored on another computer or Windows account)."""
    if not stored:
        return ""
    if stored.startswith(SHARED_PREFIX):
        if _shared_key is None:
            return ""
        try:
            return shared_decrypt(stored, _shared_key)
        except (ValueError, UnicodeDecodeError):
            return ""
    if not stored.startswith(PREFIX):
        return ""
    try:
        return _unprotect(base64.b64decode(stored[len(PREFIX):])).decode("utf-8")
    except (OSError, ValueError):
        return ""
