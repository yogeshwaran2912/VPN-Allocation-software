"""V3 main window: frameless Nebula shell (ui/shell.py), animated page stack
and the phone-first booking flow."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QMessageBox, QVBoxLayout

import config
from components.branding import app_icon
from components.widgets import AnimatedStack, AuroraBackground, Toast
from design.theme import theme
from ui.shell import NAV, TITLES, Sidebar, TitleBar  # noqa: F401 (NAV used by tests)
from services import activity_service, backup_service, session, user_service
from services.allocation_service import AllocationService
from services.booking_service import BookingService
from ui import actions
from ui.pages.monthly_page import MonthlyPage, ReportsHub
from ui.pages.today_page import TodayPage
from services.settings_service import SettingsService
from services.validation import ValidationError
from ui.allocation_history import AllocationHistoryWidget
from ui.background import EmailDispatcher, set_dispatcher
from ui.pages.booking_pages import (
    BookingFormPage, BookingStatusPage, SearchHomePage, SlotSelectionPage,
)
from ui.pages.dashboard_page import DashboardPage, MachinesPage
from ui.pages.help_page import HelpPage
from ui.reports_screen import ReportsScreen
from ui.settings_screen import SettingsScreen
from ui.welcome_dialog import WelcomeDialog, should_show_welcome

EDGE = 6


class MainWindow(QMainWindow):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = AllocationService(db)
        self.booking = BookingService(db)
        self.settings = SettingsService(db)
        self.dispatcher = EmailDispatcher(db, self)
        self.dispatcher.finished.connect(self.on_email_finished)
        self.dispatcher.whatsapp_finished.connect(self.on_whatsapp_finished)
        set_dispatcher(self.dispatcher)

        self.setWindowTitle(f"{config.COMPANY_NAME} · {config.APP_NAME} V3")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.current_key = "home"
        self._fit_to_screen()

        self.bg = AuroraBackground()
        self.bg.setMouseTracking(True)
        self.bg.installEventFilter(self)
        root = QHBoxLayout(self.bg)  # sidebar full height | (top bar over pages)
        root.setContentsMargins(EDGE, EDGE, EDGE, EDGE)
        root.setSpacing(0)
        self.sidebar = Sidebar(on_help=lambda: self.open_help())
        root.addWidget(self.sidebar)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title_bar = TitleBar(self)
        col.addWidget(self.title_bar)
        self.stack = AnimatedStack()
        col.addWidget(self.stack, 1)
        root.addLayout(col, 1)
        self.setCentralWidget(self.bg)

        # ---- pages
        self.search_page = SearchHomePage()
        self.status_page = BookingStatusPage()
        self.form_page = BookingFormPage(self.booking)
        self.slot_page = SlotSelectionPage(self.booking)
        self.dashboard = DashboardPage(self.service)
        self.machines = MachinesPage(self.service)
        self.pc_screen = self.machines.screen  # V2 compatibility
        self.history = AllocationHistoryWidget(self.service)
        self.reports = ReportsScreen(self.service)
        self.monthly = MonthlyPage(db)
        self.reports_hub = ReportsHub(self.reports, self.monthly)
        self.today_page = TodayPage(db, self.service)
        self.settings_screen = SettingsScreen(db, self.service, self.settings)
        self.help_page = HelpPage()
        for page in (self.search_page, self.status_page, self.form_page, self.slot_page, self.today_page,
                     self.dashboard, self.machines, self.history, self.reports_hub, self.settings_screen,
                     self.help_page):
            self.stack.addWidget(page)

        self.search_page.search_requested.connect(self.on_search)
        self.search_page.help_requested.connect(lambda: self.open_help("book"))
        for page in (self.status_page, self.form_page):
            page.back_requested.connect(lambda: self.navigate("home"))
        self.status_page.history_requested.connect(self.open_booking_in_history)
        self.status_page.whatsapp_requested.connect(self.status_whatsapp)
        self.status_page.gmail_requested.connect(self.status_gmail)
        self.status_page.copy_requested.connect(
            lambda: self.toast(actions.copy_message(self.db, self._status_allocation())))
        self.status_page.slip_requested.connect(self.status_slip)
        self.status_page.vpn_requested.connect(self.status_vpn)
        self.status_page.change_requested.connect(self.status_change)
        self.history.message.connect(self.toast)
        self.today_page.message.connect(self.toast)
        self.today_page.open_booking.connect(self.open_phone_in_history)
        self.settings_screen.staff_tab.users_changed.connect(self.apply_permissions)
        self.dispatcher.reminders_finished.connect(self.on_reminders_finished)
        self.slot_page.back_requested.connect(lambda: self._show(self.form_page, "New booking"))
        self.slot_page.start_changed.connect(self.on_start_changed)
        self.help_page.tour_requested.connect(lambda: self.show_welcome(force=True))
        self.form_page.next_requested.connect(self.on_form_next)
        self.slot_page.booked.connect(self.on_booked)
        self.dashboard.action_requested.connect(self.navigate)
        self.machines.data_changed.connect(self._data_changed)
        self.history.data_changed.connect(self._data_changed)
        self.settings_screen.data_changed.connect(self.on_settings_changed)

        self.screens = {"home": self.search_page, "today": self.today_page, "dashboard": self.dashboard,
                        "machines": self.machines, "history": self.history, "reports": self.reports_hub,
                        "settings": self.settings_screen, "help": self.help_page}
        for key, item in self.sidebar.items.items():
            item.clicked.connect(lambda _=False, k=key: self.navigate(k))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: self.navigate("home"))
        QShortcut(QKeySequence(Qt.Key_F1), self, activated=self.open_help)
        for i, key in enumerate(self.sidebar.items, start=1):  # Ctrl+1… = menu order
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=key: self.navigate(k))
        self.apply_permissions()
        self.navigate("home")

        # Automatic colour change: the next colour set every minute (Settings → Appearance).
        # A colour change re-styles every screen (about 1-2 s), so it only
        # happens while nobody is typing or clicking, never in the middle of work.
        from PySide6.QtCore import QTimer
        self._color_timer = QTimer(self)
        self._color_timer.timeout.connect(self._auto_color)
        self._color_retry = QTimer(self, singleShot=True, interval=2000)  # one pending retry at most
        self._color_retry.timeout.connect(self._auto_color)
        self.update_color_timer()

    IDLE_BEFORE_COLOR_CHANGE = 4  # seconds without typing / clicking

    @staticmethod
    def idle_seconds():
        """Seconds since the last key press / mouse use on this PC (Windows
        GetLastInputInfo: no cost, no event watching). 1e9 when unknown."""
        try:
            import ctypes
            from ctypes import wintypes

            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

            info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                return 1e9
            now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
            return ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0
        except (AttributeError, OSError):
            return 1e9

    def _auto_color(self):
        app = QApplication.instance()
        if self.isMinimized() or not self.isVisible() or not theme().rotate:
            return
        busy = (self.idle_seconds() < self.IDLE_BEFORE_COLOR_CHANGE
                or app.activeModalWidget() is not None or app.activePopupWidget() is not None)
        if busy:
            self._color_retry.start()  # someone is working: try again in a few seconds
            return
        self._color_retry.stop()
        self.next_color()

    def update_color_timer(self):
        tm = theme()
        if tm.rotate:
            self._color_timer.start(tm.rotate_seconds * 1000)
        else:
            self._color_timer.stop()

    def next_color(self, save=False):
        """Fade smoothly to the next colour set."""
        tm = theme()
        self._apply_mode(tm.next_mode(), save)

    def _apply_mode(self, mode, save):
        from PySide6.QtCore import QPropertyAnimation
        from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel
        from ui.styles import apply_theme
        tm = theme()
        cover = None
        if tm.animations_enabled and self.isVisible():
            # Picture of the old colours on top, faded out after the switch.
            cover = QLabel(self.bg)
            cover.setPixmap(self.bg.grab())
            cover.setGeometry(self.bg.rect())
            cover.setAttribute(Qt.WA_TransparentForMouseEvents)
            cover.show()
            cover.raise_()
        tm.configure(mode=mode, emit=False)
        if save:
            tm.save(self.settings)
        apply_theme(QApplication.instance(), None, config.get_data_dir() / "ui")
        if cover is not None:
            effect = QGraphicsOpacityEffect(cover)
            cover.setGraphicsEffect(effect)
            self._fade = QPropertyAnimation(effect, b"opacity", self, duration=900,
                                            startValue=1.0, endValue=0.0)
            self._fade.finished.connect(cover.deleteLater)
            self._fade.start()

    # ------------------------------------------------- background jobs
    def start_background_jobs(self):
        """Reminders now and every hour; automatic backup once a day while open.
        Called from main.py (not in tests)."""
        from PySide6.QtCore import QTimer
        self._jobs = QTimer(self, interval=60 * 60 * 1000)
        self._jobs.timeout.connect(self._hourly)
        self._jobs.start()
        QTimer.singleShot(4000, self._hourly)
        from components.cursor_fx import CursorFX
        self.cursor_fx = CursorFX(self)
        self.update_cursor_fx()
        self.start_shared_sync()

    # ------------------------------------------- shared online database
    SYNC_SECONDS = 5

    def start_shared_sync(self):
        """Every few seconds: download what other PCs changed and refresh the screen."""
        if not getattr(self.db, "is_shared", False):
            return
        from PySide6.QtCore import QTimer
        self._sync_busy = False
        self._sync_timer = QTimer(self, interval=self.SYNC_SECONDS * 1000)
        self._sync_timer.timeout.connect(self.check_shared)
        self._sync_timer.start()
        if self.db.online is False:
            self.toast("No internet: showing the last saved bookings. New bookings need the internet.", "warning")

    def check_shared(self):
        if getattr(self, "_sync_busy", False):
            return
        self._sync_busy = True
        was_online = self.db.online
        from ui.background import run_in_background

        def done(changed, error):
            self._sync_busy = False
            if error is not None:
                if was_online is not False:
                    self.toast("No internet: showing the last saved bookings. "
                               "New bookings need the internet.", "warning")
            else:
                if was_online is False:
                    self.toast("Back online. Bookings are up to date.")
                if changed:
                    self.on_shared_change(changed)
            self.update_status_chip()

        run_in_background(self.db.pull, done)

    def on_shared_change(self, tables):
        """Another PC saved something: show it on this screen now."""
        page = self.stack.currentWidget()
        try:
            if page in (self.dashboard, self.machines, self.history, self.today_page, self.reports_hub):
                page.refresh()
            elif page is self.slot_page:
                self.slot_page.refresh_keep_selection()
            elif page is self.status_page and self.status_page.allocation_id is not None:
                self._refresh_status(self.status_page.allocation_id)
            if "app_settings" in tables:
                self.update_status_chip()
            if {"categories", "courses", "pcs", "shift_templates"} & set(tables):
                self.history.reload_lookups()
                self.reports.reload_lookups()
                self.machines.reload_categories()
            self._data_changed()
        except Exception:
            pass  # a refresh problem must never stop the next check

    def update_cursor_fx(self):
        fx = getattr(self, "cursor_fx", None)
        if fx is not None:
            tm = theme()
            fx.set_enabled(tm.cursor_fx and tm.animations_enabled)

    def _hourly(self):
        self.dispatcher.send_reminders()
        try:
            backup_service.auto_backup(self.db, min_hours=24)
        except backup_service.BackupError:
            pass
        self.daily_export()

    def daily_export(self):
        """Update the daily 'Bookings yyyy-mm-dd.xlsx' file(s) in the Google Drive folder."""
        from services import daily_export_service
        try:
            daily_export_service.run(self.db)
        except Exception:  # Drive folder missing / file open in Excel: try again next time
            pass

    def on_reminders_finished(self, sent, failed):
        if sent:
            self.toast(f"{sent} reminder email(s) sent automatically")
        if failed:
            self.toast(f"{failed} reminder email(s) failed. Check Settings → Email", "warning")
        if self.stack.currentWidget() is self.today_page:
            self.today_page.refresh()

    # -------------------------------------------------------- sign-in
    def apply_permissions(self):
        has_users = user_service.has_users(self.db)
        admin = session.is_admin()
        self.sidebar.items["settings"].setVisible(admin)
        u = session.current()
        self.title_bar.set_user(session.display_name(), u.role_label if u else "Administrator")
        self.title_bar.signout_btn.setVisible(has_users)
        self.update_status_chip()
        if not admin and self.stack.currentWidget() is self.settings_screen:
            self.navigate("home")
        self.history._update_buttons()

    def update_status_chip(self):
        from services.email_service import gmail_web_ready, load_email_settings
        from services import whatsapp_web
        s = load_email_settings(self.db)
        wa = {"web": "WhatsApp Web", "app": "WhatsApp app", "cloud": "WhatsApp auto"}[whatsapp_web.get_mode(self.db)]
        if getattr(self.db, "is_shared", False):
            if self.db.online is False:
                self.title_bar.set_status("Offline · last saved bookings", "warning")
            else:
                self.title_bar.set_status("Live · Shared with all PCs", "success")
            return
        if s.ready or gmail_web_ready(s):
            self.title_bar.set_status(f"Live · Gmail + {wa}", "success")
        else:
            self.title_bar.set_status("Gmail not set up", "warning")

    def quick_search(self, phone):
        """Top-bar search pill: same as the Home search."""
        if not phone:
            return
        self.on_search(phone)
        if self.stack.currentWidget() is self.search_page:  # invalid number: show the message on Home
            self.search_page.search.setText(phone)

    def sign_out(self):
        from ui.login_dialog import LoginDialog
        activity_service.log_now(self.db, "Signed out", details=session.display_name())
        session.set_user(None)
        dlg = LoginDialog(self.db, self)
        if dlg.exec():
            self.apply_permissions()
            self.navigate("home")
            self.toast(f"Signed in as {session.display_name()}")
        else:
            self.close()

    # -------------------------------------------- result-screen actions
    def _status_allocation(self):
        return self.service.get_allocation(self.status_page.allocation_id)

    def status_whatsapp(self):
        a = self._status_allocation()
        if a is not None:
            self.toast(actions.open_whatsapp(self.db, a))
            self._refresh_status(a.id)

    def status_gmail(self):
        from services import email_service
        a = self._status_allocation()
        if a is None:
            return
        if not email_service.gmail_web_ready(email_service.load_email_settings(self.db)):
            self.toast("Enter your office Gmail ID first in Settings → Email", "warning")
            return
        self.toast(actions.open_gmail(self.db, a))
        self._refresh_status(a.id)

    def status_vpn(self):
        a = self._status_allocation()
        if a is None:
            return
        path = actions.show_vpn_document(a)
        if path is None:
            self.toast(actions.vpn_hint(a).strip(), "warning")
        else:
            self.toast(f"\"{path.name}\" copied. Press Ctrl+V in the WhatsApp chat or Gmail email to attach it.")

    def status_slip(self):
        a = self._status_allocation()
        if a is None:
            return
        try:
            path = actions.open_slip(self.db, a)
        except OSError as exc:
            QMessageBox.warning(self, "Could Not Save Slip", str(exc))
            return
        self.toast(f"Slip saved: {path.name}")

    def status_change(self):
        from ui.change_dialog import ChangeBookingDialog
        a = self._status_allocation()
        if a is None:
            return
        dlg = ChangeBookingDialog(self.db, a, self)
        dlg.changed.connect(self.history._on_changed)
        dlg.exec()
        fresh = self.service.get_allocation(a.id)
        if fresh is not None:
            self.status_page.show_booking(fresh, confirmed=False)
            self.title_bar.page_title.setText(f"Booking  ·  {fresh.phone}")

    def open_phone_in_history(self, phone):
        self.navigate("history")
        self.history.search_edit.setText(phone)

    # ------------------------------------------------------------ window
    MIN_W, MIN_H = 900, 560

    def _fit_to_screen(self):
        """Normal (restored) size = 90 % of the screen, centred. The minimum
        size always fits the screen, whatever the Windows display scaling."""
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1366, 820)
            self.setMinimumSize(self.MIN_W, self.MIN_H)
            return
        avail = screen.availableGeometry()
        self.setMinimumSize(min(self.MIN_W, avail.width()), min(self.MIN_H, avail.height()))
        w, h = int(avail.width() * 0.9), int(avail.height() * 0.9)
        self.resize(max(w, self.minimumWidth()), max(h, self.minimumHeight()))
        self.move(avail.left() + (avail.width() - self.width()) // 2,
                  avail.top() + (avail.height() - self.height()) // 2)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "search_page"):
            self.search_page.set_compact(self.height() < 760)

    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange:
            m = 0 if self.isMaximized() or self.isFullScreen() else EDGE
            self.bg.layout().setContentsMargins(m, m, m, m)
            self.title_bar.max_btn.icon_name = "restore" if self.isMaximized() else "max"
            self.title_bar.max_btn.setToolTip("Restore" if self.isMaximized() else "Maximize")
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        super().keyPressEvent(e)

    def _edges(self, pos):
        if self.isMaximized() or self.isFullScreen():
            return Qt.Edges()
        r, edges = self.bg.rect(), Qt.Edges()
        if pos.x() <= EDGE:
            edges |= Qt.LeftEdge
        if pos.x() >= r.width() - EDGE:
            edges |= Qt.RightEdge
        if pos.y() <= EDGE:
            edges |= Qt.TopEdge
        if pos.y() >= r.height() - EDGE:
            edges |= Qt.BottomEdge
        return edges

    def eventFilter(self, obj, e):
        if obj is self.bg:
            if e.type() == QEvent.MouseMove:
                edges = self._edges(e.position().toPoint())
                cursors = {Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor,
                           Qt.TopEdge: Qt.SizeVerCursor, Qt.BottomEdge: Qt.SizeVerCursor,
                           Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor,
                           Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
                           Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor,
                           Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor}
                c = cursors.get(edges)
                self.bg.setCursor(c) if c is not None else self.bg.unsetCursor()
            elif e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
                edges = self._edges(e.position().toPoint())
                if edges and self.windowHandle():
                    self.windowHandle().startSystemResize(edges)
                    return True
        return super().eventFilter(obj, e)

    def toggle_mode(self):
        """Top-bar colour button: jump to the next colour now (and remember it)."""
        self.next_color(save=True)
        if theme().rotate:
            self._color_timer.start()  # full minute before the next automatic change
            self._color_retry.stop()
        from design.theme import MODE_NAMES
        self.toast(f"Colour: {MODE_NAMES.get(theme().mode, theme().mode)}")

    def toast(self, text, tone="success"):
        Toast(self.bg, text, tone)

    # -------------------------------------------------------- navigation
    def _show(self, page, title, nav_key="home"):
        self.current_key = nav_key
        self.title_bar.page_title.setText(title)
        for key, item in self.sidebar.items.items():
            item.setChecked(key == nav_key)
        self.stack.setCurrentWidget(page)

    def open_help(self, topic=None):
        """F1 / ? button: open Help & Guide at the topic for the current page."""
        if not isinstance(topic, str):
            topic = self.help_page.topic_for_page(self.current_key)
        self.navigate("help")
        self.help_page.show_topic(topic)

    def show_welcome(self, force=False):
        if not force and not should_show_welcome(self.settings):
            return None
        dialog = WelcomeDialog(self.settings, self)
        dialog.open()
        return dialog

    def open_booking_in_history(self):
        phone = self.status_page.phone
        self.navigate("history")
        if phone:
            self.history.search_edit.setText(phone)

    def on_start_changed(self, day):
        from ui.widgets import to_qdate
        self.form_page.start.setDate(to_qdate(day))

    def navigate(self, key):
        key = "home" if key == "search" else key
        titles = TITLES
        if key == "home":
            self.search_page.reset()
        elif key == "dashboard":
            self.dashboard.refresh()
        elif key == "machines":
            self.machines.refresh()
        elif key == "history":
            self.history.refresh()
        elif key == "today":
            self.today_page.refresh()
        elif key == "reports":
            self.reports_hub.refresh()
        elif key == "settings":
            if not session.is_admin():
                self.toast("Only an Admin can open Settings", "warning")
                return
            self.settings_screen.refresh()
        self.title_bar.set_notifications(self.service.count_failed_emails())
        self.update_status_chip()
        self._show(self.screens[key], titles[key], key)
        if key == "home":
            self.search_page.search.edit.setFocus()

    def open_category(self, category_id):
        self.machines.open_category(category_id)
        self._show(self.machines, "Machines", "machines")

    # ------------------------------------------------------ booking flow
    def on_search(self, phone):
        try:
            phone = self.booking.check_phone(phone)
        except ValidationError as exc:
            self.search_page.show_error(exc.errors[0])
            return
        active = self.booking.find_active_booking(phone)
        if active is not None:
            self.status_page.show_booking(active, confirmed=False)
            self._show(self.status_page, f"Booking  ·  {phone}")
        else:
            self.form_page.start_new(phone, self.booking.known_candidate(phone))
            self._show(self.form_page, "New booking")

    def on_form_next(self, request):
        active = self.booking.find_active_booking(request.phone)
        if active is not None:  # booked from another PC meanwhile
            self.status_page.show_booking(active)
            self._show(self.status_page, f"Booking  ·  {request.phone}")
            return
        self.slot_page.load(request)
        self._show(self.slot_page, "Choose slot")

    def on_booked(self, allocation_id):
        a = self.service.get_allocation(allocation_id)
        self.status_page.show_booking(a, confirmed=True)
        self._show(self.status_page, "Booking confirmed")
        self.toast(f"Slot booked: {a.pc_label} {a.ip_address} for {a.candidate_name}")
        self.dispatcher.send_booking(allocation_id)
        self._data_changed()
        self.daily_export()

    def _refresh_status(self, allocation_id):
        if self.stack.currentWidget() is self.status_page:
            a = self.service.get_allocation(allocation_id)
            if a is not None:
                self.status_page.delivery.setText(
                    f"Email: {a.email_status or 'Not sent'}   ·   WhatsApp: {a.whatsapp_status or 'Not sent'}")

    # ----------------------------------------------------------- events
    def _data_changed(self):
        self.title_bar.set_notifications(self.service.count_failed_emails())

    def on_settings_changed(self):
        self.update_color_timer()
        self.update_cursor_fx()
        self.update_status_chip()
        self.history.reload_lookups()
        self.reports.reload_lookups()
        self.machines.reload_categories()

    def on_email_finished(self, allocation_id, ok, message):
        self.toast(message, "success" if ok else "warning")
        self._refresh_status(allocation_id)
        if self.stack.currentWidget() is self.history:
            self.history.refresh()
        self._data_changed()

    def on_whatsapp_finished(self, allocation_id, ok, message):
        self.toast(message, "success" if ok else "warning")
        self._refresh_status(allocation_id)

    def closeEvent(self, event):
        from PySide6.QtCore import QThreadPool
        self._color_timer.stop()
        self._color_retry.stop()
        if getattr(self, "cursor_fx", None) is not None:
            self.cursor_fx.set_enabled(False)
            self.cursor_fx.close()
        QThreadPool.globalInstance().waitForDone(2000)
        try:
            backup_service.auto_backup(self.db)  # skipped when switched off in Settings
        except Exception:
            pass  # never block closing; the next start or close tries again
        self.daily_export()
        super().closeEvent(event)
