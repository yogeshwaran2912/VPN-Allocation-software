/* Screens: booking details (+ send, slip, edit, change, cancel, delete), Bookings with filters,
   Machines, a machine's records, and booking straight from a machine. */
"use strict";

/* ------------------------------------------------------- booking details */
function dayTracker(a) {
  const total = a.end - a.start + 1, today = D.today(), cancelled = a.status === STATUS_CANCELLED;
  const cells = [];
  for (let i = 0; i < total; i++) {
    const day = a.start + i, done = !cancelled && day < today, now = !cancelled && day === today;
    cells.push(`<div class="day ${done ? "done" : ""} ${now ? "now" : ""} ${cancelled ? "off" : ""}">
      <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M9 20h6M12 16v4"/>${done ? '<path class="x" d="M6 6l12 12M18 6L6 18"/>' : ""}</svg>
      <small>${esc(D.display(day).slice(0, 6))}</small></div>`);
  }
  return `<div class="tracker">${cells.join("")}</div>
    <div class="legend"><span><i style="background:var(--muted)"></i>Day done (X)</span><span><i style="background:var(--accent)"></i>Today</span><span><i style="background:var(--ok)"></i>Coming</span></div>`;
}

Screens.booking = async function (args) {
  setTitle(args.confirmed ? "Booking confirmed" : "Booking");
  if (!args.quiet) loading();
  let a;
  try { a = await guard(() => Rules.get(args.id)); } catch (e) { return; }
  if (!a) { view.innerHTML = `<div class="empty">This booking no longer exists.</div>`; return; }
  const password = await guard(() => Crypto.unlock(a.pc_password_stored, secretKey()));
  const cancelled = a.status === STATUS_CANCELLED, editable = !cancelled;
  const left = cancelled ? 0 : Math.max(0, a.end < D.today() ? 0 : a.end - Math.max(D.today(), a.start) + 1);
  const grid = rows => `<div class="details">${rows.map(([k, v, hi]) =>
    `<div class="k">${esc(k)}</div><div class="v ${hi ? "hi" : ""}">${v}</div>`).join("")}</div>`;
  const nextFrom = a.end + 1;
  view.innerHTML = `
    ${args.confirmed ? `<div class="steps-bar"><b class="done">1 Phone</b><b class="done">2 Details</b><b class="done">3 Machine</b><b class="on">4 Send</b></div>
      <div class="card ok"><b>Slot booked successfully</b><div class="hint" style="margin:4px 0 0">
        Send the machine login to the candidate on WhatsApp and Gmail below. The VPN document is attached for you.</div></div>` : ""}
    ${args.found ? `<div class="card warn"><span class="badge b-Upcoming">1 slot booked</span>
        <p style="margin:8px 0 4px"><b>You have already booked 1 slot.</b></p>
        <div class="hint" style="margin:0">Only after completing this slot can you book another slot.</div>
        <div class="kpis three" style="margin-top:10px">${kpi(D.display(a.end), "Slot ends on", "", "gold")}${kpi(left, "Days remaining", "", "accent")}
          ${kpi(D.display(nextFrom), "Next booking from")}</div></div>` : ""}
    <div class="card">
      <div class="list-item"><div class="top"><div class="name">${esc(a.candidate_name)}</div>${badge(a)}</div>
        <div class="sub">Booking #${a.id} · ${esc(a.phone)} · ${esc(a.gmail)}</div></div></div>
    <div class="card"><h4>Candidate</h4>${grid([["Name", esc(a.candidate_name)], ["Phone number", esc(a.phone)], ["Gmail ID", esc(a.gmail)],
      ["Course", esc(a.course)], ["Category", esc(a.category_name)], ["Booked by", esc(a.created_by || "—")]])}</div>
    <div class="card"><h4>Machine</h4>${grid([["Allocated system", esc(`${a.pc_label}  ·  ${a.ip_address}`), 1],
      ["Username", esc(a.pc_username || "Not set"), 1],
      ["Password", password ? `<span id="pw">••••••</span> <button class="mini" id="pwb">Show</button>` : "Not set", 1]])}</div>
    <div class="card"><h4>Slot</h4>${grid([["Shift", esc(a.shift_label), 1], ["Starting date", D.display(a.start)], ["Ending date", D.display(a.end)],
      ["Exam date", a.exam !== null ? D.display(a.exam) : "Not scheduled"], ["Days remaining", String(left), 1], ["Total days", String(a.end - a.start + 1)]])}</div>
    <h3>Send to candidate</h3>
    ${editable ? `<button class="btn wa" id="wa">WhatsApp: message + VPN document</button>
      <button class="btn mail" id="gm">Gmail: email + VPN document</button>` : ""}
    <div class="row2"><button class="btn" id="slip">Booking slip (PDF)</button><button class="btn" id="cp">Copy message</button></div>
    <div class="row2"><button class="btn" id="wa2">WhatsApp text only</button><button class="btn" id="call">Call</button></div>
    <p class="hint">VPN document for this course: <b>${esc(vpnDocument(a.course, a.category_name))}</b></p>
    <div class="card"><h4>Messages</h4>${grid([["Email", esc(a.email_status || "Not sent")], ["WhatsApp", esc(a.whatsapp_status || "Not sent")]]
      .concat(a.email_sent_at ? [["Email sent at", esc(a.email_sent_at)]] : [])
      .concat(a.email_error ? [["Email problem", `<span style="color:var(--bad)">${esc(a.email_error)}</span>`]] : []))}</div>
    <div class="card"><h4>Record</h4>${grid([["Booked on", esc(a.created_at)], ["Last changed", esc(a.updated_at)],
      ["First session", esc(a.actual_start)], ["Last session", esc(a.actual_end)]]
      .concat(cancelled ? [["Cancellation reason", `<span style="color:var(--bad)">${esc(a.cancel_reason || "—")}</span>`]] : []))}</div>
    <div class="card"><h4>Slot days</h4>${dayTracker(a)}</div>
    <h3>Change</h3>
    ${editable ? `<div class="row2"><button class="btn" id="edit">Edit Allocation</button><button class="btn" id="change">Change booking</button></div>
      <button class="btn danger" id="cancel">Cancel this booking</button>` : `<p class="hint">Cancelled bookings cannot be changed.</p>`}
    ${Rules.isAdmin() ? `<button class="btn danger ghost" id="del">Delete permanently (Admin)</button>` : ""}
    <div class="row2"><button class="btn" id="hist">All bookings of this phone</button><button class="btn primary" id="next">${args.confirmed ? "Book next candidate" : "Search another phone"}</button></div>`;
  const on = (id, fn) => { const el = $("#" + id); if (el) el.onclick = fn; };
  on("pwb", () => { const s = $("#pw"); const shown = s.textContent !== "••••••"; s.textContent = shown ? "••••••" : password; $("#pwb").textContent = shown ? "Show" : "Hide"; });
  on("wa", () => sendWhatsApp(a));
  on("gm", () => sendGmail(a));
  on("wa2", async () => {
    openLink("https://wa.me/" + V.waNumber(a.phone, App.settings.code) + "?text=" + encodeURIComponent(await whatsappText(a, App.settings.company)));
    Rules.markSent(a.id, "whatsapp_status", "Opened in WhatsApp").catch(() => {});
  });
  on("cp", async () => { copyText(await whatsappText(a, App.settings.company)); toast("Message copied. Paste it anywhere."); });
  on("call", () => openLink("tel:" + (a.phone.startsWith("+") ? a.phone : "+" + V.waNumber(a.phone, App.settings.code))));
  on("slip", async () => { printHtml(await slipHtml(a), `Booking slip #${a.id}`); });
  on("edit", () => nav("edit", { id: a.id }, true));
  on("change", () => nav("change", { id: a.id }, true));
  on("hist", () => nav("list", { text: a.phone }, true));
  on("next", () => showTab("book"));
  on("cancel", () => {
    sheet(`<h3>Cancel booking #${a.id}?</h3><p class="hint">${esc(a.candidate_name)} · PC ${esc(a.ip_address)} · ${esc(a.shift_label)}.
           The record will be kept in history and the shift becomes available.</p>
           <label>Reason for cancellation (optional)</label><input id="reason">
           <button class="btn danger" id="yes">Yes, cancel booking</button><button class="btn" onclick="closeSheet()">No, keep it</button>`);
    $("#yes").onclick = async () => {
      $("#yes").disabled = true;
      try { await Rules.cancel(a, $("#reason").value); closeSheet(); toast("Booking cancelled."); Screens.booking({ id: a.id }); }
      catch (e) { closeSheet(); toast(problem(e)[0], "error"); }
    };
  });
  on("del", async () => {
    if (!(await ask("Delete Allocation Permanently", `Permanently delete allocation #${a.id} for ${a.candidate_name}?\n\nPC ${a.ip_address} · ${a.shift_label}\n\n` +
      "The record will be removed from history and reports. This cannot be undone.\n(To keep the record, use Cancel instead.)", "Delete permanently", true))) return;
    try { await Rules.remove(a); toast("Booking deleted."); back() || showTab("list"); } catch (e) { toast(problem(e)[0], "error"); }
  });
};

