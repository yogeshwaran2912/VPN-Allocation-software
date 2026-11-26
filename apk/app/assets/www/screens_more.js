/* Screens: More menu, Reports, Monthly summary, Settings (all PC tabs), Appearance, Help & Guide. */
"use strict";

Screens.more = function () {
  setTitle("More");
  const u = Rules.user, admin = Rules.isAdmin();
  const item = (go, icon, title, sub) => `<div class="card tap menu" data-go="${go}"><span class="mi">${icon}</span>
    <div><b>${esc(title)}</b><div class="sub">${esc(sub)}</div></div><span class="chev">›</span></div>`;
  view.innerHTML = `
    <div class="card"><div class="details">
      <div class="k">Signed in</div><div class="v">${esc(u ? u.full_name + " (" + (u.role === "admin" ? "Admin" : "Front desk") + ")" : "No staff login set up (everyone is Admin)")}</div>
      <div class="k">Company</div><div class="v">${esc(App.settings.company)}</div></div></div>
    ${item("today", "☀", "Today", "Who starts / ends today, exams, reminders to send")}
    ${item("reports", "▤", "Reports", "6 report types, export to Excel")}
    ${item("monthly", "◔", "Monthly summary", "Bookings and machine usage per month, export to Excel")}
    ${admin ? item("settings", "⚙", "Settings", "PCs, courses, shifts, Gmail, WhatsApp, staff, import") : ""}
    ${item("appearance", "◐", "Appearance", "Colours of this phone")}
    ${item("help", "?", "Help & Guide", "Step-by-step help for every screen")}
    ${item("tour", "★", "Show welcome tour", "The 4-step introduction")}
    ${item("connection", "⇄", "Connection", (DB.cfg && DB.cfg.url) || "")}
    ${u ? `<button class="btn" id="out">Sign out</button>` : ""}
    <p class="hint" style="text-align:center">VPN Allocation · phone app 2.2</p>`;
  view.querySelectorAll("[data-go]").forEach(el => el.onclick = () => {
    const g = el.dataset.go;
    if (g === "tour") Screens.tour({});
    else if (g === "connection") Screens.connection();
    else nav(g, {}, true);
  });
  const out = $("#out");
  if (out) out.onclick = () => {
    Rules.log && DB.transaction(tx => Rules.log(tx, "Signed out", null, Rules.user.full_name + " (phone app)")).catch(() => {});
    Rules.user = null; localStorage.removeItem("vpn_user"); $("#clock").classList.add("hidden"); $("#search-btn").classList.add("hidden"); Screens.login();
  };
};

Screens.connection = function () {
  sheet(`<h3>Connection</h3><div class="details"><div class="k">Database</div><div class="v">${esc((DB.cfg && DB.cfg.url) || "")}</div></div>
    <p class="hint">Same online database as the PCs (PC: Settings → Shared Database).</p>
    <button class="btn" id="c-refresh">Refresh now</button>
    <button class="btn danger" id="c-change">Change connection</button><button class="btn" onclick="closeSheet()">Close</button>`);
  $("#c-refresh").onclick = () => { closeSheet(); App.lookups = null; App.syncVersion = null; toast("Up to date."); };
  $("#c-change").onclick = () => { closeSheet(); Rules.user = null; localStorage.removeItem("vpn_user"); Screens.setup({}); };
};

