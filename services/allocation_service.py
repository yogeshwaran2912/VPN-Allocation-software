"""Allocation business rules: validation, conflict prevention, saving,
editing, cancelling and querying. The GUI calls only these methods, so the
rules cannot be bypassed from the normal interface."""
from datetime import date, datetime, timedelta

import config
from database.models import (
    STATUS_ACTIVE, STATUS_CANCELLED, STATUS_COMPLETED,
    Allocation, Category, PC, ShiftTemplate,
)
from services import activity_service, date_utils, maintenance_service, session
from services.candidate_service import get_or_create_candidate
from services.conflict_service import find_conflicts, first_overlap
from services.validation import (
    ConflictError, ValidationError, normalize_phone, normalize_whitespace,
    validate_gmail, validate_phone,
)

ALLOCATION_SELECT = """
    SELECT a.*, c.name AS candidate_name, c.phone, c.gmail,
           p.ip_address, p.label AS pc_label, p.sort_order AS pc_sort,
           p.username AS pc_username, p.password AS pc_password_stored,
           cat.name AS category_name
    FROM allocations a
    JOIN candidates c ON c.id = a.candidate_id
    JOIN pcs p ON p.id = a.pc_id
    JOIN categories cat ON cat.id = a.category_id
"""


class AllocationService:
    def __init__(self, db):
        self.db = db

    # ------------------------------------------------------------------ lookups
    def list_categories(self):
        with self.db.read() as conn:
            rows = conn.execute("SELECT * FROM categories ORDER BY sort_order, id").fetchall()
        return [Category.from_row(r) for r in rows]

    def get_category(self, category_id):
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
        return Category.from_row(row) if row else None

    def list_courses(self, category_id):
        with self.db.read() as conn:
            return self._courses(conn, category_id)

    def _courses(self, conn, category_id):
        rows = conn.execute(
            "SELECT name FROM courses WHERE category_id = ? ORDER BY sort_order, id",
            (category_id,),
        ).fetchall()
        return [r["name"] for r in rows]

    def list_pcs(self, category_id=None, include_inactive=False):
        sql = "SELECT * FROM pcs WHERE 1 = 1"
        params = []
        if category_id is not None:
            sql += " AND category_id = ?"
            params.append(category_id)
        if not include_inactive:
            sql += " AND is_active = 1"
        sql += " ORDER BY category_id, sort_order, id"
        with self.db.read() as conn:
            return [PC.from_row(r) for r in conn.execute(sql, params).fetchall()]

    def get_pc(self, pc_id):
        with self.db.read() as conn:
            row = conn.execute("SELECT * FROM pcs WHERE id = ?", (pc_id,)).fetchone()
        return PC.from_row(row) if row else None

    def list_shifts(self):
        with self.db.read() as conn:
            rows = conn.execute("SELECT * FROM shift_templates ORDER BY shift_number").fetchall()
        return [ShiftTemplate.from_row(r) for r in rows]

    # --------------------------------------------------------------- validation
    def _validate(self, conn, data, existing=None):
        errors = []

        name = normalize_whitespace(data.candidate_name)
        if not name:
            errors.append("Candidate Name is required.")

        pc = None
        row = conn.execute("SELECT * FROM pcs WHERE id = ?", (data.pc_id,)).fetchone()
        if row is None:
            errors.append("The selected PC does not exist.")
        else:
            pc = PC.from_row(row)
            if not pc.is_active and (existing is None or existing.pc_id != pc.id):
                errors.append(f"PC {pc.ip_address} is deactivated and cannot be allocated.")

        shift = None
        if data.shift_number is None:
            errors.append("Please select a Shift.")
        else:
            row = conn.execute(
                "SELECT * FROM shift_templates WHERE shift_number = ?", (data.shift_number,)
            ).fetchone()
            if row is None:
                errors.append("The selected Shift is not valid.")
            else:
                shift = ShiftTemplate.from_row(row)

        course = (data.course or "").strip()
        if not course:
            errors.append("Please select a Course.")
        elif pc is not None and course not in self._courses(conn, pc.category_id):
            if existing is None or existing.course != course:
                errors.append(f"Course '{course}' is not offered in this PC's category.")

        exam_date = getattr(data, "exam_date", None)
        if getattr(data, "period_explicit", False):
            starting_date, ending_date = data.starting_date, data.ending_date
            if not isinstance(starting_date, date) or not isinstance(ending_date, date):
                errors.append("Please select a valid Starting Date.")
            elif ending_date < starting_date:
                errors.append("Ending Date cannot be before the Starting Date.")
            elif exam_date is not None and exam_date < starting_date:
                errors.append("Exam Date cannot be before the Starting Date.")
        elif getattr(data, "starting_date", None) is not None:
            starting_date = data.starting_date
            ending_date = data.starting_date
        else:
            ending_date = data.ending_date
            if isinstance(ending_date, datetime):
                ending_date = ending_date.date()
            starting_date = None
            if not isinstance(ending_date, date):
                errors.append("Please select a valid Exam / Ending Date.")
            else:
                starting_date = date_utils.compute_starting_date(ending_date)

        phone = normalize_phone(data.phone)
        phone_error = validate_phone(phone)
        if phone_error:
            errors.append(phone_error)
        gmail = (data.gmail or "").strip()
        gmail_error = validate_gmail(gmail)
        if gmail_error:
            errors.append(gmail_error)

        if errors:
            raise ValidationError(errors)

        return {
            "name": name,
            "pc": pc,
            "shift": shift,
            "course": course,
            "starting_date": starting_date,
            "ending_date": ending_date,
            "phone": phone,
            "gmail": gmail,
            "exam_date": exam_date,
        }

    # ------------------------------------------------------------------- writes
    def create_allocation(self, data):
        """Validate, check conflicts and save. Returns the new allocation id."""
        with self.db.transaction() as conn:
            v = self._validate(conn, data)
            shift = v["shift"]
            new_id = self._save(conn, v, shift.start_time, shift.end_time)
            activity_service.log(conn, "Booked", new_id, self._summary(v))
            return new_id

    @staticmethod
    def _summary(v):
        fmt = date_utils.format_display_date
        return (f"{v['name']} · {v['course']} · {v['pc'].ip_address} · Shift {v['shift'].shift_number} · "
                f"{fmt(v['starting_date'])} → {fmt(v['ending_date'])}")

    def update_allocation(self, allocation_id, data, action="Edited", details=None):
        with self.db.transaction() as conn:
            existing = self._get_allocation(conn, allocation_id)
            if existing is None:
                raise ValidationError([f"Allocation #{allocation_id} was not found."])
            if existing.status == STATUS_CANCELLED:
                raise ValidationError(["Cancelled allocations cannot be edited."])
            v = self._validate(conn, data, existing=existing)
            if v["shift"].shift_number == existing.shift_number:
                # Keep the timing the allocation was originally saved with.
                start_time, end_time = existing.shift_start_time, existing.shift_end_time
            else:
                start_time, end_time = v["shift"].start_time, v["shift"].end_time
            self._save(conn, v, start_time, end_time, existing=existing)
            activity_service.log(conn, action, allocation_id, details if details is not None else self._summary(v))

    def _save(self, conn, v, start_time, end_time, existing=None):
        pc = v["pc"]
        conflicts = find_conflicts(
            conn, pc.id, v["starting_date"], v["ending_date"], start_time, end_time,
            exclude_allocation_id=existing.id if existing else None,
        )
        if conflicts:
            raise ConflictError(conflicts)
        # Repair periods block new bookings and moves into them; editing other
        # details of a booking that already sits on the machine stays possible.
        moved = (existing is None or existing.pc_id != pc.id
                 or existing.starting_date != v["starting_date"] or existing.ending_date != v["ending_date"])
        if moved:
            repairs = maintenance_service.overlapping(conn, pc.id, v["starting_date"], v["ending_date"])
            if repairs:
                raise ConflictError(repairs)

        now = date_utils.now_timestamp()
        candidate_id = get_or_create_candidate(conn, v["name"], v["phone"], v["gmail"], now)
        actual_start, actual_end = date_utils.allocation_bounds(
            v["starting_date"], v["ending_date"], start_time, end_time
        )
        values = (
            pc.category_id, pc.id, candidate_id, v["course"], v["shift"].shift_number,
            start_time, end_time,
            date_utils.to_iso_date(v["starting_date"]), date_utils.to_iso_date(v["ending_date"]),
            date_utils.to_iso_datetime(actual_start), date_utils.to_iso_datetime(actual_end),
        )
        if existing is None:
            cur = conn.execute(
                """
                INSERT INTO allocations (
                    category_id, pc_id, candidate_id, course, shift_number,
                    shift_start_time, shift_end_time, starting_date, ending_date,
                    actual_start, actual_end, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values + (STATUS_ACTIVE, now, now),
            )
            if v.get("exam_date") is not None:
                conn.execute("UPDATE allocations SET exam_date = ? WHERE id = ?",
                             (date_utils.to_iso_date(v["exam_date"]), cur.lastrowid))
            conn.execute("UPDATE allocations SET created_by = ? WHERE id = ?", (session.username(), cur.lastrowid))
            return cur.lastrowid
        prev_candidate_id = existing.candidate_id if existing else None
        conn.execute(
            """
            UPDATE allocations SET
                category_id = ?, pc_id = ?, candidate_id = ?, course = ?, shift_number = ?,
                shift_start_time = ?, shift_end_time = ?, starting_date = ?, ending_date = ?,
                actual_start = ?, actual_end = ?, updated_at = ?
            WHERE id = ?
            """,
            values + (now, existing.id),
        )
        if prev_candidate_id and prev_candidate_id != candidate_id:
            conn.execute(
                "DELETE FROM candidates WHERE id = ? AND NOT EXISTS "
                "(SELECT 1 FROM allocations WHERE candidate_id = ?)",
                (prev_candidate_id, prev_candidate_id),
            )
        return existing.id

    def cancel_allocation(self, allocation_id, reason=""):
        """Mark as cancelled; the record is kept in history."""
        with self.db.transaction() as conn:
            existing = self._get_allocation(conn, allocation_id)
            if existing is None:
                raise ValidationError([f"Allocation #{allocation_id} was not found."])
            if existing.status == STATUS_CANCELLED:
                raise ValidationError(["This allocation is already cancelled."])
            conn.execute(
                "UPDATE allocations SET status = ?, cancel_reason = ?, updated_at = ? WHERE id = ?",
                (STATUS_CANCELLED, (reason or "").strip() or None,
                 date_utils.now_timestamp(), allocation_id),
            )
            activity_service.log(conn, "Cancelled", allocation_id,
                                 f"{existing.candidate_name} · {existing.ip_address}"
                                 + (f" · Reason: {reason.strip()}" if (reason or "").strip() else ""))

    def delete_allocation(self, allocation_id):
        """Permanently remove an allocation (and its candidate if unused)."""
        if not session.is_admin():
            raise ValidationError(["Only an Admin can delete a booking permanently. Use Cancel instead."])
        with self.db.transaction() as conn:
            existing = self._get_allocation(conn, allocation_id)
            if existing is None:
                raise ValidationError([f"Allocation #{allocation_id} was not found."])
            conn.execute("DELETE FROM allocations WHERE id = ?", (allocation_id,))
            activity_service.log(conn, "Deleted permanently", allocation_id,
                                 f"{existing.candidate_name} · {existing.phone} · {existing.ip_address}")
            conn.execute(
                "DELETE FROM candidates WHERE id = ? AND NOT EXISTS "
                "(SELECT 1 FROM allocations WHERE candidate_id = ?)",
                (existing.candidate_id, existing.candidate_id),
            )

    def set_email_status(self, allocation_id, status, error=None):
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE allocations SET email_status = ?, email_error = ?, "
                "email_sent_at = CASE WHEN ? = 'Sent' THEN ? ELSE email_sent_at END WHERE id = ?",
                (status, error, status, date_utils.now_timestamp(), allocation_id),
            )

    # ------------------------------------------------------------- availability
    def _shift_timing(self, conn, shift_number, exclude_allocation_id=None):
        """Timing used when saving: an edited allocation keeps its saved timing
        if its shift is unchanged, otherwise the current shift template."""
        if exclude_allocation_id is not None:
            row = conn.execute(
                "SELECT shift_number, shift_start_time, shift_end_time FROM allocations WHERE id = ?",
                (exclude_allocation_id,),
            ).fetchone()
            if row and row["shift_number"] == shift_number:
                return row["shift_start_time"], row["shift_end_time"]
        row = conn.execute(
            "SELECT start_time, end_time FROM shift_templates WHERE shift_number = ?", (shift_number,)
        ).fetchone()
        return (row["start_time"], row["end_time"]) if row else None

    def check_availability(self, pc_id, shift_number, ending_date, exclude_allocation_id=None):
        """Conflicts a booking with this exam date would have (empty = free)."""
        starting = date_utils.compute_starting_date(ending_date)
        with self.db.read() as conn:
            timing = self._shift_timing(conn, shift_number, exclude_allocation_id)
            if timing is None:
                return []
            return find_conflicts(conn, pc_id, starting, ending_date, *timing,
                                  exclude_allocation_id=exclude_allocation_id)

    def check_availability_no_exam(self, pc_id, shift_number, starting_date, exclude_allocation_id=None):
        """Conflicts for a single-day no-exam booking (empty = free)."""
        with self.db.read() as conn:
            timing = self._shift_timing(conn, shift_number, exclude_allocation_id)
            if timing is None:
                return []
            return find_conflicts(conn, pc_id, starting_date, starting_date, *timing,
                                  exclude_allocation_id=exclude_allocation_id)

    def next_available_exam_date(self, pc_id, shift_number, ending_date, exclude_allocation_id=None):
        """Earliest exam date on/after ending_date whose whole booking period is free."""
        candidate = ending_date
        for _ in range(200):
            conflicts = self.check_availability(pc_id, shift_number, candidate, exclude_allocation_id)
            if not conflicts:
                return candidate
            # Start the next try the day after the latest conflicting booking ends.
            candidate = max(c.ending_date for c in conflicts) + timedelta(
                days=config.STARTING_DATE_OFFSET_DAYS + 1)
        return None

    def get_free_slots(self, start_day):
        """PCs that can take a full booking starting on start_day
        (start_day .. start_day + 10 days) in each shift.
        Returns {shift_number: {category_id: [PC, ...]}}."""
        end_day = start_day + timedelta(days=config.STARTING_DATE_OFFSET_DAYS)
        repair = maintenance_service.blocked_pc_ids(self.db, start_day, end_day)
        pcs = [pc for pc in self.list_pcs() if pc.id not in repair]
        shifts = self.list_shifts()
        window_start = datetime.combine(start_day, datetime.min.time())
        window_end = datetime.combine(end_day + timedelta(days=2), datetime.min.time())
        with self.db.read() as conn:
            rows = conn.execute(
                "SELECT pc_id, shift_start_time, shift_end_time, starting_date, ending_date "
                "FROM allocations WHERE status != ? AND actual_start < ? AND actual_end > ?",
                (STATUS_CANCELLED, date_utils.to_iso_datetime(window_end),
                 date_utils.to_iso_datetime(window_start)),
            ).fetchall()
        busy = {}
        for r in rows:
            busy.setdefault(r["pc_id"], []).append(r)

        result = {}
        for shift in shifts:
            new_sessions = list(date_utils.iter_sessions(
                start_day, end_day, shift.start_time, shift.end_time))
            per_category = result.setdefault(shift.shift_number, {})
            for pc in pcs:
                blocked = any(
                    first_overlap(new_sessions, date_utils.iter_sessions(
                        date_utils.from_iso_date(r["starting_date"]),
                        date_utils.from_iso_date(r["ending_date"]),
                        r["shift_start_time"], r["shift_end_time"])) is not None
                    for r in busy.get(pc.id, [])
                )
                if not blocked:
                    per_category.setdefault(pc.category_id, []).append(pc)
        return result

    def get_dashboard_stats(self, day):
        iso = date_utils.to_iso_date(day)
        week_end = date_utils.to_iso_date(day + timedelta(days=6))
        with self.db.read() as conn:
            total_pcs = conn.execute("SELECT COUNT(*) FROM pcs WHERE is_active = 1").fetchone()[0]
            total_shifts = conn.execute("SELECT COUNT(*) FROM shift_templates").fetchone()[0]
            booked = conn.execute(
                "SELECT COUNT(*) FROM allocations a JOIN pcs p ON p.id = a.pc_id "
                "WHERE p.is_active = 1 AND a.status != ? AND a.starting_date <= ? AND a.ending_date >= ?",
                (STATUS_CANCELLED, iso, iso),
            ).fetchone()[0]
            exams = conn.execute(
                "SELECT COUNT(*) FROM allocations WHERE status != ? AND ending_date BETWEEN ? AND ?",
                (STATUS_CANCELLED, iso, week_end),
            ).fetchone()[0]
        total_slots = total_pcs * total_shifts
        return {
            "total_pcs": total_pcs,
            "total_slots": total_slots,
            "booked_today": booked,
            "free_today": max(total_slots - booked, 0),
            "exams_this_week": exams,
        }

    def set_whatsapp_status(self, allocation_id, status, error=None):
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE allocations SET whatsapp_status = ?, whatsapp_error = ?, "
                "whatsapp_sent_at = CASE WHEN ? = 'Sent' THEN ? ELSE whatsapp_sent_at END WHERE id = ?",
                (status, error, status, date_utils.now_timestamp(), allocation_id),
            )

    def count_failed_emails(self):
        """Count non-cancelled allocations with failed email status."""
        with self.db.read() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM allocations WHERE status != ? AND email_status = 'Failed'",
                (STATUS_CANCELLED,),
            ).fetchone()[0]


    # ------------------------------------------------------------------ queries
    def get_allocation(self, allocation_id):
        with self.db.read() as conn:
            return self._get_allocation(conn, allocation_id)

    def _get_allocation(self, conn, allocation_id):
        row = conn.execute(ALLOCATION_SELECT + " WHERE a.id = ?", (allocation_id,)).fetchone()
        return Allocation.from_row(row) if row else None

    def search_allocations(self, text=None, category_id=None, pc_id=None,
                           date_from=None, date_to=None, status=None,
                           exam_from=None, exam_to=None, include_cancelled=True,
                           shift_number=None, course=None, now=None):
        """date_from/date_to: allocations whose period overlaps the range.
        exam_from/exam_to: allocations whose Exam / Ending Date is in the range.
        status: 'Active', 'Completed' or 'Cancelled' (display status)."""
        now = now or datetime.now()
        now_iso = date_utils.to_iso_datetime(now)
        sql = ALLOCATION_SELECT + " WHERE 1 = 1"
        params = []
        if text and text.strip():
            like = f"%{text.strip()}%"
            sql += (" AND (c.name LIKE ? OR c.phone LIKE ? OR c.gmail LIKE ?"
                    " OR a.course LIKE ? OR p.ip_address LIKE ?)")
            params += [like] * 5
        if category_id is not None:
            sql += " AND a.category_id = ?"
            params.append(category_id)
        if pc_id is not None:
            sql += " AND a.pc_id = ?"
            params.append(pc_id)
        if shift_number is not None:
            sql += " AND a.shift_number = ?"
            params.append(shift_number)
        if course and course.strip():
            sql += " AND a.course = ? COLLATE NOCASE"
            params.append(course.strip())

        if date_from is not None:
            sql += " AND a.ending_date >= ?"
            params.append(date_utils.to_iso_date(date_from))
        if date_to is not None:
            sql += " AND a.starting_date <= ?"
            params.append(date_utils.to_iso_date(date_to))
        if exam_from is not None:
            sql += " AND a.ending_date >= ?"
            params.append(date_utils.to_iso_date(exam_from))
        if exam_to is not None:
            sql += " AND a.ending_date <= ?"
            params.append(date_utils.to_iso_date(exam_to))
        if not include_cancelled:
            sql += " AND a.status != ?"
            params.append(STATUS_CANCELLED)
        if status == STATUS_CANCELLED:
            sql += " AND a.status = ?"
            params.append(STATUS_CANCELLED)
        elif status == STATUS_ACTIVE:
            sql += " AND a.status = ? AND a.actual_end > ?"
            params += [STATUS_ACTIVE, now_iso]
        elif status == STATUS_COMPLETED:
            sql += " AND a.status = ? AND a.actual_end <= ?"
            params += [STATUS_ACTIVE, now_iso]
        sql += " ORDER BY a.starting_date DESC, a.category_id, pc_sort, a.shift_number, a.id"
        with self.db.read() as conn:
            return [Allocation.from_row(r) for r in conn.execute(sql, params).fetchall()]

    def get_shift_status_for_date(self, category_id, day):
        """{pc_id: {shift_number: Allocation}} for non-cancelled allocations
        whose shift session begins on `day`. Missing entries are Available."""
        iso = date_utils.to_iso_date(day)
        with self.db.read() as conn:
            rows = conn.execute(
                ALLOCATION_SELECT
                + " WHERE p.category_id = ? AND a.status != ?"
                  " AND a.starting_date <= ? AND a.ending_date >= ?"
                  " ORDER BY a.id",
                (category_id, STATUS_CANCELLED, iso, iso),
            ).fetchall()
        result = {}
        for row in rows:
            alloc = Allocation.from_row(row)
            result.setdefault(alloc.pc_id, {}).setdefault(alloc.shift_number, alloc)
        return result

    def get_shift_status_with_upcoming(self, category_id, day):
        """{pc_id: {shift_number: Allocation}} for non-cancelled allocations.
        If an allocation is active on `day` (starting_date <= day <= ending_date),
        it is returned. If no allocation is active on `day`, the earliest upcoming
        allocation (starting_date > day) is returned. Missing entries are Available."""
        iso = date_utils.to_iso_date(day)
        with self.db.read() as conn:
            active_rows = conn.execute(
                ALLOCATION_SELECT
                + " WHERE p.category_id = ? AND a.status != ?"
                  " AND a.starting_date <= ? AND a.ending_date >= ?"
                  " ORDER BY a.id",
                (category_id, STATUS_CANCELLED, iso, iso),
            ).fetchall()
            upcoming_rows = conn.execute(
                ALLOCATION_SELECT
                + " WHERE p.category_id = ? AND a.status != ?"
                  " AND a.starting_date > ?"
                  " ORDER BY a.starting_date ASC, a.id ASC",
                (category_id, STATUS_CANCELLED, iso),
            ).fetchall()
        result = {}
        for row in active_rows:
            alloc = Allocation.from_row(row)
            result.setdefault(alloc.pc_id, {})[alloc.shift_number] = alloc
        for row in upcoming_rows:
            alloc = Allocation.from_row(row)
            pc_shifts = result.setdefault(alloc.pc_id, {})
            if alloc.shift_number not in pc_shifts:
                pc_shifts[alloc.shift_number] = alloc
        return result

    def count_open_allocations(self, pc_id, now=None):
        """Non-cancelled allocations on a PC that have not finished yet."""
        now_iso = date_utils.to_iso_datetime(now or datetime.now())
        with self.db.read() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM allocations WHERE pc_id = ? AND status != ? AND actual_end > ?",
                (pc_id, STATUS_CANCELLED, now_iso),
            ).fetchone()[0]