/* ---------------------------------------------------------- booking slip */
async function slipHtml(a) {
  const rows = await bookingDetails(a);
  const hi = new Set(["PC IP Address", "Username", "Password", "Shift"]);
  const company = App.settings.company;
  return `<!doctype html><html><head><meta charset="utf-8"><title>Booking slip #${a.id}</title><style>
    @page { size: A4; margin: 14mm; } body { font-family: "Segoe UI", Roboto, Arial, sans-serif; color: #1C2433; margin: 0; }
    .head { display: flex; align-items: center; gap: 16px; border-bottom: 3px solid #0E9C90; padding-bottom: 12px; }
    .head img { width: 70px; height: 70px; border-radius: 50%; } .co { font-size: 24px; font-weight: 700; } .tag { color: #6B7280; font-size: 12px; }
    .right { margin-left: auto; text-align: right; } .right .t { color: #0E9C90; font-weight: 700; font-size: 17px; } .muted { color: #6B7280; font-size: 12px; }
    table { width: 100%; border-collapse: separate; border-spacing: 0; border: 1px solid #E1DDD3; border-radius: 10px; overflow: hidden; margin: 14px 0; }
    td { padding: 8px 14px; font-size: 13px; } tr:nth-child(odd) td { background: #F4F2EC; } td.k { color: #6B7280; width: 34%; } td.v { font-weight: 700; } td.hi { color: #0E9C90; }
    li { color: #6B7280; font-size: 12px; margin: 4px 0; } .foot { border-top: 1px solid #E1DDD3; margin-top: 18px; padding-top: 8px; text-align: center; color: #6B7280; font-size: 11px; }
    </style></head><body>
    <div class="head"><img src="logo.png"><div><div class="co">${esc(company)}</div><div class="tag">Networking with success</div></div>
      <div class="right"><div class="t">LAB BOOKING SLIP</div><b>Booking #${a.id}</b><div class="muted">Issued ${esc(new Date().toLocaleString("en-IN"))}</div></div></div>
    <p><b>Dear ${esc(a.candidate_name)},</b></p>
    <p class="muted">Your lab slot is confirmed. Use the machine below during your shift every day from ${D.display(a.start)} to ${D.display(a.end)}.</p>
    <table>${rows.map(([k, v]) => `<tr><td class="k">${esc(k)}</td><td class="v ${hi.has(k) ? "hi" : ""}">${esc(v)}</td></tr>`).join("")}</table>
    <b>Please note</b><ul><li>Keep your machine username and password private.</li><li>Come on time: the machine is reserved only during your shift.</li>
      <li>Only one open booking per phone number. A new slot can start after this one ends.</li><li>For any change, contact the lab office with your Booking ID.</li>
      <li>${esc(vpnLine(a))}</li></ul>
    <div class="foot">${esc(company)} · Networking with success · Generated by the VPN Allocation Software</div></body></html>`;
}