/* ------------------------------------------------------------------ Reports */
Screens.reports = async function (args) {
  setTitle("Reports");
  let lk;
  try { lk = await guard(() => lookups()); } catch (e) { return; }
  const f = Object.assign({ type: "daily", from: D.toIso(D.today()), to: D.toIso(D.today()), cat: "", pc: "", text: "", cancelled: false }, args);
  view.innerHTML = `
    <div class="card">
      <label>Report</label><select id="type">${options(Data.REPORTS, f.type)}</select>
      <div class="row2"><div><label>From</label><input type="date" id="from" value="${f.from}"></div>
        <div><label>To</label><input type="date" id="to" value="${f.to}" ${f.type === "daily" ? "disabled" : ""}></div></div>
      <div class="row2"><div><label>Category</label><select id="cat"><option value="">All categories</option>${options(lk.cats.map(c => [c.id, c.name]), f.cat)}</select></div>
        <div><label>PC</label><select id="pc"><option value="">All PCs</option>${options(lk.pcs.filter(p => !f.cat || p.category_id === Number(f.cat)).map(p => [p.id, `${p.ip_address} (${p.label})`]), f.pc)}</select></div></div>
      <label>Candidate (name, phone, Gmail…)</label><input id="text" value="${esc(f.text)}">
      <label class="check"><input type="checkbox" id="canc" ${f.cancelled ? "checked" : ""}> Include cancelled</label>
      <div class="row2"><button class="btn primary" id="gen">Generate Report</button><button class="btn" id="xls" disabled>Export to Excel</button></div>
    </div>
    <div id="out"></div>`;
  const read = () => Object.assign(f, { type: $("#type").value, from: $("#from").value, to: $("#to").value, cat: $("#cat").value,
                                        pc: $("#pc").value, text: $("#text").value, cancelled: $("#canc").checked });
  $("#type").onchange = () => { read(); $("#to").disabled = f.type === "daily"; };
  $("#cat").onchange = () => { read(); f.pc = ""; App.current.args = Object.assign({}, f); Screens.reports(f); };
  let rows = [];
  $("#gen").onclick = async () => {
    read(); App.current.args = Object.assign({}, f);
    $("#out").innerHTML = `<div class="spin">Generating…</div>`;
    try {
      rows = await Data.report(f.type, D.fromIso(f.from), f.to ? D.fromIso(f.to) : null, f.cat ? Number(f.cat) : null,
                               f.pc ? Number(f.pc) : null, f.text, f.cancelled);
    } catch (e) { $("#out").innerHTML = errBox(problem(e)); return; }
    $("#xls").disabled = !rows.length;
    const title = Data.REPORTS.find(r => r[0] === f.type)[1];
    $("#out").innerHTML = `<h3>${esc(title)} <span class="count">${rows.length}</span></h3>` +
      (rows.length ? rows.map(a => bookingCard(a)).join("") : `<div class="empty">No allocations match.</div>`);
    wireOpen($("#out"));
  };
  $("#xls").onclick = () => {
    const title = Data.REPORTS.find(r => r[0] === f.type)[1];
    const filters = [f.type === "daily" ? `Date: ${D.display(D.fromIso(f.from))}` : `${D.display(D.fromIso(f.from))} to ${D.display(D.fromIso(f.to || f.from))}`]
      .concat(f.cat ? [`Category: ${lk.cats.find(c => c.id === Number(f.cat)).name}`] : [])
      .concat(f.pc ? [`PC: ${lk.pcs.find(p => p.id === Number(f.pc)).ip_address}`] : [])
      .concat(f.text ? [`Candidate: ${f.text}`] : []).concat(f.cancelled ? ["Including cancelled"] : []).join("; ");
    const b64 = makeXlsx([
      { name: "Report", header: true, widths: [14, 18, 10, 16, 24, 14, 10, 30, 14, 18, 14, 28, 12],
        rows: [Data.COLUMNS].concat(rows.map(a => Data.reportRow(a))) },
      { name: "Report Info", widths: [14, 70], rows: [[{ bold: "Report" }, title], [{ bold: "Generated" }, new Date().toLocaleString("en-IN")],
        [{ bold: "Filters" }, filters || "None"], [{ bold: "Total rows" }, rows.length]] }]);
    shareFile(`${f.type}_report_${D.toIso(D.today()).replace(/-/g, "")}.xlsx`, b64, title);
  };
};

