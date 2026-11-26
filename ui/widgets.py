"""Small shared UI helpers."""
from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDateEdit, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem,
)

QT_DISPLAY_DATE = "dd-MMM-yyyy"


def make_button(text, primary=False, danger=False):
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    if primary:
        btn.setProperty("primary", True)
    if danger:
        btn.setProperty("danger", True)
    return btn


WRAPPING_LABELS = {"hint", "muted", "okText", "errorText"}


def make_label(text, object_name=None):
    label = QLabel(text)
    if object_name:
        label.setObjectName(object_name)
    if object_name in WRAPPING_LABELS:
        # Long help sentences wrap instead of forcing the window to be very wide.
        label.setWordWrap(True)
    return label


def make_date_edit(initial=None):
    from components.calendar import beautify
    edit = QDateEdit()
    edit.setCalendarPopup(True)
    edit.setDisplayFormat(QT_DISPLAY_DATE)
    beautify(edit)
    edit.setDate(to_qdate(initial or date.today()))
    return edit


def to_qdate(value):
    return QDate(value.year, value.month, value.day)


def from_qdate(qdate):
    return date(qdate.year(), qdate.month(), qdate.day())


def make_table(columns):
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    table.horizontalHeader().setStretchLastSection(True)
    table.setWordWrap(False)
    return table


def table_item(value, user_data=None):
    item = QTableWidgetItem()
    if isinstance(value, int):
        item.setData(Qt.DisplayRole, value)
    else:
        item.setText("" if value is None else str(value))
    if user_data is not None:
        item.setData(Qt.UserRole, user_data)
    return item


SORT_ROLE = Qt.UserRole + 1


class SortableItem(QTableWidgetItem):
    """Sorts by SORT_ROLE when set, so dd-MMM-yyyy dates sort by date."""

    def __lt__(self, other):
        mine, theirs = self.data(SORT_ROLE), other.data(SORT_ROLE)
        if mine is not None and theirs is not None:
            return mine < theirs
        return super().__lt__(other)


def date_item(value):
    item = SortableItem(value.strftime("%d-%b-%Y") if value else "")
    item.setData(SORT_ROLE, value.isoformat() if value else "")
    return item


def show_errors(parent, title, messages):
    QMessageBox.warning(parent, title, "\n".join(f"• {m}" for m in messages))


def confirm(parent, title, text):
    return QMessageBox.question(
        parent, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
    ) == QMessageBox.Yes