/* ----------------------------------------------- Edit Allocation / Allocate */
async function allocationForm(args) {
  // args: {id} for Edit Allocation, or {pc_id, shift, day} for Machines → Allocate
  const editing = args.id != null;
  setTitle(editing ? `Edit Allocation #${args.id}` : "New Allocation");
  loading();
  let lk, a = null;
  try { lk = await guard(() => lookups()); if (editing) a = await Rules.get(args.id); } catch (e) { return; }
  if (editing && (!a || a.status === STATUS_CANCELLED)) { view.innerHTML = `<div class="empty">Cancelled allocations cannot be edited.</div>`; return; }
  const pc = lk.pcs.find(p => p.id === (editing ? a.pc_id : args.pc_id));
  const cat = lk.cats.find(c => c.id === pc.category_id);
  const courses = lk.courses.filter(c => c.category_id === pc.category_id).map(c => c.name);
  if (editing && !courses.includes(a.course)) courses.push(a.course);
  const end0 = editing ? a.end : (args.day != null ? args.day : D.today()) + BOOKING_DAYS;
  view.innerHTML = `
    <h2>${editing ? `Edit Allocation #${a.id}` : "New Allocation"}</h2>
    <p class="hint">◆ ${esc(cat.name)} · ${esc(pc.label)}</p>
    <div class="card">
      <label>PC IP Address</label><input value="${esc(pc.ip_address)}" readonly>
      <label>Candidate Name *</label><input id="name" maxlength="120" placeholder="Candidate's full name" value="${esc(editing ? a.candidate_name : "")}">
      <label>Shift *</label><select id="shift"><option value="">Select a shift</option>${options(lk.shifts.map(s => [s.shift_number, s.label]),
        editing ? a.shift_number : (args.shift != null ? args.shift : ""))}</select>
      <label>Course *</label><select id="course"><option value="">Select a course</option>${options(courses.map(c => [c, c]), editing ? a.course : "")}</select>
      <label>Exam / Ending Date *</label>${dateInput("end", end0)}
      <p class="hint" id="startnote"></p>
      <label>Phone Number *</label><input id="phone" type="tel" placeholder="India: 10 digits · other countries: +971 50 123 4567" value="${esc(editing ? a.phone : "")}">
      <label>Gmail ID *</label><input id="gmail" type="email" autocapitalize="off" placeholder="name@gmail.com" value="${esc(editing ? a.gmail : "")}">
      <div id="avail" class="hint"></div><button class="btn hidden" id="suggest"></button>
      <div id="err"></div>
      <button class="btn primary" id="save">${editing ? "Save changes" : "Save Allocation"}</button>
      <p class="hint">* Required fields</p>
    </div>`;
  let suggestion = null, seq = 0;
  const check = async () => {
    const my = ++seq, end = readDate("end"), shift = $("#shift").value;
    $("#suggest").classList.add("hidden"); suggestion = null; $("#save").disabled = false;
    if (end !== null) $("#startnote").textContent = `Starting Date = ${D.display(end - BOOKING_DAYS)} (Exam / Ending Date − 10 days). The shift is booked for the whole period.`;
    if (!shift || end === null) { $("#avail").className = "hint"; $("#avail").textContent = "Select a shift to check availability."; return; }
    const r = await Rules.availability(pc.id, Number(shift), end, editing ? a.id : null);
    if (my !== seq) return;
    if (!r.conflicts.length) {
      const days = end - BOOKING_DAYS - D.today();
      $("#avail").className = days >= 10 ? "avail blue" : "avail red";
      $("#avail").textContent = `✓ Free: Shift ${shift} on ${pc.ip_address} is available from ${D.display(end - BOOKING_DAYS)} to ${D.display(end)}.\n` +
        (days >= 10 ? `● Booking colour: BLUE (advance booking — starts in ${days} days ≥ 10d)` : `● Booking colour: RED (imminent booking — starts in ${days} days < 10d)`);
    } else {
      const c = r.conflicts[0], freeFrom = Math.max(...r.conflicts.map(x => x.end)) + 1;
      $("#avail").className = "avail bad";
      $("#avail").textContent = `✗ Booked: ${c.candidate_name} has Shift ${c.shift_number} on this PC from ${D.display(c.start)} to ${D.display(c.end)}. This shift is free again from ${D.display(freeFrom)}.`;
      $("#save").disabled = true;
      suggestion = await Rules.nextAvailableExamDate(pc.id, Number(shift), end, editing ? a.id : null);
      if (suggestion !== null && my === seq) { $("#suggest").textContent = `Use earliest free exam date (${D.display(suggestion)})`; $("#suggest").classList.remove("hidden"); }
    }
  };
  ["shift", "end"].forEach(id => $("#" + id).addEventListener("change", check));
  $("#suggest").onclick = () => { $("#end").value = D.toIso(suggestion); check(); };
  check();
  $("#save").onclick = async () => {
    const d = { pc_id: pc.id, name: $("#name").value, shift_number: $("#shift").value ? Number($("#shift").value) : null,
                course: $("#course").value, end: readDate("end"), phone: $("#phone").value, gmail: $("#gmail").value };
    if (editing && !(await ask("Confirm Changes", `Save changes to allocation #${a.id} for ${a.candidate_name}?`, "Save"))) return;
    $("#save").disabled = true;
    try {
      const id = editing ? await Rules.update(a.id, d) : await Rules.create(d);
      toast(editing ? `Allocation #${id} saved.` : `Allocation #${id} saved.`);
      if (editing) back(); else { App.current = App.stack.pop(); nav("booking", { id, confirmed: true }, true); }
    } catch (e) { $("#err").innerHTML = errBox(problem(e)); $("#save").disabled = false; check(); }
  };
}
Screens.edit = allocationForm;
Screens.allocate = allocationForm;