/* -------------------------------------------------------- Monthly summary */
Screens.monthly = async function (args) {
  const now = new Date();
  const y = args.year || now.getFullYear(), mo = args.month || now.getMonth() + 1;
  App.current.args = { year: y, month: mo };
  setTitle("Monthly summary");
  if (!args.quiet) loading();
  let s;
  try { s = await guard(() => Data.month(y, mo)); } catch (e) { view.innerHTML = errBox(problem(e)); return; }
  const shift = d => { const m = y * 12 + (mo - 1) + d; Screens.monthly({ year: Math.floor(m / 12), month: m % 12 + 1 }); };
  view.innerHTML = `
    <div class="month-nav"><button class="btn" id="prev">‹</button><h2>${esc(s.title)}</h2><button class="btn" id="next">›</button></div>
    <div class="row2"><button class="btn" id="this">This month</button><button class="btn primary" id="xls">Export to Excel</button></div>
    <div class="kpis" style="margin-top:12px">
      ${kpi(s.newBookings, "New bookings made", "", "accent")}${kpi(s.running, "Bookings running", "in this month", "ok")}
      ${kpi(s.cancellations, "Cancellations", "", "bad")}${kpi(s.candidates, "Different candidates", "", "cyan")}</div>
    <div class="card"><div class="card-head"><b>Machine usage</b></div>
      ${ring(s.capacity ? s.used / s.capacity : 0, `${s.used} of ${s.capacity} machine-shift-days`)}
      ${s.busiest ? `<p class="hint" style="text-align:center">Busiest: ${esc(s.busiest[0])} (${s.busiest[1]} machine-days)</p>` : ""}</div>
    <div class="card"><div class="card-head"><b>By category</b></div>${bars(s.byCategory)}</div>
    <div class="card"><div class="card-head"><b>By shift</b></div>${bars(s.byShift)}</div>
    <div class="card"><div class="card-head"><b>Bookings by course</b></div>
      ${s.byCourse.length ? `<div class="details">${s.byCourse.map(([c, n]) => `<div class="k">${esc(c)}</div><div class="v">${n}</div>`).join("")}</div>` : `<div class="hint">No bookings.</div>`}</div>
    <h3>Bookings in ${esc(s.title)} <span class="count">${s.rows.length}</span></h3>
    ${s.rows.slice(0, 200).map(a => bookingCard(a, "Booked by " + esc(a.created_by || "—"))).join("") || `<div class="empty">No bookings this month.</div>`}`;
  $("#prev").onclick = () => shift(-1);
  $("#next").onclick = () => shift(1);
  $("#this").onclick = () => Screens.monthly({});
  wireOpen();
  $("#xls").onclick = () => {
    const pct = (u, c) => (c ? Math.round(100 * u / c) : 0);
    const summary = [[{ bold: `${App.settings.company} · Monthly report · ${s.title}` }], [],
      [{ bold: "New bookings made" }, s.newBookings], [{ bold: "Bookings running in the month" }, s.running],
      [{ bold: "Cancellations" }, s.cancellations], [{ bold: "Different candidates" }, s.candidates],
      [{ bold: "Machine usage" }, `${s.utilisation}% (${s.used} of ${s.capacity} machine-shift-days)`], [],
      [{ bold: "By category" }], ["Category", "Used", "Capacity", "Usage %"]].concat(s.byCategory.map(([n, u, c]) => [n, u, c, pct(u, c)]))
      .concat([[], [{ bold: "By shift" }], ["Shift", "Used", "Capacity", "Usage %"]]).concat(s.byShift.map(([n, u, c]) => [n, u, c, pct(u, c)]))
      .concat([[], [{ bold: "Bookings by course" }]]).concat(s.byCourse.map(([c, n]) => [c, n]));
    const list = [["ID", "Candidate", "Phone", "Course", "Category", "Machine", "IP", "Shift", "Start", "End", "Booked by"]]
      .concat(s.rows.map(a => [a.id, a.candidate_name, a.phone, a.course, a.category_name, a.pc_label, a.ip_address, a.shift_number,
                               { date: a.start }, { date: a.end }, a.created_by || ""]));
    shareFile(`Monthly_report_${y}-${String(mo).padStart(2, "0")}.xlsx`,
              makeXlsx([{ name: "Summary", widths: [40, 16, 16, 16], rows: summary },
                        { name: "Bookings", header: true, widths: [8, 24, 14, 14, 18, 10, 16, 8, 13, 13, 14], rows: list }]),
              "Monthly report " + s.title);
  };
};

/* ------------------------------------------------------------------- Appearance */
Screens.appearance = function () {
  setTitle("Appearance");
  const s = Look.load();
  view.innerHTML = `<h2>Appearance</h2><p class="hint">Colours of this phone only (each PC and phone keeps its own).</p>
    <div class="card"><label>Colour set</label><select id="mode">${options(Object.entries(PALETTES).map(([k, p]) => [k, p[0]]), s.mode)}</select>
      <label class="check"><input type="checkbox" id="rot" ${s.rotate ? "checked" : ""}> Change colour automatically, one after another</label>
      <label>Every (seconds, 5 or more)</label><input id="sec" type="number" min="5" max="3600" value="${s.seconds}">
      <button class="btn primary" id="apply">Apply Appearance</button></div>
    <div class="swatches">${Object.entries(PALETTES).map(([k, p]) => `<button class="sw" data-k="${k}" style="background:${p[1]};border-color:${p[4]}">
      <i style="background:${p[4]}"></i><i style="background:${p[5]}"></i><span>${esc(p[0])}</span></button>`).join("")}</div>`;
  view.querySelectorAll(".sw").forEach(b => b.onclick = () => { $("#mode").value = b.dataset.k; Look.apply(b.dataset.k); });
  $("#apply").onclick = () => {
    Look.save({ mode: $("#mode").value, rotate: $("#rot").checked, seconds: Math.max(5, Number($("#sec").value) || 10) });
    Look.start(); toast("Appearance saved.");
  };
};

