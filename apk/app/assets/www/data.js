/* Data for the Dashboard, Today, Reports, Monthly summary and Settings screens.
   Each function mirrors the PC service named in its comment. */
"use strict";

function when(day) {
  const d = day - D.today();
  return d === 0 ? "today" : d === 1 ? "tomorrow" : "on " + D.display(day);
}

/** whatsapp_web.reminder_message */
function reminderText(a, kind, company) {
  const hello = [`Hello ${a.candidate_name},`, ""];
  const lines = {
    start: hello.concat([`Reminder: your lab slot *starts ${when(a.start)}* (${D.display(a.start)}).`,
      `*Machine:* ${a.pc_label} · ${a.ip_address}`, `*Shift:* ${a.shift_label}`, `*Ends on:* ${D.display(a.end)}`,
      "", "Please be on time. All the best!"]),
    end: hello.concat([`Reminder: your lab slot *ends ${when(a.end)}* (${D.display(a.end)}).`,
      `*Machine:* ${a.pc_label} · ${a.ip_address}`, `*Shift:* ${a.shift_label}`, "", "Please save your work before the last day."]),
    exam: a.exam !== null ? hello.concat([`Reminder: your *${a.course} exam is ${when(a.exam)}* (${D.display(a.exam)}).`, "", "All the very best!"]) : [],
  }[kind];
  if (company) lines.push("", `— ${company}`);
  return lines.join("\n");
}

const REMINDER_KINDS = { start: "Slot starts", end: "Slot ends", exam: "Exam" };
const SETTING_KEYS = ["email_sender", "email_sender_name", "email_enabled", "wa_country_code", "reminders_enabled"];

function ipKey(ip) { return ip.split(".").map(n => n.padStart(3, "0")).join("."); }