/* -------------------------------------------------------- Change booking */
Screens.change = async function (args) {
  setTitle("Change booking");
  loading();
  let a;
  try { a = await guard(() => Rules.get(args.id)); } catch (e) { return; }
  const tab = args.tab || "extend";
  view.innerHTML = `
    <h2>Change booking #${a.id}</h2><p class="hint">${esc(a.candidate_name)} · ${esc(a.pc_label)} ${esc(a.ip_address)} · Shift ${a.shift_number} · ${D.display(a.start)} → ${D.display(a.end)}</p>
    <div class="chips">${[["extend", "Extend"], ["shift", "Change shift"], ["move", "Move machine"]].map(([k, l]) =>
      `<button class="chip ${k === tab ? "on" : ""}" data-t="${k}">${l}</button>`).join("")}</div>
    <div id="pane"><div class="spin">Checking…</div></div>`;
  view.querySelectorAll(".chip").forEach(c => c.onclick = () => { App.current.args = { id: a.id, tab: c.dataset.t }; Screens.change(App.current.args); });
  const pane = $("#pane");
  const done = what => { toast(`Booking #${a.id} ${what}.`); App.current = App.stack.pop(); nav("booking", { id: a.id }, false); };
  if (tab === "extend") {
    pane.innerHTML = `<div class="card"><label>Extra days</label><input id="days" type="number" min="1" max="60" value="1">
      <div id="ext" class="hint"></div><button class="btn primary" id="go">Extend booking</button></div>`;
    const check = async () => {
      const n = Number($("#days").value) || 0, newEnd = a.end + n;
      if (n < 1) { $("#ext").textContent = "Choose at least 1 extra day."; $("#go").disabled = true; return; }
      const p = await Rules.problems(a, a.pc_id, a.shift_number, a.start, newEnd);
      $("#ext").className = p.length ? "avail bad" : "avail blue";
      $("#ext").textContent = p.length ? "✗ " + p.join("; ") : `✓ New ending date: ${D.display(newEnd)}`;
      $("#go").disabled = p.length > 0;
    };
    $("#days").addEventListener("input", check); check();
    $("#go").onclick = async () => { try { await Rules.extend(a, Number($("#days").value)); done("extended"); } catch (e) { toast(problem(e)[0], "error"); } };
  } else {
    const list = await guard(() => (tab === "shift" ? Rules.shiftOptions(a) : Rules.machineOptions(a)));
    pane.innerHTML = list.length ? list.map((o, i) => `<div class="card ${o.free ? "tap" : "dim"}" data-i="${i}">
        <div class="top"><b>${esc(o.label)}</b><span class="badge ${o.free ? "b-Active" : "b-Cancelled"}">${o.free ? "Free" : "Busy"}</span></div>
        ${o.reason ? `<div class="sub">${esc(o.reason)}</div>` : ""}</div>`).join("")
      : `<div class="empty">No other machine offers ${esc(a.course)}.</div>`;
    pane.querySelectorAll(".tap").forEach(el => el.onclick = async () => {
      const o = list[Number(el.dataset.i)];
      if (!(await ask(tab === "shift" ? "Change shift" : "Move machine",
        tab === "shift" ? `Move ${a.candidate_name} to ${o.label}?` : `Move ${a.candidate_name} to ${o.label}?`, "Yes, change"))) return;
      try {
        if (tab === "shift") { await Rules.changeShift(a, o.key); done("moved to Shift " + o.key); }
        else { await Rules.moveMachine(a, o.key, o.ip); done("moved to " + o.ip); }
      } catch (e) { toast(problem(e)[0], "error"); }
    });
  }
};