/* -------------------------------------------------------------- Settings */
Screens.settings = function () {
  if (!Rules.isAdmin()) { toast("Only an Admin can open Settings", "warning"); back(); return; }
  setTitle("Settings");
  const item = (go, title, sub) => `<div class="card tap menu" data-go="${go}"><div><b>${esc(title)}</b><div class="sub">${esc(sub)}</div></div><span class="chev">›</span></div>`;
  view.innerHTML = `<h2>Settings</h2>
    ${item("setPcs", "PCs & IP Addresses", "Add machines, login for candidates, under repair, deactivate")}
    ${item("setCourses", "Courses", "Courses offered in each category")}
    ${item("setShifts", "Shift Timings", "Start and end time of each shift")}
    ${item("setEmail", "Email", "Office Gmail ID, sender name, reminders")}
    ${item("setWhatsapp", "WhatsApp", "Country code and a test message")}
    ${item("setStaff", "Staff & Activity", "Staff accounts and who did what")}
    ${item("setImport", "Import Candidate Details", "Read the old Excel sheet")}
    <div class="card"><b>Backup & Restore · Shared Database · Daily Drive file</b>
      <div class="hint" style="margin:6px 0 0">These work with files on a PC, so they stay in the PC software (Settings).
      All bookings made on this phone are saved in the shared online database, and every PC's automatic backup includes them.</div></div>`;
  view.querySelectorAll("[data-go]").forEach(el => el.onclick = () => nav(el.dataset.go, {}, true));
};

Screens.setPcs = async function (args) {
  setTitle("PCs & IP Addresses");
  let lk;
  try { lk = await guard(() => lookups(true)); } catch (e) { return; }
  const cat = args.cat || (lk.cats[0] && lk.cats[0].id);
  App.current.args = { cat };
  const pcs = lk.pcs.filter(p => p.category_id === Number(cat));
  view.innerHTML = `
    <label>Category</label><select id="cat">${options(lk.cats.map(c => [c.id, c.name]), cat)}</select>
    <div class="card"><label>Add a PC (IP address)</label><div class="row2"><input id="ip" placeholder="172.25.254.50" inputmode="decimal">
      <button class="btn primary" id="add" style="margin-top:0">Add PC</button></div></div>
    ${pcs.map(p => `<div class="card tap" data-pc="${p.id}"><div class="top"><b>${esc(p.label)} · ${esc(p.ip_address)}</b>
      <span class="badge ${p.is_active ? "b-Active" : "b-Cancelled"}">${p.is_active ? "Active" : "Deactivated"}</span></div>
      <div class="sub">Login: ${p.username ? esc(p.username) + (p.password ? " · password set" : " · no password") : "not set"}</div></div>`).join("")}`;
  $("#cat").onchange = () => Screens.setPcs({ cat: Number($("#cat").value) });
  $("#add").onclick = async () => {
    try { await Data.addPc(Number(cat), $("#ip").value); toast("PC added."); Screens.setPcs({ cat }); } catch (e) { toast(problem(e)[0], "error"); }
  };
  view.querySelectorAll("[data-pc]").forEach(el => el.onclick = () => {
    const p = pcs.find(x => x.id === Number(el.dataset.pc));
    sheet(`<h3>${esc(p.label)} · ${esc(p.ip_address)}</h3>
      <button class="btn" id="s-login">Set Login…</button><button class="btn" id="s-rep">Under Repair…</button>
      <button class="btn" id="s-rec">View Records</button>
      <button class="btn ${p.is_active ? "danger" : "primary"}" id="s-act">${p.is_active ? "Deactivate PC" : "Activate PC"}</button>
      <button class="btn" onclick="closeSheet()">Close</button>`);
    $("#s-login").onclick = () => {
      sheet(`<h3>Login for ${esc(p.ip_address)}</h3><p class="hint">Sent to candidates with their booking.</p>
        <label>Username</label><input id="lu" value="${esc(p.username || "")}" autocapitalize="off">
        <label>Password</label><input id="lp" type="text" autocapitalize="off" placeholder="${p.password ? "Leave as it is? Type it again" : ""}">
        <button class="btn primary" id="lsave">Save</button><button class="btn" onclick="closeSheet()">Cancel</button>`);
      $("#lsave").onclick = async () => {
        try { await Data.setPcLogin(p.id, $("#lu").value, $("#lp").value); closeSheet(); toast("Login saved."); Screens.setPcs({ cat }); }
        catch (e) { toast(problem(e)[0], "error"); }
      };
    };
    $("#s-rep").onclick = () => { closeSheet(); nav("setRepair", { pc: p }, true); };
    $("#s-rec").onclick = () => { closeSheet(); nav("list", { pc_id: String(p.id), category_id: String(p.category_id), pc_label: p.label }, true); };
    $("#s-act").onclick = async () => {
      closeSheet();
      if (p.is_active) {
        const n = await Data.openBookings(p.id);
        if (!(await ask("Deactivate PC", `Deactivate ${p.ip_address}?` + (n ? `\n\nIt still has ${n} open booking(s). They stay, but no new bookings can use this PC.` : ""), "Deactivate", true))) return;
      }
      try { await Data.setPcActive(p.id, !p.is_active); toast(p.is_active ? "PC deactivated." : "PC activated."); Screens.setPcs({ cat }); }
      catch (e) { toast(problem(e)[0], "error"); }
    };
  });
};

