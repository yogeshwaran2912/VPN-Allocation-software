/* Booking rules: a line-by-line copy of the PC software (services/booking_service.py,
   allocation_service.py, conflict_service.py, date_utils.py, validation.py), so the
   phone and the PCs always agree. Dates are "naive" local dates like on the PC. */
"use strict";

const BOOKING_DAYS = 10;           // Ending Date = Starting Date + 10 (config.STARTING_DATE_OFFSET_DAYS)
const STATUS_ACTIVE = "Active", STATUS_CANCELLED = "Cancelled";
const COMPANY = "Advantage Pro";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/* ---------------------------------------------------------------- dates */
const D = {
  // A "day" is the number of days since 1970-01-01; a "moment" is minutes since then.
  today() { const n = new Date(); return Math.floor(Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()) / 864e5); },
  nowMinutes() { const n = new Date(); return Math.floor(Date.UTC(n.getFullYear(), n.getMonth(), n.getDate(), n.getHours(), n.getMinutes()) / 6e4); },
  fromIso(s) { const [y, m, d] = s.split("-").map(Number); return Math.floor(Date.UTC(y, m - 1, d) / 864e5); },
  toIso(day) { return new Date(day * 864e5).toISOString().slice(0, 10); },
  display(day) {
    if (day === null || day === undefined) return "";
    const t = new Date(day * 864e5);
    return String(t.getUTCDate()).padStart(2, "0") + "-" + MONTHS[t.getUTCMonth()] + "-" + t.getUTCFullYear();
  },
  hhmm(s) { const [h, m] = s.split(":").map(Number); return h * 60 + m; },
  momentIso(min) { const t = new Date(min * 6e4); return t.toISOString().slice(0, 16).replace("T", " "); },
  stamp() {
    const n = new Date(), p = v => String(v).padStart(2, "0");
    return `${n.getFullYear()}-${p(n.getMonth() + 1)}-${p(n.getDate())} ${p(n.getHours())}:${p(n.getMinutes())}:${p(n.getSeconds())}`;
  },
  time12(s) {
    let [h, m] = s.split(":").map(Number);
    const ap = h >= 12 ? "PM" : "AM";
    h = h % 12 || 12;
    return String(h).padStart(2, "0") + ":" + String(m).padStart(2, "0") + " " + ap;
  },
  endsNextDay(start, end) { return D.hhmm(end) <= D.hhmm(start); },
  timing(start, end) { return `${D.time12(start)} to ${D.time12(end)}` + (D.endsNextDay(start, end) ? " next day" : ""); },
  shiftLabel(n, start, end) { return `Shift ${n} — ${D.timing(start, end)}`; },
  /** [start, end] minutes of the shift session that begins on `day`. */
  session(day, start, end) {
    const s = day * 1440 + D.hhmm(start);
    let e = day * 1440 + D.hhmm(end);
    if (e <= s) e += 1440;
    return [s, e];
  },
  sessions(fromDay, toDay, start, end) {
    const out = [];
    for (let d = fromDay; d <= toDay; d++) out.push(D.session(d, start, end));
    return out;
  },
};

function firstOverlap(newSessions, existing) {
  for (const [exS, exE] of existing) {
    for (const [nS, nE] of newSessions) {
      if (nS >= exE) break;
      if (exS < nE && exE > nS) return exS;
    }
  }
  return null;
}

/* ----------------------------------------------------------- validation */
const V = {
  normalizePhone(value) {
    let v = String(value || "").trim().replace(/[\s\-().]/g, "");
    if (v.startsWith("00") && v.length > 2) v = "+" + v.slice(2);
    if (v.startsWith("+91") && v.length === 13 && /^\d+$/.test(v.slice(1))) v = v.slice(3);
    return v;
  },
  phoneError(v) {
    const hint = "For other countries type + and the country code first, e.g. +971 50 123 4567.";
    if (!v) return "Phone Number is required.";
    if (v.startsWith("+")) {
      const d = v.slice(1);
      if (!/^[0-9]+$/.test(d)) return "After + type digits only (country code and number).";
      if (d.startsWith("0")) return "The country code after + cannot start with 0 (e.g. +971, +1, +44).";
      if (d.length < 8 || d.length > 15) return `An international number has 8 to 15 digits after + (you entered ${d.length}).`;
      return null;
    }
    if (!/^[0-9]+$/.test(v)) return "Phone Number must contain digits only (no letters or symbols). " + hint;
    if (v.length !== 10) return `An Indian number needs exactly 10 digits (you entered ${v.length}). ` + hint;
    return null;
  },
  gmailError(value) {
    const v = String(value || "").trim();
    if (!v) return "Gmail ID is required.";
    const local = v.split("@")[0];
    const re = /^[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}$/;
    if (!re.test(v) || v.includes("..") || local.startsWith(".") || local.endsWith("."))
      return "Gmail ID is not a valid email address (example: name@gmail.com).";
    return null;
  },
  name(v) { return String(v || "").trim().replace(/\s+/g, " "); },
  waNumber(phone, code) {
    phone = String(phone || "").trim();
    const digits = phone.replace(/\D/g, "");
    if (phone.startsWith("+")) return digits;
    return digits.length === 10 ? (code || "91") + digits : digits;
  },
};