const Data = {
  async settings() {
    const rows = await DB.query(`SELECT key, value FROM app_settings WHERE key IN (${SETTING_KEYS.map(() => "?").join(",")})`, SETTING_KEYS);
    const s = {}; rows.forEach(r => { s[r.key] = r.value; });
    return {
      sender: s.email_sender || "", company: s.email_sender_name || COMPANY,
      emailEnabled: s.email_enabled === "1" || (!s.email_sender && s.email_enabled !== "0"),
      code: s.wa_country_code || "91", reminders: (s.reminders_enabled || "1") === "1",
    };
  },
  async setSettings(pairs) {
    return DB.transaction(async tx => {
      for (const [k, v] of pairs) await tx.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", [k, v]);
    });
  },

  /* ---------------- Dashboard (dashboard_page.DashboardPage.refresh) */
  async dashboard() {
    const today = D.today(), iso = D.toIso(today), week = D.toIso(today + 6), from30 = D.toIso(today - 29);
    const now = D.momentIso(D.nowMinutes());
    const [tot, booked, exams, active, failed, trend, cats, pcs, todayRows, recent] = await DB.many([
      ["SELECT (SELECT COUNT(*) FROM pcs WHERE is_active = 1) AS pcs, (SELECT COUNT(*) FROM shift_templates) AS shifts", []],
      ["SELECT COUNT(*) AS n FROM allocations a JOIN pcs p ON p.id = a.pc_id WHERE p.is_active = 1 AND a.status != ? " +
       "AND a.starting_date <= ? AND a.ending_date >= ?", [STATUS_CANCELLED, iso, iso]],
      ["SELECT COUNT(*) AS n FROM allocations WHERE status != ? AND ending_date BETWEEN ? AND ?", [STATUS_CANCELLED, iso, week]],
      ["SELECT COUNT(*) AS n FROM allocations WHERE status = ? AND actual_end > ?", [STATUS_ACTIVE, now]],
      ["SELECT COUNT(*) AS n FROM allocations WHERE status != ? AND email_status = 'Failed'", [STATUS_CANCELLED]],
      ["SELECT substr(created_at, 1, 10) AS d, COUNT(*) AS n FROM allocations WHERE substr(created_at, 1, 10) >= ? GROUP BY d", [from30]],
      ["SELECT * FROM categories ORDER BY sort_order, id", []],
      ["SELECT id, category_id FROM pcs WHERE is_active = 1", []],
      ["SELECT DISTINCT p.category_id, a.pc_id, a.shift_number FROM allocations a JOIN pcs p ON p.id = a.pc_id " +
       "WHERE a.status != ? AND a.starting_date <= ? AND a.ending_date >= ?", [STATUS_CANCELLED, iso, iso]],
      [ALLOC_SELECT + " WHERE a.status != ? ORDER BY a.created_at DESC LIMIT 6", [STATUS_CANCELLED]],
    ]);
    const counts = {}; trend.forEach(r => { counts[r.d] = r.n; });
    const series = []; for (let i = 0; i < 30; i++) { const d = today - 29 + i; series.push({ day: d, n: counts[D.toIso(d)] || 0 }); }
    const shifts = tot[0].shifts, slots = tot[0].pcs * shifts;
    const byCat = cats.map(c => ({ name: c.name, used: todayRows.filter(r => r.category_id === c.id).length,
                                   total: pcs.filter(p => p.category_id === c.id).length * shifts }));
    return { stats: { active: active[0].n, free: Math.max(slots - booked[0].n, 0), slots, exams: exams[0].n, failed: failed[0].n },
             series, byCat, recent: recent.map(alloc) };
  },

  /* ---------------- Today board (today_page + reminder_service) */
  async today() {
    const today = D.today(), tomorrow = today + 1, iso = D.toIso(today);
    const live = await Rules.search({ include_cancelled: false, date_from: today, date_to: tomorrow });
    const [repairs, stats] = await DB.many([
      ["SELECT m.*, p.label AS pc_label, p.ip_address, cat.name AS category_name FROM v3_pc_maintenance m " +
       "JOIN pcs p ON p.id = m.pc_id JOIN categories cat ON cat.id = p.category_id WHERE m.from_date <= ? AND m.to_date >= ?", [iso, iso]],
      ["SELECT (SELECT COUNT(*) FROM pcs WHERE is_active = 1) AS pcs, (SELECT COUNT(*) FROM shift_templates) AS shifts, " +
       "(SELECT COUNT(*) FROM allocations a JOIN pcs p ON p.id = a.pc_id WHERE p.is_active = 1 AND a.status != 'Cancelled' " +
       "AND a.starting_date <= ? AND a.ending_date >= ?) AS booked, " +
       "(SELECT COUNT(*) FROM v3_reminders WHERE channel = 'email' AND status = 'Sent' AND at LIKE ?) AS emails", [iso, iso, iso + "%"]],
    ]);
    const s = stats[0], slots = s.pcs * s.shifts;
    const repairPcs = new Set(repairs.map(r => r.pc_id));
    return {
      starting: live.filter(a => a.start === today), ending: live.filter(a => a.end === today),
      exams: live.filter(a => a.exam === today), tomorrow: live.filter(a => a.start === tomorrow),
      repairs, free: Math.max(slots - s.booked - repairPcs.size * s.shifts, 0), slots, emailsToday: s.emails,
      reminders: await this.pendingReminders("whatsapp"),
    };
  },
  async pendingReminders(channel) {
    const today = D.today(), lo = D.toIso(today);
    const hi = { start: D.toIso(today + 1), end: D.toIso(today + 2), exam: D.toIso(today + 1) };
    const [rows, done] = await DB.many([
      [ALLOC_SELECT + " WHERE a.status = ? AND ((a.starting_date BETWEEN ? AND ?) OR (a.ending_date BETWEEN ? AND ?) OR " +
       "(a.exam_date IS NOT NULL AND a.exam_date BETWEEN ? AND ?)) ORDER BY a.starting_date, a.id",
       [STATUS_ACTIVE, lo, hi.start, lo, hi.end, lo, hi.exam]],
      ["SELECT allocation_id, kind FROM v3_reminders WHERE channel = ? AND status IN ('Sent', 'Skipped')", [channel]],
    ]);
    const doneSet = new Set(done.map(r => r.allocation_id + ":" + r.kind));
    const out = [];
    rows.map(alloc).forEach(a => {
      if (lo <= a.starting_date && a.starting_date <= hi.start && (a.created_at || "").slice(0, 10) < lo) out.push({ a, kind: "start" });
      if (lo <= a.ending_date && a.ending_date <= hi.end) out.push({ a, kind: "end" });
      if (a.exam_date && lo <= a.exam_date && a.exam_date <= hi.exam) out.push({ a, kind: "exam" });
    });
    return out.filter(r => !doneSet.has(r.a.id + ":" + r.kind)).map(r => Object.assign(r, {
      title: `${REMINDER_KINDS[r.kind]} ${when({ start: r.a.start, end: r.a.end, exam: r.a.exam }[r.kind])}` }));
  },
  async markReminder(id, kind, channel, status) {
    return DB.transaction(tx => tx.execute(
      "INSERT INTO v3_reminders (allocation_id, kind, channel, status, at, error) VALUES (?, ?, ?, ?, ?, NULL) " +
      "ON CONFLICT(allocation_id, kind, channel) DO UPDATE SET status = excluded.status, at = excluded.at, error = excluded.error",
      [id, kind, channel, status, D.stamp()]));
  },

  /* ---------------- Machines (pc_selection_screen + get_shift_status_with_upcoming) */
  async machines(categoryId, day) {
    const iso = D.toIso(day);
    const [pcs, shifts, active, upcoming, repairs] = await DB.many([
      ["SELECT * FROM pcs WHERE category_id = ? AND is_active = 1 ORDER BY sort_order, id", [categoryId]],
      ["SELECT * FROM shift_templates ORDER BY shift_number", []],
      [ALLOC_SELECT + " WHERE p.category_id = ? AND a.status != ? AND a.starting_date <= ? AND a.ending_date >= ? ORDER BY a.id",
       [categoryId, STATUS_CANCELLED, iso, iso]],
      [ALLOC_SELECT + " WHERE p.category_id = ? AND a.status != ? AND a.starting_date > ? ORDER BY a.starting_date ASC, a.id ASC",
       [categoryId, STATUS_CANCELLED, iso]],
      ["SELECT m.* FROM v3_pc_maintenance m WHERE m.from_date <= ? AND m.to_date >= ?", [iso, iso]],
    ]);
    const map = {};
    active.map(alloc).forEach(a => { (map[a.pc_id] = map[a.pc_id] || {})[a.shift_number] = a; });
    upcoming.map(alloc).forEach(a => { const m = (map[a.pc_id] = map[a.pc_id] || {}); if (!m[a.shift_number]) m[a.shift_number] = a; });
    const rep = {}; repairs.forEach(r => { rep[r.pc_id] = r; });
    shifts.forEach(s => { s.timing = D.timing(s.start_time, s.end_time); });
    const cards = pcs.map(pc => ({ pc, statuses: map[pc.id] || {}, repair: rep[pc.id] || null,
                                   free: rep[pc.id] ? 0 : shifts.filter(s => !(map[pc.id] || {})[s.shift_number]).length }));
    cards.sort((x, y) => x.free - y.free || x.pc.sort_order - y.pc.sort_order);
    const booked = cards.reduce((n, c) => n + Object.keys(c.statuses).length, 0);
    return { cards, shifts, booked, total: pcs.length * shifts.length };
  },

  /* ---------------- Reports (report_service) */
  REPORTS: [["daily", "Daily allocation report"], ["date_wise", "Date-wise allocation report"],
            ["category_wise", "Category-wise allocation report"], ["pc_wise", "PC/IP-wise allocation report"],
            ["candidate_wise", "Candidate-wise allocation report"], ["upcoming_exam", "Upcoming exam / end-date report"]],
  COLUMNS: ["Allocation ID", "Category", "PC", "PC IP Address", "Candidate Name", "Course", "Shift", "Shift Timing",
            "Starting Date", "Exam / Ending Date", "Phone Number", "Gmail ID", "Status"],
  async report(type, from, to, categoryId, pcId, text, includeCancelled) {
    if (type === "daily" || to == null) to = from;
    if (to < from) throw new UserError(["The 'To' date cannot be before the 'From' date."]);
    const rows = type === "upcoming_exam"
      ? await Rules.search({ text, category_id: categoryId, pc_id: pcId, exam_from: from, exam_to: to, include_cancelled: false })
      : await Rules.search({ text, category_id: categoryId, pc_id: pcId, date_from: from, date_to: to, include_cancelled: !!includeCancelled });
    const cmp = (...keys) => (x, y) => { for (const k of keys) { const a = k(x), b = k(y); if (a < b) return -1; if (a > b) return 1; } return 0; };
    const sorts = {
      daily: cmp(a => a.category_id, a => ipKey(a.ip_address), a => a.shift_number),
      date_wise: cmp(a => a.start, a => a.category_id, a => ipKey(a.ip_address), a => a.shift_number),
      category_wise: cmp(a => a.category_id, a => ipKey(a.ip_address), a => a.shift_number, a => a.start),
      pc_wise: cmp(a => ipKey(a.ip_address), a => a.start, a => a.shift_number),
      candidate_wise: cmp(a => a.candidate_name.toLowerCase(), a => a.start, a => a.shift_number),
      upcoming_exam: cmp(a => a.end, a => ipKey(a.ip_address), a => a.shift_number),
    };
    return rows.sort(sorts[type]);
  },
  reportRow(a) {
    return [a.id, a.category_name, a.pc_label, a.ip_address, a.candidate_name, a.course, "Shift " + a.shift_number,
            D.timing(a.shift_start_time, a.shift_end_time), { date: a.start }, { date: a.end }, a.phone, a.gmail, a.display_status];
  },

  /* ---------------- Monthly summary (monthly_service.month_summary) */
  async month(year, month) {
    const first = Math.floor(Date.UTC(year, month - 1, 1) / 864e5), last = Math.floor(Date.UTC(year, month, 0) / 864e5);
    const lo = D.toIso(first), hi = D.toIso(last), days = last - first + 1;
    const [rows, nb, cc, shifts, cats, pcs] = await DB.many([
      [ALLOC_SELECT + " WHERE a.starting_date <= ? AND a.ending_date >= ? ORDER BY a.starting_date, a.id", [hi, lo]],
      ["SELECT COUNT(*) AS n FROM allocations WHERE substr(created_at, 1, 10) BETWEEN ? AND ?", [lo, hi]],
      ["SELECT COUNT(*) AS n FROM allocations WHERE status = ? AND substr(updated_at, 1, 10) BETWEEN ? AND ?", [STATUS_CANCELLED, lo, hi]],
      ["SELECT * FROM shift_templates ORDER BY shift_number", []],
      ["SELECT * FROM categories ORDER BY sort_order, id", []],
      ["SELECT id, category_id FROM pcs WHERE is_active = 1", []],
    ]);
    const live = rows.map(alloc).filter(a => a.status !== STATUS_CANCELLED);
    const catUsed = {}, shiftUsed = {}, courses = {};
    live.forEach(a => {
      const overlap = Math.min(a.end, last) - Math.max(a.start, first) + 1;
      if (overlap <= 0) return;
      catUsed[a.category_id] = (catUsed[a.category_id] || 0) + overlap;
      shiftUsed[a.shift_number] = (shiftUsed[a.shift_number] || 0) + overlap;
      courses[a.course] = (courses[a.course] || 0) + 1;
    });
    const byCategory = cats.map(c => [c.name, catUsed[c.id] || 0, pcs.filter(p => p.category_id === c.id).length * shifts.length * days]);
    const byShift = shifts.map(s => [`Shift ${s.shift_number} · ${D.timing(s.start_time, s.end_time)}`, shiftUsed[s.shift_number] || 0, pcs.length * days]);
    const byCourse = Object.entries(courses).sort((x, y) => y[1] - x[1]);
    const used = Object.values(catUsed).reduce((x, y) => x + y, 0), capacity = pcs.length * shifts.length * days;
    const busiest = byShift.reduce((b, r) => (!b || r[1] > b[1] ? r : b), null);
    return { year, month, title: new Date(Date.UTC(year, month - 1, 1)).toLocaleString("en", { month: "long", timeZone: "UTC" }) + " " + year,
             days, newBookings: nb[0].n, running: live.length, cancellations: cc[0].n,
             candidates: new Set(live.map(a => a.phone)).size, used, capacity,
             utilisation: capacity ? Math.round(100 * used / capacity) : 0,
             busiest: busiest && busiest[1] ? busiest : null, byCategory, byShift, byCourse, rows: live };
  },

  /* ---------------- Settings (settings_service) */
  async addPc(categoryId, ip) {
    ip = (ip || "").trim();
    const parts = ip.split(".");
    if (parts.length !== 4 || parts.some(p => !/^(0|[1-9]\d{0,2})$/.test(p) || Number(p) > 255))
      throw new UserError([`'${ip}' is not a valid IPv4 address.`]);
    return DB.transaction(async tx => {
      if (!(await tx.one("SELECT 1 AS x FROM categories WHERE id = ?", [categoryId]))) throw new UserError(["Please select a category."]);
      const dup = await tx.one("SELECT p.label, c.name FROM pcs p JOIN categories c ON c.id = p.category_id WHERE p.ip_address = ?", [ip]);
      if (dup) throw new UserError([`${ip} is already configured as ${dup.label} in ${dup.name}.`]);
      const next = (await tx.one("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM pcs WHERE category_id = ?", [categoryId])).n;
      return (await tx.execute("INSERT INTO pcs (category_id, ip_address, label, sort_order) VALUES (?, ?, ?, ?)",
                               [categoryId, ip, "PC-" + String(next).padStart(2, "0"), next])).lastId;
    });
  },
  async openBookings(pcId) {
    return (await DB.one("SELECT COUNT(*) AS n FROM allocations WHERE pc_id = ? AND status != ? AND actual_end > ?",
                         [pcId, STATUS_CANCELLED, D.momentIso(D.nowMinutes())])).n;
  },
  async setPcActive(pcId, on) {
    return DB.transaction(tx => tx.execute("UPDATE pcs SET is_active = ? WHERE id = ?", [on ? 1 : 0, pcId]));
  },
  async setPcLogin(pcId, username, password) {
    username = (username || "").trim();
    if (username.length > 64 || (password || "").length > 128) throw new UserError(["Username or password is too long."]);
    const locked = password ? await Crypto.lock(password, secretKey()) : "";
    return DB.transaction(async tx => {
      const r = await tx.execute("UPDATE pcs SET username = ?, password = ? WHERE id = ?", [username || null, locked || null, pcId]);
      if (!r.changes) throw new UserError(["PC not found."]);
    });
  },
  async updateShifts(timings) {
    const re = /^([01][0-9]|2[0-3]):[0-5][0-9]$/;
    for (const [n, s, e] of timings) {
      if (!re.test(s) || !re.test(e)) throw new UserError([`Shift ${n}: times must be in HH:MM format.`]);
      if (s === e) throw new UserError([`Shift ${n}: start and end times cannot be the same.`]);
    }
    return DB.transaction(async tx => {
      for (const [n, s, e] of timings) await tx.execute("UPDATE shift_templates SET start_time = ?, end_time = ? WHERE shift_number = ?", [s, e, n]);
    });
  },
  async addCourse(categoryId, name) {
    name = (name || "").trim();
    if (!name) throw new UserError(["Course name is required."]);
    return DB.transaction(async tx => {
      const cat = await tx.one("SELECT name FROM categories WHERE id = ?", [categoryId]);
      if (!cat) throw new UserError(["Please select a category."]);
      if (await tx.one("SELECT 1 AS x FROM courses WHERE category_id = ? AND name = ? COLLATE NOCASE", [categoryId, name]))
        throw new UserError([`Course '${name}' already exists in category '${cat.name}'.`]);
      const next = (await tx.one("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM courses WHERE category_id = ?", [categoryId])).n;
      await tx.execute("INSERT INTO courses (category_id, name, sort_order) VALUES (?, ?, ?)", [categoryId, name, next]);
    });
  },
  async removeCourse(categoryId, name) {
    return DB.transaction(async tx => {
      const used = (await tx.one("SELECT COUNT(*) AS n FROM allocations WHERE category_id = ? AND course = ? COLLATE NOCASE", [categoryId, name])).n;
      if (used > 0) throw new UserError([`Cannot remove course '${name}' because it is in use by ${used} allocation(s).`]);
      const r = await tx.execute("DELETE FROM courses WHERE category_id = ? AND name = ? COLLATE NOCASE", [categoryId, name]);
      if (!r.changes) throw new UserError([`Course '${name}' was not found in this category.`]);
    });
  },

  /* ---------------- Repairs (maintenance_service) */
  async repairsFor(pcId) {
    return DB.query("SELECT * FROM v3_pc_maintenance WHERE pc_id = ? AND to_date >= ? ORDER BY from_date", [pcId, D.toIso(D.today())]);
  },
  async affected(pcId, from, to) {
    return (await DB.query(ALLOC_SELECT + " WHERE a.pc_id = ? AND a.status != ? AND a.starting_date <= ? AND a.ending_date >= ? ORDER BY a.starting_date",
                           [pcId, STATUS_CANCELLED, D.toIso(to), D.toIso(from)])).map(alloc);
  },
  async addRepair(pc, from, to, reason) {
    if (to < from) throw new UserError(["The 'to' date cannot be before the 'from' date."]);
    reason = (reason || "").trim().replace(/\s+/g, " ").slice(0, 200);
    return DB.transaction(async tx => {
      await tx.execute("INSERT INTO v3_pc_maintenance (pc_id, from_date, to_date, reason, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                       [pc.id, D.toIso(from), D.toIso(to), reason, Rules.username(), D.stamp()]);
      await Rules.log(tx, "Machine marked under repair", null,
                      `${pc.ip_address} (${pc.label}) ${D.display(from)} → ${D.display(to)}` + (reason ? `: ${reason}` : ""));
    });
  },
  async removeRepair(m, pc) {
    return DB.transaction(async tx => {
      await tx.execute("DELETE FROM v3_pc_maintenance WHERE id = ?", [m.id]);
      await Rules.log(tx, "Machine repair finished", null, `${pc.ip_address} (${pc.label})`);
    });
  },

  /* ---------------- Staff accounts (user_service) + activity log */
  async users() { return DB.query("SELECT * FROM v3_users ORDER BY role, username COLLATE NOCASE"); },
  async createUser(username, fullName, role, password) {
    username = (username || "").trim(); fullName = (fullName || "").trim().replace(/\s+/g, " ");
    const errors = [];
    if (!/^[A-Za-z0-9._-]{3,30}$/.test(username)) errors.push("Username: 3–30 letters, digits, dot, dash or underscore (no spaces).");
    if (!fullName) errors.push("Full name is required.");
    if (role !== "admin" && role !== "staff") errors.push("Choose a role.");
    if ((password || "").length < 6) errors.push("Password must be at least 6 characters.");
    if (errors.length) throw new UserError(errors);
    const salt = Crypto.randomHex(16), hash = await Crypto.passwordHash(password, salt, 200000);
    return DB.transaction(async tx => {
      if ((await tx.one("SELECT COUNT(*) AS n FROM v3_users")).n === 0 && role !== "admin") throw new UserError(["The first account must be an Admin."]);
      if (await tx.one("SELECT 1 AS x FROM v3_users WHERE username = ?", [username])) throw new UserError([`The username '${username}' is already taken.`]);
      await tx.execute("INSERT INTO v3_users (username, full_name, role, password_hash, salt, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                       [username, fullName, role, hash, salt, D.stamp()]);
      await Rules.log(tx, "Staff account added", null, `${username} (${role})`);
    });
  },
  async setUserActive(id, on) {
    return DB.transaction(async tx => {
      const row = await tx.one("SELECT * FROM v3_users WHERE id = ?", [id]);
      if (!row) throw new UserError(["Account not found."]);
      if (!on && row.role === "admin" && row.is_active &&
          (await tx.one("SELECT COUNT(*) AS n FROM v3_users WHERE role = 'admin' AND is_active = 1")).n <= 1)
        throw new UserError(["You cannot disable the last Admin account."]);
      await tx.execute("UPDATE v3_users SET is_active = ? WHERE id = ?", [on ? 1 : 0, id]);
      await Rules.log(tx, "Staff account " + (on ? "enabled" : "disabled"), null, row.username);
    });
  },
  async resetPassword(id, password) {
    if ((password || "").length < 6) throw new UserError(["Password must be at least 6 characters."]);
    const salt = Crypto.randomHex(16), hash = await Crypto.passwordHash(password, salt, 200000);
    return DB.transaction(async tx => {
      const row = await tx.one("SELECT username FROM v3_users WHERE id = ?", [id]);
      if (!row) throw new UserError(["Account not found."]);
      await tx.execute("UPDATE v3_users SET password_hash = ?, salt = ? WHERE id = ?", [hash, salt, id]);
      await Rules.log(tx, "Password reset", null, row.username);
    });
  },
  async activity(text) {
    let sql = "SELECT * FROM v3_activity_log", args = [];
    if (text && text.trim()) {
      const like = "%" + text.trim() + "%";
      sql += " WHERE username LIKE ? OR action LIKE ? OR details LIKE ? OR CAST(allocation_id AS TEXT) = ?";
      args = [like, like, like, text.trim().replace(/^#/, "")];
    }
    return DB.query(sql + " ORDER BY id DESC LIMIT 500", args);
  },

  /* ---------------- Imported candidate details (import_export_service) */
  async historical(text, incompleteOnly) {
    let sql = "SELECT * FROM historical_records WHERE 1 = 1", args = [];
    if (incompleteOnly) sql += " AND missing_fields != ''";
    if (text && text.trim()) {
      const like = "%" + text.trim() + "%";
      sql += " AND (foundation_name LIKE ? OR phone LIKE ? OR course LIKE ?)"; args = [like, like, like];
    }
    return DB.query(sql + " ORDER BY source_file, source_sheet, source_row LIMIT 500", args);
  },
  async importRecords(fileName, sheet, records) {
    let inserted = 0, duplicates = 0, incomplete = 0;
    const now = D.stamp();
    await DB.transaction(async tx => {
      for (const rec of records) {
        const content = {}; IMPORT_FIELDS.forEach(f => { content[f] = rec[f]; });
        const digest = Crypto.sha1(pyJson([sheet, content]));
        const r = await tx.execute(
          "INSERT OR IGNORE INTO historical_records (record_hash, source_file, source_sheet, source_row, foundation_name, course, " +
          "timing, starting_date_raw, starting_date, ending_date_raw, ending_date, phone, gmail, missing_fields, imported_at) " +
          "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
          [digest, fileName, sheet, rec.source_row, rec.foundation_name, rec.course, rec.timing, rec.starting_date,
           rec.starting_date_iso, rec.ending_date, rec.ending_date_iso, rec.phone, rec.gmail, rec.missing_fields, now]);
        if (r.changes) { inserted++; if (rec.missing_fields) incomplete++; } else duplicates++;
      }
    });
    return { inserted, duplicates, incomplete, total: records.length };
  },
};

function secretKey() { return (DB.cfg && (DB.cfg.token || DB.cfg.url)) || ""; }

/** json.dumps(value, sort_keys=True) exactly like Python (ensure_ascii, ", " and ": "). */
function pyJson(v) {
  if (v === null || v === undefined) return "null";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(v);
  if (typeof v === "boolean") return v ? "true" : "false";
  if (typeof v === "string") {
    let s = '"';
    for (const ch of v) {
      const c = ch.codePointAt(0);
      if (ch === '"') s += '\\"'; else if (ch === "\\") s += "\\\\";
      else if (ch === "\n") s += "\\n"; else if (ch === "\r") s += "\\r"; else if (ch === "\t") s += "\\t";
      else if (ch === "\b") s += "\\b"; else if (ch === "\f") s += "\\f";
      else if (c < 0x20 || (c > 0x7e && c <= 0xffff)) s += "\\u" + c.toString(16).padStart(4, "0");
      else if (c > 0xffff) { const u = c - 0x10000; s += "\\u" + (0xd800 + (u >> 10)).toString(16) + "\\u" + (0xdc00 + (u & 0x3ff)).toString(16); }
      else s += ch;
    }
    return s + '"';
  }
  if (Array.isArray(v)) return "[" + v.map(pyJson).join(", ") + "]";
  return "{" + Object.keys(v).sort().map(k => pyJson(k) + ": " + pyJson(v[k])).join(", ") + "}";
}