Screens.setRepair = async function (args) {
  const p = args.pc;
  setTitle("Under repair · " + p.label);
  let list;
  try { list = await guard(() => Data.repairsFor(p.id)); } catch (e) { return; }
  view.innerHTML = `<h2>${esc(p.label)} · ${esc(p.ip_address)}</h2>
    <div class="card"><b>Mark under repair</b>
      <div class="row2"><div><label>From</label>${dateInput("rf", D.today())}</div><div><label>To</label>${dateInput("rt", D.today())}</div></div>
      <label>Reason (optional)</label><input id="rr" maxlength="200">
      <div id="aff"></div><button class="btn primary" id="radd">Mark under repair</button></div>
    <h3>Repair dates</h3>
    ${list.length ? list.map(m => `<div class="card"><div class="top"><b>${D.display(D.fromIso(m.from_date))} → ${D.display(D.fromIso(m.to_date))}</b>
      <button class="mini" data-rm="${m.id}">Repair finished (remove)</button></div>${m.reason ? `<div class="sub">${esc(m.reason)}</div>` : ""}</div>`).join("")
      : `<div class="empty small">No repair dates.</div>`}`;
  const affected = async () => {
    const f = readDate("rf"), t = readDate("rt");
    if (f === null || t === null || t < f) { $("#aff").innerHTML = ""; return; }
    const a = await Data.affected(p.id, f, t);
    $("#aff").innerHTML = a.length ? `<div class="notice">${a.length} booking(s) use this machine on these dates. Move them with Change booking → Move machine:
      ${a.map(x => `<div>• ${esc(x.candidate_name)} · Shift ${x.shift_number} · ${D.display(x.start)} → ${D.display(x.end)}</div>`).join("")}</div>` : "";
  };
  $("#rf").onchange = affected; $("#rt").onchange = affected; affected();
  $("#radd").onclick = async () => {
    try { await Data.addRepair(p, readDate("rf"), readDate("rt"), $("#rr").value); toast("Machine marked under repair."); Screens.setRepair(args); }
    catch (e) { toast(problem(e)[0], "error"); }
  };
  view.querySelectorAll("[data-rm]").forEach(b => b.onclick = async () => {
    try { await Data.removeRepair(list.find(m => m.id === Number(b.dataset.rm)), p); toast("Repair removed."); Screens.setRepair(args); }
    catch (e) { toast(problem(e)[0], "error"); }
  });
};

Screens.setCourses = async function (args) {
  setTitle("Courses");
  let lk;
  try { lk = await guard(() => lookups(true)); } catch (e) { return; }
  const cat = args.cat || (lk.cats[0] && lk.cats[0].id);
  App.current.args = { cat };
  const list = lk.courses.filter(c => c.category_id === Number(cat));
  view.innerHTML = `<label>Category</label><select id="cat">${options(lk.cats.map(c => [c.id, c.name]), cat)}</select>
    <div class="card"><label>New course name</label><div class="row2"><input id="cn"><button class="btn primary" id="add" style="margin-top:0">Add Course</button></div></div>
    ${list.map(c => `<div class="card"><div class="top"><b>${esc(c.name)}</b><button class="mini danger" data-rm="${esc(c.name)}">Remove Course</button></div></div>`).join("")}`;
  $("#cat").onchange = () => Screens.setCourses({ cat: Number($("#cat").value) });
  $("#add").onclick = async () => { try { await Data.addCourse(Number(cat), $("#cn").value); toast("Course added."); Screens.setCourses({ cat }); } catch (e) { toast(problem(e)[0], "error"); } };
  view.querySelectorAll("[data-rm]").forEach(b => b.onclick = async () => {
    if (!(await ask("Remove Course", `Remove course '${b.dataset.rm}'?`, "Remove", true))) return;
    try { await Data.removeCourse(Number(cat), b.dataset.rm); toast("Course removed."); Screens.setCourses({ cat }); } catch (e) { toast(problem(e)[0], "error"); }
  });
};

Screens.setShifts = async function () {
  setTitle("Shift Timings");
  let lk;
  try { lk = await guard(() => lookups(true)); } catch (e) { return; }
  view.innerHTML = `<p class="hint">Changes apply to new bookings. Saved bookings keep their own timing.
      An end time at or before the start time ends the next day.</p>
    ${lk.shifts.map(s => `<div class="card"><b>Shift ${s.shift_number}</b>
      <div class="row2"><div><label>Start</label><input type="time" id="s${s.shift_number}" value="${s.start_time}"></div>
        <div><label>End</label><input type="time" id="e${s.shift_number}" value="${s.end_time}"></div></div>
      <div class="hint" id="n${s.shift_number}"></div></div>`).join("")}
    <div class="row2"><button class="btn" id="discard">Discard Changes</button><button class="btn primary" id="save">Save Shift Timings</button></div>`;
  const note = n => { const s = $("#s" + n).value, e = $("#e" + n).value; $("#n" + n).textContent = s && e ? D.timing(s, e) : ""; };
  lk.shifts.forEach(s => { note(s.shift_number); ["s", "e"].forEach(p => $("#" + p + s.shift_number).onchange = () => note(s.shift_number)); });
  $("#discard").onclick = () => Screens.setShifts();
  $("#save").onclick = async () => {
    try { await Data.updateShifts(lk.shifts.map(s => [s.shift_number, $("#s" + s.shift_number).value, $("#e" + s.shift_number).value]));
          App.lookups = null; toast("Shift timings saved."); } catch (e) { toast(problem(e)[0], "error"); }
  };
};

