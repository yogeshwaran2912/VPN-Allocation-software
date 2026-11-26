"""Actions shared by several screens: send on WhatsApp, copy the message,
open the PDF booking slip."""
import os
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from services import whatsapp_web
from services.email_service import load_email_settings
from services.allocation_service import AllocationService

SLIP_FOLDER = Path.home() / "Documents" / "Booking Slips"
_opener = QDesktopServices.openUrl  # replaced in tests


def set_url_opener(fn):
    global _opener
    _opener = fn


def company(db):
    return load_email_settings(db).sender_name


def open_whatsapp(db, allocation, text=None):
    """Open WhatsApp Web / Desktop with the message typed in, or send through
    the Cloud API in automatic mode. Returns a short status message."""
    mode = whatsapp_web.get_mode(db)
    if mode == whatsapp_web.MODE_CLOUD:
        from ui.background import get_dispatcher
        dispatcher = get_dispatcher()
        if dispatcher is not None:
            dispatcher.send_whatsapp(allocation.id)
        return "Sending WhatsApp automatically…"
    is_confirmation = text is None
    text = text or whatsapp_web.booking_message(allocation, company(db))
    url = whatsapp_web.chat_url(allocation.phone, text, whatsapp_web.country_code(db), mode,
                                whatsapp_web.get_web_url(db))
    _opener(QUrl(url))
    hint = ""
    if is_confirmation:
        AllocationService(db).set_whatsapp_status(allocation.id, whatsapp_web.OPENED)
        copy_vpn_document(allocation)
        hint = vpn_hint(allocation)
    where = "WhatsApp Web" if mode == whatsapp_web.MODE_WEB else "WhatsApp"
    return f"{where} opened for {allocation.phone}. Press Enter there to send.{hint}"


def open_gmail(db, allocation, kind=None):
    """Open Gmail in the browser with the booking email already written
    (To, subject and all details). Staff click Send. Returns a status message."""
    from services import email_service
    settings = load_email_settings(db)
    kind = kind or email_service.KIND_NEW
    _opener(QUrl(email_service.allocation_gmail_url(allocation, settings, kind)))
    AllocationService(db).set_email_status(allocation.id, email_service.GMAIL_OPENED)
    copy_vpn_document(allocation)
    return f"Gmail opened with the email to {allocation.gmail}. Click Send there.{vpn_hint(allocation)}"


def copy_vpn_document(allocation):
    """Put the candidate's VPN document on the clipboard as a file, so staff can
    press Ctrl+V in the WhatsApp chat / Gmail email to attach it.
    WhatsApp Web and Gmail links cannot attach a file by themselves.
    Returns the file path, or None if the document is missing."""
    from PySide6.QtCore import QMimeData
    from services import vpn_docs
    path = vpn_docs.document_path(allocation)
    if path is None:
        return None
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    QGuiApplication.clipboard().setMimeData(data)
    return path


def show_vpn_document(allocation):
    """Open File Explorer with the VPN document selected (to drag it into the chat / email)."""
    import subprocess
    path = copy_vpn_document(allocation)
    if path is None:
        return None
    try:
        subprocess.Popen(["explorer", "/select,", str(path)])
    except OSError:
        pass
    return path


def vpn_hint(allocation):
    from services import vpn_docs
    path = vpn_docs.document_path(allocation)
    if path is None:
        return (f" VPN document \"{vpn_docs.document_name(allocation.course, allocation.category_name)}\" "
                "is missing from the Documents folder.")
    return f" The VPN document \"{path.name}\" is copied: press Ctrl+V there to attach it."


def copy_message(db, allocation, text=None):
    QGuiApplication.clipboard().setText(text or whatsapp_web.booking_message(allocation, company(db)))
    return "Message copied. Paste it anywhere with Ctrl+V."


def open_slip(db, allocation, folder=None):
    from services import slip_service
    path = slip_service.save_pdf(allocation, folder or SLIP_FOLDER, company(db))
    if folder is None:
        try:
            os.startfile(str(path))  # opens in the PDF viewer, ready to print
        except OSError:
            pass
    return path
