"""VPN connection document sent to every candidate after booking.

The candidate must connect this VPN to reach the lab machine. Which document
depends on the course / category:

    Foundation (DO374)                               -> DO374 VPN Connection.docx
    RHEL Version 10 (294)                            -> RH358 VPN Connection.docx
    RHEL Version 9 (RHCSA-199, RHCE-294, DO188, DO280)
    and CKA                                          -> RH199 VPN Connection.docx

The files live in the "Documents" folder next to main.py (bundled into the EXE).
"""
import re

import config

FOLDER_NAME = "Documents"
DO374 = "DO374 VPN Connection.docx"
RH358 = "RH358 VPN Connection.docx"
RH199 = "RH199 VPN Connection.docx"


def folder():
    return config.resource_path(FOLDER_NAME)


def document_name(course, category_name=""):
    """File name of the VPN document for this course / category."""
    course = (course or "").strip().upper()
    category = (category_name or "").strip().lower()
    if course == "DO374" or "foundation" in category:
        return DO374
    if re.search(r"\b10\b", category):  # RHEL Version 10 (its course is "294")
        return RH358
    return RH199  # RHEL Version 9 courses and CKA


def document_path(allocation):
    """Path of the candidate's VPN document, or None if the file is missing."""
    path = folder() / document_name(allocation.course, allocation.category_name)
    return path if path.is_file() else None


def message_line(allocation):
    """Line added to the WhatsApp / email text."""
    name = document_name(allocation.course, allocation.category_name)
    return (f"VPN document: please connect the VPN using the attached \"{name}\". "
            "Only after connecting the VPN can you access the lab and your system.")