Screens.setEmail = async function () {
  setTitle("Email");
  const s = await guard(() => Data.settings());
  view.innerHTML = `<p class="hint">Only your office Gmail ID is needed. After a booking, Gmail opens with the email already written
      (machine, login, shift, dates) and the VPN document attached. Just press Send.</p>
    <div class="card"><label>Your Gmail ID</label><input id="snd" type="email" autocapitalize="off" placeholder="yourname@gmail.com" value="${esc(s.sender)}">
      <label>Sender name</label><input id="nm" placeholder="${esc(COMPANY)}" value="${esc(s.company)}">
      <label class="check"><input type="checkbox" id="auto" ${s.emailEnabled ? "checked" : ""}> Open Gmail automatically after each booking</label>
      <label class="check"><input type="checkbox" id="rem" ${s.reminders ? "checked" : ""}> Reminders (slot starts / ends, exam day)</label>
      <button class="btn primary" id="save">Save Gmail Settings</button></div>
    <div class="card"><label>Test: send a test email to</label><input id="to" type="email" value="${esc(s.sender)}">
      <button class="btn" id="test">Test: open Gmail</button></div>`;
  $("#save").onclick = async () => {
    const snd = $("#snd").value.trim(), err = V.gmailError(snd);
    if (err) { toast(err.replace("Gmail ID", "Your Gmail ID"), "error"); return; }
    try {
      await Data.setSettings([["email_sender", snd], ["email_sender_name", $("#nm").value.trim() || COMPANY],
        ["email_enabled", $("#auto").checked ? "1" : "0"], ["reminders_enabled", $("#rem").checked ? "1" : "0"]]);
      App.settings = await Data.settings(); toast("Gmail settings saved.");
    } catch (e) { toast(problem(e)[0], "error"); }
  };
  $("#test").onclick = () => {
    const to = $("#to").value.trim();
    if (V.gmailError(to)) { toast("Enter a valid address to send the test email to.", "error"); return; }
    openLink("mailto:" + encodeURIComponent(to) + "?subject=" + encodeURIComponent(COMPANY + ": test email") +
             "&body=" + encodeURIComponent("This is a test email from the VPN Allocation Software. Gmail sending works."));
  };
};

Screens.setWhatsapp = async function () {
  setTitle("WhatsApp");
  const s = await guard(() => Data.settings());
  view.innerHTML = `<p class="hint">After booking tap WhatsApp: the candidate's chat opens with the message and the VPN document. Just press Send.</p>
    <div class="card"><label>Country code</label><input id="cc" maxlength="4" inputmode="numeric" value="${esc(s.code)}">
      <p class="hint">91 for India: used for 10-digit numbers. Numbers typed with + keep their own country code.</p>
      <button class="btn primary" id="save">Save WhatsApp Settings</button></div>
    <div class="card"><label>Number for a test message</label><input id="to" type="tel" placeholder="India: 10 digits, others: +971…">
      <button class="btn wa" id="test">Send Test Message</button></div>`;
  $("#save").onclick = async () => {
    const cc = $("#cc").value.trim();
    if (!/^\d+$/.test(cc)) { toast("Country code must be digits only (e.g. 91).", "error"); return; }
    try { await Data.setSettings([["wa_country_code", cc]]); App.settings = await Data.settings(); toast("WhatsApp settings saved."); }
    catch (e) { toast(problem(e)[0], "error"); }
  };
  $("#test").onclick = () => {
    const to = V.normalizePhone($("#to").value), err = V.phoneError(to);
    if (err) { toast(err, "error"); return; }
    openLink("https://wa.me/" + V.waNumber(to, $("#cc").value.trim() || "91") + "?text=" +
             encodeURIComponent("Test message from the VPN Allocation Software. WhatsApp sending works."));
  };
};

