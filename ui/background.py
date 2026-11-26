"""Run slow work (sending email) off the UI thread."""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from services import email_service

_active = set()


class _Signals(QObject):
    done = Signal(object, object)  # result, error


class _Relay(QObject):
    """Lives on the UI thread, so the callback runs there (queued connection)."""

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    @Slot(object, object)
    def handle(self, result, error):
        self.callback(result, error)


class _Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.setAutoDelete(False)
        self.fn = fn
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn()
        except Exception as exc:
            self.signals.done.emit(None, exc)
        else:
            self.signals.done.emit(result, None)


def run_in_background(fn, callback):
    """Call fn() on a worker thread, then callback(result, error) on the UI thread."""
    task = _Task(fn)
    relay = _Relay(lambda result, error: (_active.discard((task, relay)), callback(result, error)))
    _active.add((task, relay))
    task.signals.done.connect(relay.handle)
    QThreadPool.globalInstance().start(task)


class EmailDispatcher(QObject):
    """Sends allocation emails in the background; `finished` reports results."""
    finished = Signal(int, bool, str)  # allocation_id, ok, message
    whatsapp_finished = Signal(int, bool, str)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db

    def settings(self):
        return email_service.load_email_settings(self.db)

    def send(self, allocation_id, kind=email_service.KIND_NEW):
        from services.allocation_service import AllocationService
        try:
            AllocationService(self.db).set_email_status(allocation_id, email_service.EMAIL_PENDING)
        except Exception:
            pass

        def done(result, error):
            if error is not None:
                self.finished.emit(allocation_id, False, f"Email failed: {error}")
            else:
                ok, message = result
                self.finished.emit(allocation_id, ok, message)

        run_in_background(
            lambda: email_service.send_allocation_email(self.db, allocation_id, kind), done)

    def send_whatsapp(self, allocation_id):
        from services import whatsapp_service
        from services.allocation_service import AllocationService
        try:
            AllocationService(self.db).set_whatsapp_status(allocation_id, whatsapp_service.WA_PENDING)
        except Exception:
            pass

        def done(result, error):
            if error is not None:
                self.whatsapp_finished.emit(allocation_id, False, f"WhatsApp failed: {error}")
            else:
                self.whatsapp_finished.emit(allocation_id, *result)

        run_in_background(lambda: whatsapp_service.send_booking_whatsapp(self.db, allocation_id), done)

    reminders_finished = Signal(int, int)  # sent, failed

    def send_booking(self, allocation_id):
        """Email confirmation for a new booking.

        Normal setup (just the office Gmail ID): Gmail opens in the browser with
        the email written, staff click Send. WhatsApp: one click (WhatsApp Web).
        Older setups that still have an App Password keep sending in the background."""
        from services import whatsapp_web
        settings = self.settings()
        if settings.ready:
            self.send(allocation_id)
        elif settings.enabled and email_service.gmail_web_ready(settings):
            from services.allocation_service import AllocationService
            from ui import actions
            a = AllocationService(self.db).get_allocation(allocation_id)
            if a is not None:
                actions.open_gmail(self.db, a)
        if whatsapp_web.get_mode(self.db) == whatsapp_web.MODE_CLOUD:
            self.send_whatsapp(allocation_id)

    def send_reminders(self):
        from services import reminder_service

        def done(result, error):
            if error is None:
                self.reminders_finished.emit(*result)

        run_in_background(lambda: reminder_service.send_email_reminders(self.db), done)



_dispatcher = None


def set_dispatcher(dispatcher):
    global _dispatcher
    _dispatcher = dispatcher


def get_dispatcher():
    return _dispatcher