/* -------------------------------------------------------------- queries */
const ALLOC_SELECT = `
  SELECT a.*, c.name AS candidate_name, c.phone, c.gmail,
         p.ip_address, p.label AS pc_label, p.sort_order AS pc_sort,
         p.username AS pc_username, p.password AS pc_password_stored,
         cat.name AS category_name
  FROM allocations a
  JOIN candidates c ON c.id = a.candidate_id
  JOIN pcs p ON p.id = a.pc_id
  JOIN categories cat ON cat.id = a.category_id`;

function alloc(row) {
  if (!row) return null;
  const a = Object.assign({}, row);
  a.start = D.fromIso(row.starting_date);
  a.end = D.fromIso(row.ending_date);
  a.exam = row.exam_date ? D.fromIso(row.exam_date) : null;
  a.shift_label = D.shiftLabel(row.shift_number, row.shift_start_time, row.shift_end_time);
  const now = D.momentIso(D.nowMinutes());
  a.display_status = row.status === STATUS_CANCELLED ? "Cancelled" : (row.actual_end <= now ? "Completed" : "Active");
  a.upcoming = a.start > D.today();
  return a;
}

const Rules = {
  user: null,   // signed-in staff {username, full_name, role}

  username() { return (this.user && this.user.username) || "phone"; },

  async settings() {
    const rows = await DB.query("SELECT key, value FROM app_settings WHERE key IN (?, ?)",
                                ["email_sender_name", "wa_country_code"]);
    const s = {};
    rows.forEach(r => { s[r.key] = r.value; });
    return { company: s.email_sender_name || COMPANY, code: s.wa_country_code || "91" };
  },

  async courseOptions() {
    return DB.query("SELECT c.name, c.category_id, cat.name AS category_name FROM courses c " +
                    "JOIN categories cat ON cat.id = c.category_id ORDER BY cat.sort_order, c.sort_order, c.id");
  },

  async activeBooking(phone, tx) {
    const sql = ALLOC_SELECT + " WHERE c.phone = ? AND a.status = ? AND a.actual_end > ? ORDER BY a.actual_start LIMIT 1";
    const args = [phone, STATUS_ACTIVE, D.momentIso(D.nowMinutes())];
    const row = tx ? await tx.one(sql, args) : await DB.one(sql, args);
    return alloc(row);
  },

  async knownCandidate(phone) {
    return DB.one("SELECT name, gmail FROM candidates WHERE phone = ? ORDER BY updated_at DESC, id DESC LIMIT 1", [phone]);
  },

  async get(id) { return alloc(await DB.one(ALLOC_SELECT + " WHERE a.id = ?", [id])); },

  /** AllocationService.search_allocations. f: {text, category_id, pc_id, date_from, date_to,
   *  exam_from, exam_to, status, include_cancelled, shift_number, course, limit} (days as numbers). */
  async search(f) {
    f = f || {};
    let sql = ALLOC_SELECT + " WHERE 1 = 1";
    const args = [];
    if (f.text && f.text.trim()) {
      const like = "%" + f.text.trim() + "%";
      sql += " AND (c.name LIKE ? OR c.phone LIKE ? OR c.gmail LIKE ? OR a.course LIKE ? OR p.ip_address LIKE ?)";
      args.push(like, like, like, like, like);
    }
    if (f.category_id != null) { sql += " AND a.category_id = ?"; args.push(f.category_id); }
    if (f.pc_id != null) { sql += " AND a.pc_id = ?"; args.push(f.pc_id); }
    if (f.shift_number != null) { sql += " AND a.shift_number = ?"; args.push(f.shift_number); }
    if (f.course) { sql += " AND a.course = ? COLLATE NOCASE"; args.push(f.course); }
    if (f.date_from != null) { sql += " AND a.ending_date >= ?"; args.push(D.toIso(f.date_from)); }
    if (f.date_to != null) { sql += " AND a.starting_date <= ?"; args.push(D.toIso(f.date_to)); }
    if (f.exam_from != null) { sql += " AND a.ending_date >= ?"; args.push(D.toIso(f.exam_from)); }
    if (f.exam_to != null) { sql += " AND a.ending_date <= ?"; args.push(D.toIso(f.exam_to)); }
    if (f.include_cancelled === false) { sql += " AND a.status != ?"; args.push(STATUS_CANCELLED); }
    const now = D.momentIso(D.nowMinutes());
    if (f.status === "Active") { sql += " AND a.status = ? AND a.actual_end > ?"; args.push(STATUS_ACTIVE, now); }
    else if (f.status === "Completed") { sql += " AND a.status = ? AND a.actual_end <= ?"; args.push(STATUS_ACTIVE, now); }
    else if (f.status === "Cancelled") { sql += " AND a.status = ?"; args.push(STATUS_CANCELLED); }
    sql += " ORDER BY a.starting_date DESC, a.category_id, pc_sort, a.shift_number, a.id";
    if (f.limit) sql += " LIMIT " + Number(f.limit);
    return (await DB.query(sql, args)).map(alloc);
  },

  async lookups() {
    const [cats, pcs, shifts, courses] = await DB.many([
      ["SELECT * FROM categories ORDER BY sort_order, id", []],
      ["SELECT * FROM pcs ORDER BY category_id, sort_order, id", []],
      ["SELECT * FROM shift_templates ORDER BY shift_number", []],
      ["SELECT c.*, cat.name AS category_name FROM courses c JOIN categories cat ON cat.id = c.category_id " +
       "ORDER BY c.category_id, c.sort_order, c.id", []],
    ]);
    shifts.forEach(s => { s.label = D.shiftLabel(s.shift_number, s.start_time, s.end_time); s.timing = D.timing(s.start_time, s.end_time); });
    return { cats, pcs, shifts, courses };
  },

  /* ---------- conflicts (conflict_service.find_conflicts) and repairs (maintenance_service.overlapping) */
  async conflicts(q, pcId, startDay, endDay, st, et, excludeId) {
    if (endDay < startDay) return [];
    const mine = D.sessions(startDay, endDay, st, et);
    const rows = await q(
      "SELECT a.id, a.shift_number, a.shift_start_time, a.shift_end_time, a.starting_date, a.ending_date, " +
      "c.name AS candidate_name, p.ip_address, p.label AS pc_label FROM allocations a " +
      "JOIN candidates c ON c.id = a.candidate_id JOIN pcs p ON p.id = a.pc_id " +
      "WHERE a.pc_id = ? AND a.status != ? AND a.actual_start < ? AND a.actual_end > ? AND (? IS NULL OR a.id != ?) " +
      "ORDER BY a.actual_start",
      [pcId, STATUS_CANCELLED, D.momentIso(mine[mine.length - 1][1]), D.momentIso(mine[0][0]),
       excludeId == null ? null : excludeId, excludeId == null ? null : excludeId]);
    return rows.filter(r => firstOverlap(mine, D.sessions(D.fromIso(r.starting_date), D.fromIso(r.ending_date),
                                                           r.shift_start_time, r.shift_end_time)) !== null)
      .map(r => Object.assign(r, { start: D.fromIso(r.starting_date), end: D.fromIso(r.ending_date) }));
  },
  async repairs(q, pcId, startDay, endDay) {
    return q("SELECT m.*, p.label AS pc_label, p.ip_address FROM v3_pc_maintenance m JOIN pcs p ON p.id = m.pc_id " +
             "WHERE m.pc_id = ? AND m.from_date <= ? AND m.to_date >= ? ORDER BY m.from_date",
             [pcId, D.toIso(endDay), D.toIso(startDay)]);
  },
  describeConflict(c) {
    return `PC ${c.ip_address} (${c.pc_label}) is already allocated to ${c.candidate_name} (allocation #${c.id}) in ` +
           `Shift ${c.shift_number} (${D.timing(c.shift_start_time, c.shift_end_time)}) from ${D.display(c.start)} to ${D.display(c.end)}.`;
  },
  describeRepair(r) {
    return `PC ${r.ip_address} (${r.pc_label}) is under repair from ${D.display(D.fromIso(r.from_date))} to ` +
           `${D.display(D.fromIso(r.to_date))}${r.reason ? " (" + r.reason + ")" : ""}. Choose another machine or dates.`;
  },

  /** Free / busy check for the Edit and Allocate forms (check_availability). */
  async availability(pcId, shiftNumber, endDay, excludeId) {
    const startDay = endDay - BOOKING_DAYS;
    const q = (s, a) => DB.query(s, a);
    let st, et;
    if (excludeId != null) {
      const row = await DB.one("SELECT shift_number, shift_start_time, shift_end_time FROM allocations WHERE id = ?", [excludeId]);
      if (row && row.shift_number === shiftNumber) { st = row.shift_start_time; et = row.shift_end_time; }
    }
    if (!st) {
      const sh = await DB.one("SELECT start_time, end_time FROM shift_templates WHERE shift_number = ?", [shiftNumber]);
      if (!sh) return { conflicts: [] };
      st = sh.start_time; et = sh.end_time;
    }
    return { conflicts: await this.conflicts(q, pcId, startDay, endDay, st, et, excludeId), startDay, st, et };
  },
  async nextAvailableExamDate(pcId, shiftNumber, endDay, excludeId) {
    let cand = endDay;
    for (let i = 0; i < 200; i++) {
      const r = await this.availability(pcId, shiftNumber, cand, excludeId);
      if (!r.conflicts.length) return cand;
      cand = Math.max(...r.conflicts.map(c => c.end)) + BOOKING_DAYS + 1;
    }
    return null;
  },

  /* ---------- AllocationService._validate + _save (create and update) */
  async _validate(tx, d, existing) {
    const errors = [];
    const name = V.name(d.name); if (!name) errors.push("Candidate Name is required.");
    const pc = await tx.one("SELECT * FROM pcs WHERE id = ?", [d.pc_id]);
    if (!pc) errors.push("The selected PC does not exist.");
    else if (!pc.is_active && (!existing || existing.pc_id !== pc.id)) errors.push(`PC ${pc.ip_address} is deactivated and cannot be allocated.`);
    let shift = null;
    if (d.shift_number == null) errors.push("Please select a Shift.");
    else {
      shift = await tx.one("SELECT * FROM shift_templates WHERE shift_number = ?", [d.shift_number]);
      if (!shift) errors.push("The selected Shift is not valid.");
    }
    const course = String(d.course || "").trim();
    if (!course) errors.push("Please select a Course.");
    else if (pc) {
      const offered = (await tx.rows("SELECT name FROM courses WHERE category_id = ?", [pc.category_id])).map(r => r.name);
      if (!offered.includes(course) && (!existing || existing.course !== course)) errors.push(`Course '${course}' is not offered in this PC's category.`);
    }
    let start, end;
    if (d.explicit) {
      start = d.start; end = d.end;
      if (end < start) errors.push("Ending Date cannot be before the Starting Date.");
      else if (d.exam != null && d.exam < start) errors.push("Exam Date cannot be before the Starting Date.");
    } else {
      end = d.end;
      if (end == null) errors.push("Please select a valid Exam / Ending Date.");
      else start = end - BOOKING_DAYS;
    }
    const phone = V.normalizePhone(d.phone); const pe = V.phoneError(phone); if (pe) errors.push(pe);
    const gmail = String(d.gmail || "").trim(); const ge = V.gmailError(gmail); if (ge) errors.push(ge);
    if (errors.length) throw new UserError(errors);
    return { name, pc, shift, course, start, end, phone, gmail, exam: d.exam != null ? d.exam : null };
  },
  async _save(tx, v, st, et, existing) {
    const q = (s, a) => tx.rows(s, a);
    const clashes = await this.conflicts(q, v.pc.id, v.start, v.end, st, et, existing ? existing.id : null);
    if (clashes.length) throw new UserError(clashes.map(c => this.describeConflict(c)).concat(
      ["The allocation was not saved. Choose another shift, date or PC."]));
    const moved = !existing || existing.pc_id !== v.pc.id || existing.start !== v.start || existing.end !== v.end;
    if (moved) {
      const reps = await this.repairs(q, v.pc.id, v.start, v.end);
      if (reps.length) throw new UserError(reps.map(r => this.describeRepair(r)));
    }
    const now = D.stamp();
    const cand = await tx.one("SELECT id FROM candidates WHERE name = ? COLLATE NOCASE AND phone = ? AND gmail = ? COLLATE NOCASE ORDER BY id LIMIT 1",
                              [v.name, v.phone, v.gmail]);
    const candidateId = cand ? cand.id : (await tx.execute(
      "INSERT INTO candidates (name, phone, gmail, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
      [v.name, v.phone, v.gmail, now, now])).lastId;
    const first = D.session(v.start, st, et)[0], last = D.session(v.end, st, et)[1];
    const values = [v.pc.category_id, v.pc.id, candidateId, v.course, v.shift.shift_number, st, et,
                    D.toIso(v.start), D.toIso(v.end), D.momentIso(first), D.momentIso(last)];
    if (!existing) {
      const res = await tx.execute(
        "INSERT INTO allocations (category_id, pc_id, candidate_id, course, shift_number, shift_start_time, shift_end_time, " +
        "starting_date, ending_date, actual_start, actual_end, status, created_at, updated_at, exam_date, created_by) " +
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        values.concat([STATUS_ACTIVE, now, now, v.exam != null ? D.toIso(v.exam) : null, this.username()]));
      return res.lastId;
    }
    await tx.execute(
      "UPDATE allocations SET category_id = ?, pc_id = ?, candidate_id = ?, course = ?, shift_number = ?, " +
      "shift_start_time = ?, shift_end_time = ?, starting_date = ?, ending_date = ?, actual_start = ?, actual_end = ?, " +
      "updated_at = ? WHERE id = ?", values.concat([now, existing.id]));
    if (existing.candidate_id && existing.candidate_id !== candidateId) {
      await tx.execute("DELETE FROM candidates WHERE id = ? AND NOT EXISTS (SELECT 1 FROM allocations WHERE candidate_id = ?)",
                       [existing.candidate_id, existing.candidate_id]);
    }
    return existing.id;
  },
  summary(v) {
    return `${v.name} · ${v.course} · ${v.pc.ip_address} · Shift ${v.shift.shift_number} · ${D.display(v.start)} → ${D.display(v.end)}`;
  },
  async log(tx, action, allocationId, details) {
    await tx.execute("INSERT INTO v3_activity_log (at, username, action, allocation_id, details) VALUES (?, ?, ?, ?, ?)",
                     [D.stamp(), this.username(), action, allocationId == null ? null : allocationId, details || ""]);
  },

  /** Machines → Allocate (AllocationService.create_allocation): Starting = Exam / Ending − 10. */
  async create(d) {
    return DB.transaction(async tx => {
      const v = await this._validate(tx, d, null);
      const id = await this._save(tx, v, v.shift.start_time, v.shift.end_time, null);
      await this.log(tx, "Booked", id, this.summary(v) + " (phone app)");
      return id;
    });
  },

  /** AllocationService.update_allocation. */
  async update(id, d, action, details) {
    return DB.transaction(async tx => {
      const existing = alloc(await tx.one(ALLOC_SELECT + " WHERE a.id = ?", [id]));
      if (!existing) throw new UserError([`Allocation #${id} was not found.`]);
      if (existing.status === STATUS_CANCELLED) throw new UserError(["Cancelled allocations cannot be edited."]);
      const v = await this._validate(tx, d, existing);
      const same = v.shift.shift_number === existing.shift_number;
      await this._save(tx, v, same ? existing.shift_start_time : v.shift.start_time,
                       same ? existing.shift_end_time : v.shift.end_time, existing);
      await this.log(tx, action || "Edited", id, (details != null ? details : this.summary(v)) + " (phone app)");
      return id;
    });
  },

  async remove(a) {
    if (!this.isAdmin()) throw new UserError(["Only an Admin can delete a booking permanently. Use Cancel instead."]);
    return DB.transaction(async tx => {
      const row = await tx.one("SELECT candidate_id FROM allocations WHERE id = ?", [a.id]);
      if (!row) throw new UserError([`Allocation #${a.id} was not found.`]);
      await tx.execute("DELETE FROM allocations WHERE id = ?", [a.id]);
      await this.log(tx, "Deleted permanently", a.id, `${a.candidate_name} · ${a.phone} · ${a.ip_address} (phone app)`);
      await tx.execute("DELETE FROM candidates WHERE id = ? AND NOT EXISTS (SELECT 1 FROM allocations WHERE candidate_id = ?)",
                       [row.candidate_id, row.candidate_id]);
    });
  },

  isAdmin() { return !this.user || this.user.role === "admin"; },

  /* ---------- ChangeService: extend, change shift, move machine */
  _changeInput(a, over) {
    return Object.assign({ pc_id: a.pc_id, name: a.candidate_name, shift_number: a.shift_number, course: a.course,
                           start: a.start, end: a.end, exam: a.exam, phone: a.phone, gmail: a.gmail, explicit: true }, over);
  },
  async problems(a, pcId, shiftNumber, startDay, endDay) {
    const q = (s, x) => DB.query(s, x);
    let st, et;
    if (shiftNumber === a.shift_number) { st = a.shift_start_time; et = a.shift_end_time; }
    else {
      const sh = await DB.one("SELECT start_time, end_time FROM shift_templates WHERE shift_number = ?", [shiftNumber]);
      if (!sh) return ["That shift does not exist."];
      st = sh.start_time; et = sh.end_time;
    }
    const out = (await this.conflicts(q, pcId, startDay, endDay, st, et, a.id))
      .map(c => `Booked by ${c.candidate_name} until ${D.display(c.end)}`);
    if (pcId !== a.pc_id || startDay !== a.start || endDay !== a.end) {
      (await this.repairs(q, pcId, startDay, endDay)).forEach(r =>
        out.push(`Under repair ${D.display(D.fromIso(r.from_date))} → ${D.display(D.fromIso(r.to_date))}`));
    }
    return out;
  },
  async shiftOptions(a) {
    const shifts = await DB.query("SELECT * FROM shift_templates ORDER BY shift_number");
    const out = [];
    for (const s of shifts) {
      const label = D.shiftLabel(s.shift_number, s.start_time, s.end_time);
      if (s.shift_number === a.shift_number) { out.push({ key: s.shift_number, label, free: false, reason: "Current shift" }); continue; }
      const p = await this.problems(a, a.pc_id, s.shift_number, a.start, a.end);
      out.push({ key: s.shift_number, label, free: !p.length, reason: p.join("; ") });
    }
    return out;
  },
  async machineOptions(a) {
    const cats = new Set((await DB.query("SELECT category_id FROM courses WHERE name = ?", [a.course])).map(r => r.category_id));
    cats.add(a.category_id);
    const pcs = await DB.query("SELECT * FROM pcs WHERE is_active = 1 ORDER BY category_id, sort_order, id");
    const out = [];
    for (const pc of pcs) {
      if (!cats.has(pc.category_id) || pc.id === a.pc_id) continue;
      const p = await this.problems(a, pc.id, a.shift_number, a.start, a.end);
      out.push({ key: pc.id, label: `${pc.label}  ·  ${pc.ip_address}`, ip: pc.ip_address, free: !p.length, reason: p.join("; ") });
    }
    out.sort((x, y) => (x.free === y.free ? x.label.localeCompare(y.label) : x.free ? -1 : 1));
    return out;
  },
  async extend(a, days) {
    if (days < 1) throw new UserError(["Choose at least 1 extra day."]);
    const newEnd = a.end + days;
    await this.update(a.id, this._changeInput(a, { end: newEnd }), "Extended",
                      `${a.candidate_name}: ending date ${D.display(a.end)} → ${D.display(newEnd)} (+${days} day(s))`);
    return newEnd;
  },
  async changeShift(a, n) {
    if (n === a.shift_number) throw new UserError(["That is already the booking's shift."]);
    await this.update(a.id, this._changeInput(a, { shift_number: n }), "Shift changed",
                      `${a.candidate_name}: Shift ${a.shift_number} → Shift ${n}`);
  },
  async moveMachine(a, pcId, ip) {
    if (pcId === a.pc_id) throw new UserError(["The booking is already on that machine."]);
    await this.update(a.id, this._changeInput(a, { pc_id: pcId }), "Moved machine", `${a.candidate_name}: ${a.ip_address} → ${ip || pcId}`);
  },

  /** Free machine/shift slots for the whole 11-day period (BookingService.free_slots). */
  async freeSlots(course, startDay) {
    const endDay = startDay + BOOKING_DAYS;
    const winStart = D.momentIso(startDay * 1440), winEnd = D.momentIso((endDay + 2) * 1440);
    const [courses, shifts, pcs, repairs, busyRows] = await DB.many([
      ["SELECT c.name, c.category_id, cat.name AS category_name FROM courses c JOIN categories cat ON cat.id = c.category_id", []],
      ["SELECT * FROM shift_templates ORDER BY shift_number", []],
      ["SELECT * FROM pcs WHERE is_active = 1 ORDER BY category_id, sort_order, id", []],
      ["SELECT DISTINCT pc_id FROM v3_pc_maintenance WHERE from_date <= ? AND to_date >= ?", [D.toIso(endDay), D.toIso(startDay)]],
      ["SELECT pc_id, shift_start_time, shift_end_time, starting_date, ending_date FROM allocations " +
       "WHERE status != ? AND actual_start < ? AND actual_end > ?", [STATUS_CANCELLED, winEnd, winStart]],
    ]);
    const cats = {};
    courses.filter(c => c.name === course).forEach(c => { cats[c.category_id] = c.category_name; });
    const blocked = new Set(repairs.map(r => r.pc_id));
    const busy = {};
    busyRows.forEach(r => { (busy[r.pc_id] = busy[r.pc_id] || []).push(r); });
    const slots = [];
    for (const sh of shifts) {
      const mine = D.sessions(startDay, endDay, sh.start_time, sh.end_time);
      for (const pc of pcs) {
        if (!(pc.category_id in cats) || blocked.has(pc.id)) continue;
        const clash = (busy[pc.id] || []).some(r => firstOverlap(mine,
          D.sessions(D.fromIso(r.starting_date), D.fromIso(r.ending_date), r.shift_start_time, r.shift_end_time)) !== null);
        if (!clash) {
          slots.push({ pc_id: pc.id, pc_label: pc.label, ip_address: pc.ip_address, category_id: pc.category_id,
                       category_name: cats[pc.category_id], shift_number: sh.shift_number,
                       shift_label: D.shiftLabel(sh.shift_number, sh.start_time, sh.end_time),
                       timing_text: D.timing(sh.start_time, sh.end_time) });
        }
      }
    }
    return slots;
  },

  async nextFreeStart(course, after) {
    for (let i = 1; i <= 60; i++) {
      if ((await this.freeSlots(course, after + i)).length) return after + i;
    }
    return null;
  },

  /** BookingService.book: one transaction on the online database. Returns the new id. */
  async book(req, slot) {
    const errors = [];
    const phone = V.normalizePhone(req.phone);
    const pe = V.phoneError(phone); if (pe) errors.push(pe);
    const name = V.name(req.name); if (!name) errors.push("Candidate Name is required.");
    const gmail = String(req.gmail || "").trim(); const ge = V.gmailError(gmail); if (ge) errors.push(ge);
    if (req.start < D.today()) errors.push("Starting Date cannot be in the past.");
    if (req.exam !== null && req.exam < req.start) errors.push("Exam Date cannot be before the Starting Date.");
    if (errors.length) throw new UserError(errors);
    const startDay = req.start, endDay = req.start + BOOKING_DAYS;
    const user = this.username();

    return DB.transaction(async tx => {
      const existing = await this.activeBooking(phone, tx);
      if (existing) throw new UserError(["You have already booked 1 slot. Only after completing this slot can you book " +
                                         "another slot. Current slot ends on " + D.display(existing.end) + "."], existing);
      const pc = await tx.one("SELECT * FROM pcs WHERE id = ?", [slot.pc_id]);
      if (!pc) throw new UserError(["The selected PC does not exist."]);
      if (!pc.is_active) throw new UserError([`PC ${pc.ip_address} is deactivated and cannot be allocated.`]);
      const shift = await tx.one("SELECT * FROM shift_templates WHERE shift_number = ?", [slot.shift_number]);
      if (!shift) throw new UserError(["The selected Shift is not valid."]);
      const offered = await tx.rows("SELECT name FROM courses WHERE category_id = ?", [pc.category_id]);
      if (!offered.some(c => c.name === req.course)) throw new UserError([`Course '${req.course}' is not offered in this PC's category.`]);

      // conflict check (conflict_service.find_conflicts) + repair dates
      const mine = D.sessions(startDay, endDay, shift.start_time, shift.end_time);
      const rows = await tx.rows(
        "SELECT a.id, a.shift_number, a.shift_start_time, a.shift_end_time, a.starting_date, a.ending_date, " +
        "c.name AS candidate_name FROM allocations a JOIN candidates c ON c.id = a.candidate_id " +
        "WHERE a.pc_id = ? AND a.status != ? AND a.actual_start < ? AND a.actual_end > ? ORDER BY a.actual_start",
        [pc.id, STATUS_CANCELLED, D.momentIso(mine[mine.length - 1][1]), D.momentIso(mine[0][0])]);
      for (const r of rows) {
        if (firstOverlap(mine, D.sessions(D.fromIso(r.starting_date), D.fromIso(r.ending_date), r.shift_start_time, r.shift_end_time)) !== null) {
          throw new SlotTakenError(`PC ${pc.ip_address} (${pc.label}) was just booked for ${r.candidate_name} in Shift ${r.shift_number}. Pick another machine.`);
        }
      }
      const rep = await tx.one("SELECT from_date, to_date, reason FROM v3_pc_maintenance WHERE pc_id = ? AND from_date <= ? AND to_date >= ?",
                               [pc.id, D.toIso(endDay), D.toIso(startDay)]);
      if (rep) throw new SlotTakenError(`PC ${pc.ip_address} (${pc.label}) is under repair from ${D.display(D.fromIso(rep.from_date))} to ${D.display(D.fromIso(rep.to_date))}.`);

      const now = D.stamp();
      let cand = await tx.one("SELECT id FROM candidates WHERE name = ? COLLATE NOCASE AND phone = ? AND gmail = ? COLLATE NOCASE ORDER BY id LIMIT 1",
                              [name, phone, gmail]);
      const candidateId = cand ? cand.id :
        (await tx.execute("INSERT INTO candidates (name, phone, gmail, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                          [name, phone, gmail, now, now])).lastId;
      const first = D.session(startDay, shift.start_time, shift.end_time)[0];
      const last = D.session(endDay, shift.start_time, shift.end_time)[1];
      const res = await tx.execute(
        "INSERT INTO allocations (category_id, pc_id, candidate_id, course, shift_number, shift_start_time, shift_end_time, " +
        "starting_date, ending_date, actual_start, actual_end, status, created_at, updated_at, exam_date, created_by) " +
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [pc.category_id, pc.id, candidateId, req.course, shift.shift_number, shift.start_time, shift.end_time,
         D.toIso(startDay), D.toIso(endDay), D.momentIso(first), D.momentIso(last), STATUS_ACTIVE, now, now,
         req.exam !== null ? D.toIso(req.exam) : null, user]);
      const newId = res.lastId;
      await tx.execute("INSERT INTO v3_activity_log (at, username, action, allocation_id, details) VALUES (?, ?, ?, ?, ?)",
        [now, user, "Booked", newId,
         `${name} · ${req.course} · ${pc.ip_address} · Shift ${shift.shift_number} · ${D.display(startDay)} → ${D.display(endDay)} (phone app)`]);
      return newId;
    });
  },

  async cancel(a, reason) {
    const user = this.username();
    return DB.transaction(async tx => {
      const row = await tx.one("SELECT status FROM allocations WHERE id = ?", [a.id]);
      if (!row) throw new UserError([`Allocation #${a.id} was not found.`]);
      if (row.status === STATUS_CANCELLED) throw new UserError(["This allocation is already cancelled."]);
      const now = D.stamp();
      await tx.execute("UPDATE allocations SET status = ?, cancel_reason = ?, updated_at = ? WHERE id = ?",
                       [STATUS_CANCELLED, (reason || "").trim() || null, now, a.id]);
      await tx.execute("INSERT INTO v3_activity_log (at, username, action, allocation_id, details) VALUES (?, ?, ?, ?, ?)",
        [now, user, "Cancelled", a.id, `${a.candidate_name} · ${a.ip_address}` + ((reason || "").trim() ? ` · Reason: ${reason.trim()}` : "") + " (phone app)"]);
    });
  },

  async markSent(id, column, value) {
    return DB.transaction(tx => tx.execute(`UPDATE allocations SET ${column} = ? WHERE id = ?`, [value, id]));
  },

  /** Dashboard numbers (AllocationService.get_dashboard_stats) + per-machine shift status today. */
  async board(day) {
    const iso = D.toIso(day), weekEnd = D.toIso(day + 6);
    const [cats, pcs, shifts, allocs, repairs, totals] = await DB.many([
      ["SELECT * FROM categories ORDER BY sort_order, id", []],
      ["SELECT id, category_id, label, ip_address FROM pcs WHERE is_active = 1 ORDER BY category_id, sort_order, id", []],
      ["SELECT * FROM shift_templates ORDER BY shift_number", []],
      [ALLOC_SELECT + " WHERE a.status != ? AND a.starting_date <= ? AND a.ending_date >= ? ORDER BY a.id", [STATUS_CANCELLED, iso, iso]],
      ["SELECT pc_id FROM v3_pc_maintenance WHERE from_date <= ? AND to_date >= ?", [iso, iso]],
      ["SELECT (SELECT COUNT(*) FROM allocations WHERE status != ? AND ending_date BETWEEN ? AND ?) AS exams", [STATUS_CANCELLED, iso, weekEnd]],
    ]);
    const map = {};
    allocs.map(alloc).forEach(a => { map[a.pc_id] = map[a.pc_id] || {}; if (!map[a.pc_id][a.shift_number]) map[a.pc_id][a.shift_number] = a; });
    const booked = allocs.filter(r => pcs.some(p => p.id === r.pc_id)).length;
    const total = pcs.length * shifts.length;
    return { cats, pcs, shifts, map, repair: new Set(repairs.map(r => r.pc_id)),
             stats: { pcs: pcs.length, slots: total, booked, free: Math.max(total - booked, 0), exams: totals[0].exams } };
  },

  async signIn(username, password) {
    const row = await DB.one("SELECT * FROM v3_users WHERE username = ?", [(username || "").trim()]);
    if (!row || !row.is_active) return null;
    const h = await Crypto.passwordHash(password || "", row.salt, 200000);
    if (h !== row.password_hash) return null;
    await DB.transaction(tx => tx.execute("UPDATE v3_users SET last_login = ? WHERE id = ?", [D.stamp(), row.id]));
    return { username: row.username, full_name: row.full_name, role: row.role };
  },

  async hasUsers() { return (await DB.one("SELECT COUNT(*) AS n FROM v3_users")).n > 0; },
};

class UserError extends Error {
  constructor(errors, allocation) { super(errors.join("\n")); this.errors = errors; this.allocation = allocation || null; }
}
class SlotTakenError extends Error {}

/* ------------------------------------------------------------- messages */
function vpnDocument(course, categoryName) {
  const c = String(course || "").trim().toUpperCase(), cat = String(categoryName || "").toLowerCase();
  if (c === "DO374" || cat.includes("foundation")) return "DO374 VPN Connection.docx";
  if (/\b10\b/.test(cat)) return "RH358 VPN Connection.docx";
  return "RH199 VPN Connection.docx";
}

function vpnLine(a) {
  return `VPN document: please connect the VPN using the attached "${vpnDocument(a.course, a.category_name)}". ` +
         "Only after connecting the VPN can you access the lab and your system.";
}

async function bookingDetails(a) {
  const NOT_SET = "Will be shared by the lab admin";
  const secret = (DB.cfg && (DB.cfg.token || DB.cfg.url)) || "";
  const password = await Crypto.unlock(a.pc_password_stored, secret);
  const hasExam = a.exam !== null;
  return [
    ["Booking ID", "#" + a.id], ["Candidate Name", a.candidate_name], ["Phone Number", a.phone],
    ["Gmail ID", a.gmail], ["Course", a.course], ["Category", a.category_name], ["Machine", a.pc_label],
    ["PC IP Address", a.ip_address], ["Username", a.pc_username || NOT_SET], ["Password", password || NOT_SET],
    ["Shift", a.shift_label], ["Starting Date", D.display(a.start)],
    [hasExam ? "Ending Date" : "Exam / Ending Date", D.display(a.end)],
    ["Exam Date", hasExam ? D.display(a.exam) : "Not scheduled"],
  ];
}

async function whatsappText(a, company) {
  const lines = [`Hello ${a.candidate_name},`, "", "Your lab slot is booked. Details:", ""];
  (await bookingDetails(a)).forEach(([k, v]) => lines.push(`*${k}:* ${v}`));
  lines.push("", `*${vpnLine(a)}*`, "", "Please keep your login details private.");
  return lines.join("\n") + (company ? `\n\n— ${company}` : "");
}

async function emailText(a, company) {
  const subject = `${COMPANY}: Lab slot Confirmed – ${a.course} – Shift ${a.shift_number}`;
  const lines = [`Dear ${a.candidate_name},`, "", "Your lab slot has been booked successfully.", ""];
  (await bookingDetails(a)).forEach(([k, v]) => lines.push(`${k}: ${v}`));
  lines.push("", vpnLine(a), "", "Please use this machine during your shift every day from the Starting Date " +
             "to the Ending Date. Keep your login details private.", "", "Regards,", company);
  return { subject, body: lines.join("\n") };
}