Screens.setStaff = async function (args) {
  setTitle("Staff & Activity");
  let users, acts;
  try { [users, acts] = await guard(() => Promise.all([Data.users(), Data.activity(args.q || "")])); } catch (e) { return; }
  view.innerHTML = `<p class="hint">Login is OFF until the first Admin account exists. Admins can do everything; Front-desk staff cannot open
      Settings or delete bookings permanently.</p>
    <button class="btn primary" id="add">Add Account…</button>
    ${users.map(u => `<div class="card tap" data-u="${u.id}"><div class="top"><b>${esc(u.full_name)}</b>
      <span class="badge ${u.is_active ? "b-Active" : "b-Cancelled"}">${u.is_active ? (u.role === "admin" ? "Admin" : "Front desk") : "Disabled"}</span></div>
      <div class="sub">${esc(u.username)} · last sign-in ${esc(u.last_login || "never")}</div></div>`).join("")}
    <h3>Activity</h3><input id="q" type="search" placeholder="Search user, action, details or #booking" value="${esc(args.q || "")}">
    ${acts.map(x => `<div class="act"><b>${esc(x.action)}</b>${x.allocation_id ? ` <span class="hint">#${x.allocation_id}</span>` : ""}
      <div class="sub">${esc(x.at)} · ${esc(x.username)}</div>${x.details ? `<div class="sub">${esc(x.details)}</div>` : ""}</div>`).join("") || `<div class="empty small">No activity.</div>`}`;
  let t; $("#q").oninput = () => { clearTimeout(t); t = setTimeout(() => { App.current.args = { q: $("#q").value }; Screens.setStaff(App.current.args); }, 500); };
  $("#add").onclick = () => {
    sheet(`<h3>Add Account</h3><label>Username</label><input id="nu" autocapitalize="off"><label>Full name</label><input id="nf" autocapitalize="words">
      <label>Role</label><select id="nr"><option value="staff">Front desk</option><option value="admin">Admin</option></select>
      <label>Password (6 or more)</label><input id="np" type="password">
      <button class="btn primary" id="ns">Add Account</button><button class="btn" onclick="closeSheet()">Cancel</button>`);
    $("#ns").onclick = async () => {
      $("#ns").disabled = true;
      try { await Data.createUser($("#nu").value, $("#nf").value, $("#nr").value, $("#np").value); closeSheet(); toast("Account added."); Screens.setStaff({}); }
      catch (e) { $("#ns").disabled = false; toast(problem(e).join(" "), "error"); }
    };
  };
  view.querySelectorAll("[data-u]").forEach(el => el.onclick = () => {
    const u = users.find(x => x.id === Number(el.dataset.u));
    sheet(`<h3>${esc(u.full_name)} (${esc(u.username)})</h3>
      <button class="btn" id="ur">Reset Password…</button>
      <button class="btn ${u.is_active ? "danger" : "primary"}" id="ua">${u.is_active ? "Disable" : "Enable"}</button>
      <button class="btn" onclick="closeSheet()">Close</button>`);
    $("#ur").onclick = async () => {
      const pw = await prompt2("Reset Password", `New password for ${u.username} (6 or more)`, "", "password");
      if (pw === null) return;
      try { await Data.resetPassword(u.id, pw); toast("Password reset."); } catch (e) { toast(problem(e)[0], "error"); }
    };
    $("#ua").onclick = async () => {
      try { await Data.setUserActive(u.id, !u.is_active); closeSheet(); toast(u.is_active ? "Account disabled." : "Account enabled."); Screens.setStaff({}); }
      catch (e) { closeSheet(); toast(problem(e)[0], "error"); }
    };
  });
};

Screens.setImport = async function (args) {
  setTitle("Import Candidate Details");
  let rows;
  try { rows = await guard(() => Data.historical(args.q || "", !!args.incomplete)); } catch (e) { return; }
  view.innerHTML = `<p class="hint">Choose the Excel file with the "Candidate Details" sheet. Rows are saved for looking up only;
      they never become bookings. Rows already imported are skipped.</p>
    <div class="card"><input type="file" id="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet">
      <button class="btn primary" id="imp">Import from Excel…</button><div id="res"></div></div>
    <h3>Imported records</h3>
    <input id="q" type="search" placeholder="Search name, phone or course" value="${esc(args.q || "")}">
    <label class="check"><input type="checkbox" id="inc" ${args.incomplete ? "checked" : ""}> Only rows with missing details</label>
    <div class="hint">${rows.length} record(s)${rows.length >= 500 ? " (first 500)" : ""}</div>
    ${rows.map(r => `<div class="card"><b>${esc(r.foundation_name || "(no name)")}</b>
      <div class="sub">${esc(r.phone)} · ${esc(r.course)} · ${esc(r.timing)}</div>
      <div class="sub">${esc(r.starting_date || r.starting_date_raw || "")} → ${esc(r.ending_date || r.ending_date_raw || "")} · ${esc(r.gmail || "")}</div>
      ${r.missing_fields ? `<div class="sub" style="color:var(--warn)">Missing: ${esc(r.missing_fields)}</div>` : ""}
      <div class="sub">${esc(r.source_file)} · row ${r.source_row}</div></div>`).join("")}`;
  $("#imp").onclick = () => $("#file").click();
  $("#file").onchange = async () => {
    const file = $("#file").files[0];
    if (!file) return;
    $("#res").innerHTML = `<div class="spin">Reading ${esc(file.name)}…</div>`;
    try {
      const parsed = readCandidateDetails(await readXlsx(await file.arrayBuffer()));
      const incomplete = parsed.records.filter(r => r.missing_fields).length;
      if (!(await ask("Import Candidate Details", `${file.name}\nSheet: ${parsed.sheet} (header on row ${parsed.headerRow})\n` +
        `${parsed.records.length} row(s) found, ${incomplete} with missing details.\n\nImport them?`, "Import"))) { $("#res").innerHTML = ""; return; }
      const r = await Data.importRecords(file.name, parsed.sheet, parsed.records);
      toast(`Imported ${r.inserted} new row(s), ${r.duplicates} already there.`);
      Screens.setImport(args);
    } catch (e) { $("#res").innerHTML = errBox(problem(e)); }
  };
  let t; $("#q").oninput = () => { clearTimeout(t); t = setTimeout(() => { App.current.args = { q: $("#q").value, incomplete: $("#inc").checked }; Screens.setImport(App.current.args); }, 500); };
  $("#inc").onchange = () => { App.current.args = { q: $("#q").value, incomplete: $("#inc").checked }; Screens.setImport(App.current.args); };
};