/* ---------------------------------------------------- Bookings (history) */
Screens.list = async function (args) {
  setTitle(args.pc_label ? "Records · " + args.pc_label : "Bookings");
  const f = Object.assign({ text: "", status: "", category_id: "", pc_id: "", course: "", shift_number: "", from: "", to: "" }, args);
  let lk;
  try { lk = await guard(() => lookups()); } catch (e) { view.innerHTML = errBox(problem(e)); return; }
  const courseList = Array.from(new Set(lk.courses.filter(c => !f.category_id || c.category_id === Number(f.category_id)).map(c => c.name)));
  view.innerHTML = `
    <input id="q" type="search" placeholder="Search name, phone, email, course or IP" value="${esc(f.text)}">
    <div class="chips">${[["", "All statuses"], ["Active", "Active"], ["Completed", "Completed"], ["Cancelled", "Cancelled"]].map(([s, l]) =>
      `<button class="chip ${s === f.status ? "on" : ""}" data-s="${s}">${l}</button>`).join("")}</div>
    <details class="filters" ${f.category_id || f.pc_id || f.course || f.shift_number || f.from ? "open" : ""}><summary>More filters</summary>
      <div class="row2"><div><label>Category</label><select id="fcat"><option value="">All categories</option>${options(lk.cats.map(c => [c.id, c.name]), f.category_id)}</select></div>
        <div><label>PC</label><select id="fpc"><option value="">All PCs</option>${options(lk.pcs.filter(p => !f.category_id || p.category_id === Number(f.category_id))
          .map(p => [p.id, `${p.ip_address} (${p.label})`]), f.pc_id)}</select></div></div>
      <div class="row2"><div><label>Course</label><select id="fcourse"><option value="">All courses</option>${options(courseList.map(c => [c, c]), f.course)}</select></div>
        <div><label>Shift</label><select id="fshift"><option value="">All shifts</option>${options(lk.shifts.map(s => [s.shift_number, "Shift " + s.shift_number]), f.shift_number)}</select></div></div>
      <label>Date range (booking period overlaps)</label>
      <div class="row2"><input type="date" id="ffrom" value="${f.from}"><input type="date" id="fto" value="${f.to}"></div>
      <button class="btn" id="clear">Clear Filters</button></details>
    <div class="hint" id="count"></div>
    <div id="results"><div class="spin">Loading…</div></div>`;
  const read = () => {
    Object.assign(f, { text: $("#q").value, category_id: $("#fcat").value, pc_id: $("#fpc").value, course: $("#fcourse").value,
                       shift_number: $("#fshift").value, from: $("#ffrom").value, to: $("#fto").value });
    App.current.args = Object.assign({}, f);
  };
  const run = async () => {
    if (!$("#q")) return;
    read();
    if (f.from && f.to && f.to < f.from) { $("#count").textContent = "'To' date is before 'From' date"; $("#results").innerHTML = ""; return; }
    let rows;
    try {
      rows = await guard(() => Rules.search({ text: f.text, status: f.status || null,
        category_id: f.category_id ? Number(f.category_id) : null, pc_id: f.pc_id ? Number(f.pc_id) : null,
        course: f.course || null, shift_number: f.shift_number ? Number(f.shift_number) : null,
        date_from: f.from ? D.fromIso(f.from) : null, date_to: f.to ? D.fromIso(f.to) : null }));
    } catch (e) { $("#results").innerHTML = errBox(problem(e)); return; }
    $("#count").textContent = `${rows.length} record(s)`;
    const shown = rows.slice(0, 300);
    $("#results").innerHTML = shown.length ? shown.map(a => bookingCard(a, `Email: ${esc(a.email_status || "—")}${a.cancel_reason ? " · Reason: " + esc(a.cancel_reason) : ""}`)).join("") +
      (rows.length > 300 ? `<div class="hint">Showing the first 300. Use the search or filters to narrow down.</div>` : "")
      : `<div class="empty">No bookings found.</div>`;
    wireOpen($("#results"));
  };
  App.listRun = run;
  let timer;
  $("#q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 350); });
  ["fcat", "fpc", "fcourse", "fshift", "ffrom", "fto"].forEach(id => $("#" + id).addEventListener("change", () => {
    if (id === "fcat") { read(); f.pc_id = ""; f.course = ""; Screens.list(f); return; }
    run();
  }));
  view.querySelectorAll(".chip").forEach(c => c.onclick = () => {
    view.querySelectorAll(".chip").forEach(x => x.classList.remove("on")); c.classList.add("on"); f.status = c.dataset.s; run();
  });
  $("#clear").onclick = () => Screens.list({});
  run();
};

/* --------------------------------------------------------------- Machines */
Screens.machines = async function (args) {
  setTitle("Machines");
  if (!args.quiet) loading();
  let lk, m;
  try {
    lk = await guard(() => lookups());
    args.category_id = args.category_id || (lk.cats[0] && lk.cats[0].id);
    args.day = args.day !== undefined ? args.day : D.today();
    App.current.args = Object.assign({}, args, { quiet: undefined });
    m = await guard(() => Data.machines(args.category_id, args.day));
  } catch (e) { view.innerHTML = errBox(problem(e)); return; }
  const legend = `<div class="legend"><span><i style="background:#4fd1a555"></i>Available</span><span><i style="background:var(--bad)"></i>Booked (&lt; 10 days)</span>
    <span><i style="background:#5b8cff"></i>Booked (≥ 10 days)</span><span><i style="background:#ffc56b88"></i>Under repair</span></div>`;
  view.innerHTML = `
    <div class="row2"><div><label>Category</label><select id="cat">${options(lk.cats.map(c => [c.id, c.name]), args.category_id)}</select></div>
      <div><label>Availability for date</label>${dateInput("day", args.day)}</div></div>
    <button class="btn ghost" id="todayb">Today</button>
    <p class="hint">${m.cards.length} PCs · ${m.booked} of ${m.total} shift slots booked on/after ${D.display(args.day)} · Tap an available shift to allocate</p>
    ${legend}
    ${m.cards.map(({ pc, statuses, repair, free }) => `<div class="card pc-card">
      <div class="top"><b>${esc(pc.label)} · ${esc(pc.ip_address)}</b><span class="badge ${free ? "b-Active" : "b-Cancelled"}">${repair ? "Under repair" : free + " free"}</span></div>
      ${m.shifts.map(sh => {
        const a = statuses[sh.shift_number];
        if (repair) return `<div class="shift-row repair"><b>Shift ${sh.shift_number}</b><span>${esc(sh.timing)}<br>✕ Under repair — not bookable</span></div>`;
        if (a) {
          const adv = a.start - D.today() >= 10;
          return `<div class="shift-row ${adv ? "advance" : "booked"}" data-open="${a.id}"><b>Shift ${sh.shift_number}</b>
            <span>${esc(sh.timing)}<br>● ${esc(a.candidate_name)} · ${D.display(a.start)} → ${D.display(a.end)}</span></div>`;
        }
        return `<div class="shift-row free" data-alloc="${sh.shift_number}" data-pc="${pc.id}"><b>Shift ${sh.shift_number}</b><span>${esc(sh.timing)}<br>○ Available — tap to book</span></div>`;
      }).join("")}
      <div class="row2"><button class="btn" data-rec="${pc.id}">View Records</button>
        <button class="btn primary" data-allocate="${pc.id}" ${free ? "" : "disabled"}>Allocate</button></div></div>`).join("")}`;
  $("#cat").onchange = () => Screens.machines({ category_id: Number($("#cat").value), day: args.day });
  $("#day").onchange = () => { const d = readDate("day"); if (d !== null) Screens.machines({ category_id: args.category_id, day: d }); };
  $("#todayb").onclick = () => Screens.machines({ category_id: args.category_id, day: D.today() });
  wireOpen();
  view.querySelectorAll("[data-alloc]").forEach(el => el.onclick = () =>
    nav("allocate", { pc_id: Number(el.dataset.pc), shift: Number(el.dataset.alloc), day: args.day }, true));
  view.querySelectorAll("[data-allocate]").forEach(el => el.onclick = () => nav("allocate", { pc_id: Number(el.dataset.allocate), day: args.day }, true));
  view.querySelectorAll("[data-rec]").forEach(el => el.onclick = () => {
    const pc = lk.pcs.find(p => p.id === Number(el.dataset.rec));
    nav("list", { pc_id: String(pc.id), category_id: String(pc.category_id), pc_label: pc.label }, true);
  });
};
