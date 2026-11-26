"""V3.10: the course's VPN connection document goes out with every booking."""
from datetime import date, timedelta
from urllib.parse import parse_qs, unquote, urlparse

import pytest

import config
from services import email_service, session, vpn_docs, whatsapp_web
from tests.test_advanced_services import book


@pytest.fixture(autouse=True)
def _no_login():
    session.set_user(None)
    yield
    session.set_user(None)


EXPECTED = {"DO374": vpn_docs.DO374, "RHCSA-199": vpn_docs.RH199, "RHCE-294": vpn_docs.RH199,
            "DO188": vpn_docs.RH199, "DO280": vpn_docs.RH199, "294": vpn_docs.RH358, "CKA": vpn_docs.RH199}


def test_every_course_has_its_document():
    for cat in config.CATEGORIES:
        for course in cat["courses"]:
            name = vpn_docs.document_name(course, cat["name"])
            assert name == EXPECTED[course], course
            assert (vpn_docs.folder() / name).is_file()


def test_rhel9_294_and_rhel10_294_get_different_documents():
    assert vpn_docs.document_name("RHCE-294", "RHEL Version 9") == vpn_docs.RH199
    assert vpn_docs.document_name("294", "RHEL Version 10") == vpn_docs.RH358


@pytest.mark.parametrize("course,doc", [("CKA", vpn_docs.RH199), ("DO374", vpn_docs.DO374),
                                        ("294", vpn_docs.RH358)])
def test_email_attaches_the_vpn_document(qapp, db, service, course, doc):
    a = service.get_allocation(book(db, course=course))
    msg = email_service.build_allocation_email(a, email_service.EmailSettings(sender="lab@gmail.com"))
    files = [p.get_filename() for p in msg.walk() if p.get_filename()]
    assert doc in files
    assert doc in msg.get_body(("plain",)).get_content()


def test_whatsapp_and_gmail_text_mention_the_document(db, service):
    a = service.get_allocation(book(db, course="294"))
    assert vpn_docs.RH358 in whatsapp_web.booking_message(a)
    url = email_service.allocation_gmail_url(a, email_service.EmailSettings(sender="lab@gmail.com"))
    assert vpn_docs.RH358 in parse_qs(urlparse(url).query)["body"][0]


def test_opening_whatsapp_copies_the_document(qapp, db, service):
    from PySide6.QtGui import QGuiApplication
    from ui import actions
    opened = []
    actions.set_url_opener(opened.append)
    try:
        a = service.get_allocation(book(db))
        message = actions.open_whatsapp(db, a)
    finally:
        from PySide6.QtGui import QDesktopServices
        actions.set_url_opener(QDesktopServices.openUrl)
    urls = QGuiApplication.clipboard().mimeData().urls()
    assert urls and urls[0].toLocalFile().endswith(vpn_docs.RH199)
    assert "Ctrl+V" in message