/* ------------------------------------------------------------ Help & Guide */
const HELP = [
  ["book", "Book a lab slot", ["Tap Book at the bottom.", "Type the candidate's phone number and tap Search.",
    "Fill in name, Gmail, course, starting date (and exam date if known). Tap Next.",
    "Every machine shown is free for all 11 days. Tap one, then Confirm booking.",
    "Tap WhatsApp and Gmail: the message and the course's VPN document are attached. Press Send."],
    ["No free machine? Tap Find next free date.", "One phone number can have only one open booking at a time."]],
  ["check", "Search / check a candidate's booking", ["Tap 🔍 at the top of any screen (or the search box on Home).",
    "Type a phone number and tap Search phone number: an open booking opens, otherwise the new-booking form.",
    "Or type a name, Gmail, course or IP: matching bookings appear below as you type.",
    "Book tab = Search by phone number (it counts the digits for you). Bookings tab = search with filters.",
    "Tap a booking to see everything: machine login, slot, messages, slot days."], []],
  ["change", "Change, extend or move a booking", ["Open the booking.", "Change booking → Extend / Change shift / Move machine. Only free choices can be picked.",
    "Edit Allocation changes name, phone, Gmail, course, shift or the exam / ending date."], ["Every change is checked for clashes and repair dates, like on the PC."]],
  ["cancel", "Cancel or delete", ["Open the booking → Cancel this booking. The record stays in history.",
    "Admins can also Delete permanently (removes it from history and reports)."], []],
  ["machines", "Machines", ["Machines tab: pick the category and the date.", "Green = available (tap to book that shift). Red = booked, starts within 10 days. Blue = booked 10+ days ahead.",
    "View Records shows every booking of that machine."], []],
  ["today", "Today and reminders", ["More → Today: who starts, ends or has an exam today, who starts tomorrow, machines under repair.",
    "WhatsApp reminders: tap Send on WhatsApp, then Send in WhatsApp. Done hides one without sending."], []],
  ["reports", "Reports and monthly summary", ["More → Reports: choose a report and dates, Generate, then Export to Excel (share it to Drive, WhatsApp or Gmail).",
    "More → Monthly summary: bookings and machine usage for a month, ‹ › to change month, Export to Excel."], []],
  ["settings", "Settings (Admin)", ["PCs & IP Addresses: add machines, set the login sent to candidates, under repair dates, deactivate.",
    "Courses, Shift Timings, Email (office Gmail), WhatsApp (country code), Staff & Activity, Import Candidate Details.",
    "Backup & Restore and the Shared Database are on the PC software."], []],
  ["sync", "Same bookings on every phone and PC", ["This phone uses the same online database as the PCs.",
    "A booking, change or cancel anywhere shows everywhere within a few seconds.", "No internet: the top shows Offline and nothing can be saved."], []],
];
Screens.help = function (args) {
  setTitle("Help & Guide");
  view.innerHTML = `<h2>Help & Guide</h2>
    ${HELP.map(([k, title, steps, tips]) => `<details class="card help" ${args.topic === k ? "open" : ""}><summary><b>${esc(title)}</b></summary>
      <ol class="steps">${steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
      ${tips.length ? `<div class="hint">${tips.map(t => "💡 " + esc(t)).join("<br>")}</div>` : ""}</details>`).join("")}
    <button class="btn" id="tour">Show welcome tour</button>`;
  $("#tour").onclick = () => Screens.tour({});
};
