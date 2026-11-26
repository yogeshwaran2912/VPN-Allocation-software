/* Screens: connect, sign in, welcome tour, Dashboard, Today, Book (search → details → machine → result). */
"use strict";

/* ---------------------------------------------------------------- charts */
function areaChart(series) {
  const w = 320, h = 120, max = Math.max(1, ...series.map(p => p.n));
  const pts = series.map((p, i) => [8 + i * (w - 16) / (series.length - 1), h - 14 - (p.n / max) * (h - 30)]);
  const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const area = line + ` L ${pts[pts.length - 1][0]} ${h - 14} L ${pts[0][0]} ${h - 14} Z`;
  return `<svg viewBox="0 0 ${w} ${h}" class="chart"><defs><linearGradient id="ag" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="var(--accent)" stop-opacity=".55"/><stop offset="1" stop-color="var(--accent)" stop-opacity="0"/></linearGradient></defs>
    <path d="${area}" fill="url(#ag)"/><path d="${line}" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linejoin="round"/>
    <text x="8" y="${h - 1}" class="axis">${esc(D.display(series[0].day).slice(0, 6))}</text>
    <text x="${w - 8}" y="${h - 1}" class="axis" text-anchor="end">${esc(D.display(series[series.length - 1].day).slice(0, 6))}</text></svg>`;
}
function sparkline(values) {
  const w = 90, h = 26, max = Math.max(1, ...values);
  const d = values.map((v, i) => (i ? "L" : "M") + (i * w / (values.length - 1)).toFixed(1) + " " + (h - 2 - v / max * (h - 4)).toFixed(1)).join(" ");
  return `<svg viewBox="0 0 ${w} ${h}" class="spark"><path d="${d}" fill="none" stroke="var(--accent)" stroke-width="2"/></svg>`;
}
function ring(fraction, caption) {
  const r = 52, c = 2 * Math.PI * r, f = Math.max(0, Math.min(1, fraction || 0));
  return `<div class="ring"><svg viewBox="0 0 130 130"><circle cx="65" cy="65" r="${r}" class="ring-bg"/>
      ${c * f >= 1 ? `<circle cx="65" cy="65" r="${r}" class="ring-fg" stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 65 65)"/>` : ""}
      <text x="65" y="72" text-anchor="middle" class="ring-n">${Math.round(f * 100)}%</text></svg>
    <div class="hint" style="text-align:center">${esc(caption)}</div></div>`;
}
function bars(rows) {
  return rows.map(([name, used, total]) => {
    const pct = total ? Math.round(100 * used / total) : 0;
    return `<div class="bar"><div class="bar-top"><span>${esc(name)}</span><b>${used} / ${total} · ${pct}%</b></div>
      <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div></div>`;
  }).join("");
}

/* ------------------------------------------------------- connect / sign in */
Screens.setup = function () {
  $("#tabs").classList.add("hidden");
  setTitle("Connect to your bookings");
  const cfg = DB.cfg || {};
  view.innerHTML = `
    <h2>Connect this phone</h2>
    <p class="hint">Use the same shared online database link and token as the PCs
      (PC software → Settings → Shared Database). Ask your admin for them.</p>
    <div class="card">
      <label>Database link</label>
      <input id="url" autocomplete="off" autocapitalize="off" placeholder="libsql://name-yourname.turso.io" value="${esc(cfg.url || "")}">
      <label>Token</label>
      <input id="token" type="password" autocomplete="off" placeholder="Paste the token" value="${esc(cfg.token || "")}">
      <div id="err"></div>
      <button class="btn primary" id="go">Connect</button>
    </div>
    <ol class="steps">
      <li>On the main PC open Settings → Shared Database and connect it first.</li>
      <li>Type the same database link and token here.</li>
      <li>Then sign in with your staff username and password.</li>
    </ol>`;
  $("#go").onclick = async () => {
    const url = $("#url").value.trim(), token = $("#token").value.trim();
    if (!url) { $("#err").innerHTML = errBox(["Please type the database link."]); return; }
    $("#go").disabled = true; $("#go").textContent = "Connecting…";
    const old = DB.cfg;
    DB.cfg = { url, token };
    try {
      const row = await DB.one("SELECT COUNT(*) AS n FROM categories");
      if (!row || !row.n) throw new Error("This database has no bookings yet. Connect the main PC first.");
      DB.save(url, token);
      setOnline(true);
      await start();
    } catch (e) {
      DB.cfg = old;
      $("#err").innerHTML = errBox(problem(e));
      $("#go").disabled = false; $("#go").textContent = "Connect";
    }
  };
};

Screens.login = function () {
  $("#tabs").classList.add("hidden");
  setTitle("Sign in");
  view.innerHTML = `
    <h2>Sign in</h2>
    <p class="hint">Use the same staff username and password as on the PC.</p>
    <div class="card">
      <label>Username</label><input id="u" autocomplete="username" autocapitalize="off">
      <label>Password</label><input id="p" type="password" autocomplete="current-password">
      <div id="err"></div>
      <button class="btn primary" id="go">Sign in</button>
    </div>`;
  const go = async () => {
    $("#go").disabled = true; $("#go").textContent = "Checking…";
    try {
      const user = await Rules.signIn($("#u").value, $("#p").value);
      if (!user) throw new UserError(["Wrong username or password, or the account is switched off."]);
      Rules.user = user;
      localStorage.setItem("vpn_user", JSON.stringify(user));
      enterApp();
    } catch (e) {
      $("#err").innerHTML = errBox(problem(e));
      $("#go").disabled = false; $("#go").textContent = "Sign in";
    }
  };
  $("#go").onclick = go;
  $("#p").addEventListener("keydown", e => { if (e.key === "Enter") go(); });
};

/* ---------------------------------------------------------- welcome tour */
const TOUR = [
  ["Welcome to Advantage Pro", "This app books lab machines for candidates, exactly like the PC software. Every phone and PC shares the same bookings."],
  ["Book in 4 taps", "Book tab → type the phone number → fill in the details → pick a free machine → Confirm."],
  ["Send the login + VPN document", "After booking tap WhatsApp and Gmail: the message and the course's VPN document are attached. Just press Send."],
  ["Check everything", "Home shows the dashboard. Bookings has every booking with filters. Machines shows who uses which machine. More has Today, Reports, Monthly summary, Settings and Help."],
];
Screens.tour = function (args) {
  let i = 0;
  const show = () => {
    const [t, x] = TOUR[i];
    sheet(`<div class="tour-dots">${TOUR.map((_, k) => `<i class="${k === i ? "on" : ""}"></i>`).join("")}</div>
      <h2>${esc(t)}</h2><p class="hint" style="font-size:15px">${esc(x)}</p>
      <div class="row2"><button class="btn" id="t-back" ${i ? "" : "disabled"}>Back</button>
        <button class="btn primary" id="t-next">${i === TOUR.length - 1 ? "Start" : "Next"}</button></div>
      <button class="btn ghost" id="t-skip">Skip tour</button>`);
    const done = () => { localStorage.setItem("vpn_tour_seen", "1"); closeSheet(); };
    $("#t-back").onclick = () => { i--; show(); };
    $("#t-next").onclick = () => { if (i === TOUR.length - 1) done(); else { i++; show(); } };
    $("#t-skip").onclick = done;
  };
  show();
};

/* -------------------------------------------------------------- Dashboard */
Screens.dashboard = async function (args) {
  setTitle("Dashboard");
  if (!args.quiet) loading();
  let d;
  try { d = await guard(() => Data.dashboard()); } catch (e) { view.innerHTML = errBox(problem(e)); return; }
  const h = new Date().getHours(), part = h < 12 ? "morning" : h < 17 ? "afternoon" : "evening";
  const s = d.stats, series = d.series.map(p => p.n);
  const total = series.reduce((x, y) => x + y, 0), last7 = series.slice(-7).reduce((x, y) => x + y, 0), prev7 = series.slice(-14, -7).reduce((x, y) => x + y, 0);
  const change = prev7 ? Math.round(100 * (last7 - prev7) / prev7) : null;
  const used = d.byCat.reduce((n, c) => n + c.used, 0), cap = d.byCat.reduce((n, c) => n + c.total, 0);
  view.innerHTML = `
    <h2>Good ${part}${Rules.user ? ", " + esc(Rules.user.full_name.split(" ")[0]) : ""}</h2>
    <p class="hint">${esc(new Date().toLocaleDateString("en-IN", { weekday: "long", day: "2-digit", month: "long", year: "numeric" }))}</p>
    <div class="search-box tap" id="dash-search"><svg viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/></svg>
      <span>Search phone number, name, Gmail, course or IP…</span></div>
    <div class="row3">
      <button class="btn" data-go="today">Today</button><button class="btn" data-go="monthly">Monthly report</button>
      <button class="btn primary" data-go="book">New booking</button></div>
    <div class="kpis" style="margin-top:12px">
      ${kpi(s.active, "Active bookings", "Open now or upcoming", "accent", sparkline(series.slice(-14)))}
      ${kpi(s.free, "Free slots today", `of ${s.slots} machine-shifts`, "ok")}
      ${kpi(s.exams, "Exams in 7 days", "Ending / exam dates this week", "cyan")}
      ${kpi(s.failed, "Failed notifications", s.failed ? "Resend from Bookings" : "All delivered", "bad")}
    </div>
    <div class="card">
      <div class="card-head"><b>New bookings · last 30 days</b>
        <span class="badge ${change !== null && change < 0 ? "b-Cancelled" : "b-Active"}">${change === null ? last7 + " this week" : (change >= 0 ? "▲ " : "▼ ") + Math.abs(change) + "% vs last week"}</span></div>
      <div class="big">${total} bookings</div>${areaChart(d.series)}</div>
    <div class="card"><div class="card-head"><b>Machine usage today</b></div>${ring(cap ? used / cap : 0, `${used} of ${cap} machine-shifts booked today`)}</div>
    <div class="card"><div class="card-head"><b>Today's utilisation by category</b></div>${bars(d.byCat.map(c => [c.name, c.used, c.total]))}</div>
    <h3>Recent bookings</h3>
    ${d.recent.length ? d.recent.map(a => bookingCard(a)).join("") : `<div class="empty">No bookings yet. Use New booking to add one.</div>`}`;
  view.querySelectorAll("[data-go]").forEach(b => b.onclick = () => {
    const g = b.dataset.go;
    if (g === "book") showTab("book"); else nav(g, {}, true);
  });
  $("#dash-search").onclick = openSearch;
  wireOpen();
};

/* ------------------------------------------------------------------ Today */
Screens.today = async function (args) {
  setTitle("Today");
  if (!args.quiet) loading();
  let t;
  try { t = await guard(() => Data.today()); } catch (e) { view.innerHTML = errBox(problem(e)); return; }
  const reminders = App.settings.reminders ? t.reminders : [];
  const row = (a, extra) => bookingCard(a, (extra ? esc(extra) + " · " : "") +
    `<button class="mini wa-mini" data-wa="${a.id}">WhatsApp</button>`);
  const section = (title, list, empty, extraFn) => `<h3>${esc(title)} <span class="count">${list.length}</span></h3>
    ${list.length ? list.map(a => row(a, extraFn ? extraFn(a) : "")).join("") : `<div class="empty small">${esc(empty)}</div>`}`;
  view.innerHTML = `
    <h2>Today</h2><p class="hint">${esc(new Date().toLocaleDateString("en-IN", { weekday: "long", day: "2-digit", month: "long", year: "numeric" }))}</p>
    <div class="kpis">
      ${kpi(t.starting.length, "Starting today", "Give them their machine login", "ok")}
      ${kpi(t.ending.length, "Ending today", "Last day of their slot", "gold")}
      ${kpi(t.exams.length, "Exams today", "Wish them luck!", "accent")}
      ${kpi(t.free, "Free right now", `of ${t.slots} machine-shifts`, "cyan")}
      ${kpi(t.repairs.length, "Under repair", t.repairs.length ? "Not bookable today" : "All machines working", "bad")}
    </div>
    <h3>WhatsApp reminders to send <span class="count">${reminders.length}</span></h3>
    <p class="hint">${App.settings.reminders ? `Email reminders go out automatically from the PC (${t.emailsToday} sent today). ` : "Reminders are switched off (Settings → Email). "}
      Tap Send, then press Send in WhatsApp.</p>
    ${reminders.length ? reminders.map((r, i) => `<div class="card list-item">
        <div class="top"><div class="name">${esc(r.a.candidate_name)}</div><span class="badge b-Upcoming">${esc(r.title)}</span></div>
        <div class="sub">${esc(r.a.phone)} · ${esc(r.a.course)} · ${esc(r.a.ip_address)} · Shift ${r.a.shift_number}</div>
        <div class="row2"><button class="btn wa" data-rem="${i}">Send on WhatsApp</button><button class="btn" data-done="${i}">Done</button></div></div>`).join("")
      : `<div class="empty small">Nothing to send. All reminders are done.</div>`}
    ${section("Starting today", t.starting, "No slots start today.", a => "ends " + D.display(a.end))}
    ${section("Ending today", t.ending, "No slots end today.")}
    ${section("Exams today", t.exams, "No exams today.")}
    ${section("Starting tomorrow", t.tomorrow, "No slots start tomorrow.")}
    <h3>Machines under repair today <span class="count">${t.repairs.length}</span></h3>
    ${t.repairs.length ? t.repairs.map(m => `<div class="card list-item"><div class="name">${esc(m.pc_label)} · ${esc(m.ip_address)} (${esc(m.category_name)})</div>
        <div class="sub">Under repair ${D.display(D.fromIso(m.from_date))} → ${D.display(D.fromIso(m.to_date))}${m.reason ? " · " + esc(m.reason) : ""}</div></div>`).join("")
      : `<div class="empty small">All machines are working.</div>`}`;
  const all = [].concat(t.starting, t.ending, t.exams, t.tomorrow);
  view.querySelectorAll("[data-wa]").forEach(b => b.onclick = e => { e.stopPropagation(); sendWhatsApp(all.find(a => a.id === Number(b.dataset.wa))); });
  view.querySelectorAll("[data-rem]").forEach(b => b.onclick = async () => {
    const r = reminders[Number(b.dataset.rem)];
    openLink("https://wa.me/" + V.waNumber(r.a.phone, App.settings.code) + "?text=" + encodeURIComponent(reminderText(r.a, r.kind, App.settings.company)));
    await Data.markReminder(r.a.id, r.kind, "whatsapp", "Sent").catch(() => {});
    Screens.today({ quiet: true });
  });
  view.querySelectorAll("[data-done]").forEach(b => b.onclick = async () => {
    const r = reminders[Number(b.dataset.done)];
    await Data.markReminder(r.a.id, r.kind, "whatsapp", "Skipped").catch(() => {});
    Screens.today({ quiet: true });
  });
  wireOpen();
};

/* ------------------------------------------------------------------- Book */
Screens.book = function () {
  setTitle("Search");
  view.innerHTML = `
    <div class="steps-bar"><b class="on">1 Phone</b><b>2 Details</b><b>3 Machine</b><b>4 Send</b></div>
    <h2>Search by phone number</h2>
    <p class="hint">Type a phone number to see an existing booking, or to book a new slot.</p>
    <div class="card accent">
      <div class="search-box"><svg viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/></svg>
        <input id="phone" type="tel" inputmode="tel" placeholder="Phone number" autocomplete="off"></div>
      <div class="hint" id="hint"></div>
      <div id="err"></div>
      <button class="btn primary" id="go">Search</button>
    </div>
    <p class="hint" style="text-align:center">Looking for a name, Gmail, course or IP? Tap 🔍 at the top, or the Bookings tab.</p>
    <button class="btn ghost" id="guide">New here? Open the step-by-step guide</button>`;
  wireHint($("#phone"), $("#hint"));
  const go = async () => {
    $("#go").disabled = true; $("#go").textContent = "Searching…";
    try { if (!(await searchPhone($("#phone").value, $("#err")))) { $("#go").disabled = false; $("#go").textContent = "Search"; } }
    catch (e) { $("#go").disabled = false; $("#go").textContent = "Search"; }
  };
  $("#phone").addEventListener("input", () => { $("#err").innerHTML = ""; });
  $("#go").onclick = go;
  $("#guide").onclick = () => nav("help", { topic: "book" }, true);
  $("#phone").addEventListener("keydown", e => { if (e.key === "Enter") go(); });
  setTimeout(() => { const p = $("#phone"); if (p) p.focus(); }, 100);
};

Screens.form = async function (args) {
  setTitle("Candidate details  ·  " + args.phone);
  loading();
  let opts;
  try { opts = await guard(() => Rules.courseOptions()); } catch (e) { return; }
  const start = args.start !== undefined ? args.start : D.today();
  view.innerHTML = `
    <div class="steps-bar"><b class="done">1 Phone</b><b class="on">2 Details</b><b>3 Machine</b><b>4 Send</b></div>
    <h2>Candidate details</h2>
    <p class="hint">Phone ${esc(args.phone)} has no open booking. Fill in the details.</p>
    <div class="card">
      <label>Candidate name</label><input id="name" value="${esc(args.name || "")}" autocapitalize="words">
      <label>Gmail ID</label><input id="gmail" type="email" inputmode="email" autocapitalize="off" value="${esc(args.gmail || "")}">
      <label>Course</label>
      <select id="course">${opts.map((o, i) =>
        `<option value="${i}" ${args.course === o.name && args.category_id === o.category_id ? "selected" : ""}>${esc(o.name)}  ·  ${esc(o.category_name)}</option>`).join("")}</select>
      <label>Starting date</label>${dateInput("start", start, D.today())}
      <p class="hint" id="endnote"></p>
      <label>Exam date (optional)</label>${dateInput("exam", args.exam !== undefined ? args.exam : null, D.today())}
      <div id="err"></div>
      <button class="btn primary" id="next">Next: choose a machine</button>
    </div>`;
  const note = () => { const s = readDate("start"); $("#endnote").textContent = s !== null ? `The slot lasts 11 days: ends on ${D.display(s + BOOKING_DAYS)}.` : ""; };
  $("#start").addEventListener("change", note); note();
  $("#next").onclick = () => {
    const errors = [];
    const name = V.name($("#name").value); if (!name) errors.push("Candidate Name is required.");
    const gmail = $("#gmail").value.trim(); const ge = V.gmailError(gmail); if (ge) errors.push(ge);
    const s = readDate("start"); if (s === null) errors.push("Please choose the Starting date.");
    else if (s < D.today()) errors.push("Starting Date cannot be in the past.");
    const exam = readDate("exam"); if (exam !== null && s !== null && exam < s) errors.push("Exam Date cannot be before the Starting Date.");
    if (errors.length) { $("#err").innerHTML = errBox(errors); return; }
    const o = opts[Number($("#course").value)];
    const req = { phone: args.phone, name, gmail, course: o.name, category_id: o.category_id, start: s, exam };
    App.current.args = Object.assign({}, args, req);
    nav("slots", { req }, true);
  };
};

Screens.slots = async function (args) {
  const req = args.req;
  setTitle("Choose a machine");
  loading("Finding free machines…");
  let slots;
  try { slots = await guard(() => Rules.freeSlots(req.course, req.start)); } catch (e) { return; }
  const groups = {};
  slots.forEach(s => { (groups[s.shift_number] = groups[s.shift_number] || []).push(s); });
  const summary = `<div class="steps-bar"><b class="done">1 Phone</b><b class="done">2 Details</b><b class="on">3 Machine</b><b>4 Send</b></div>
    <div class="card"><div class="details">
      <div class="k">Candidate</div><div class="v">${esc(req.name)}</div>
      <div class="k">Course</div><div class="v hi">${esc(req.course)}</div>
      <div class="k">Starting date</div><div class="v">${D.display(req.start)}</div>
      <div class="k">Ending date</div><div class="v">${D.display(req.start + BOOKING_DAYS)}</div>
      <div class="k">Exam date</div><div class="v">${req.exam !== null ? D.display(req.exam) : "Not scheduled"}</div>
    </div></div>`;
  if (!slots.length) {
    view.innerHTML = `${args.notice ? `<div class="notice">${esc(args.notice)}</div>` : ""}${summary}
      <div class="empty">No free ${esc(req.course)} machine for the whole period.<br>Every machine is booked on at least one day.</div>
      <button class="btn primary" id="next">Find next free date</button>`;
    $("#next").onclick = async () => {
      $("#next").disabled = true; $("#next").textContent = "Searching the next 60 days…";
      const day = await Rules.nextFreeStart(req.course, req.start);
      if (day === null) { toast("No machine is free in the next 60 days. Add machines in Settings or cancel an old booking.", "warning"); $("#next").disabled = false; $("#next").textContent = "Find next free date"; return; }
      const notice = `Starting date moved from ${D.display(req.start)} to ${D.display(day)}, the first date with a free machine.`
        + (req.exam !== null && req.exam < day ? " The exam date was before the new start, so it was cleared." : "");
      const nreq = Object.assign({}, req, { start: day, exam: req.exam !== null && req.exam < day ? null : req.exam });
      App.current.args = { req: nreq, notice };
      Screens.slots(App.current.args);
    };
    return;
  }
  view.innerHTML = `${args.notice ? `<div class="notice">${esc(args.notice)}</div>` : ""}${summary}
    <p class="hint">Every machine shown is free for the whole period. Tap one, then Confirm booking.</p>
    ${Object.keys(groups).sort((a, b) => a - b).map(n => `
      <div class="shift-head"><b>Shift ${n}</b><span>${esc(groups[n][0].timing_text)} · <span class="badge b-Active">${groups[n].length} free</span></span></div>
      <div class="slots">${groups[n].map(s => `
        <button class="slot" data-k="${s.pc_id}-${s.shift_number}"><b>${esc(s.pc_label)}</b><small>${esc(s.ip_address)}</small><br><small>${esc(s.category_name)}</small></button>`).join("")}
      </div>`).join("")}
    <div style="height:90px"></div>
    <div class="sticky-bar"><div class="sel" id="sel">Tap a machine above</div>
      <button class="btn primary" id="confirm" disabled>Confirm booking</button></div>`;
  let chosen = null;
  view.querySelectorAll(".slot").forEach(b => b.onclick = () => {
    view.querySelectorAll(".slot").forEach(x => x.classList.remove("on"));
    b.classList.add("on");
    chosen = slots.find(s => `${s.pc_id}-${s.shift_number}` === b.dataset.k);
    $("#sel").textContent = `Selected: ${chosen.pc_label} · ${chosen.ip_address} · Shift ${chosen.shift_number}`;
    $("#confirm").disabled = false;
  });
  $("#confirm").onclick = async () => {
    if (!chosen) return;
    $("#confirm").disabled = true; $("#confirm").textContent = "Booking…";
    try {
      const id = await Rules.book(req, chosen);
      setOnline(true);
      App.stack = [];
      App.current = { name: "book", args: {} };
      toast(`Slot booked: ${chosen.pc_label} ${chosen.ip_address} for ${req.name}`);
      await nav("booking", { id, confirmed: true }, true);
      // Like the PC: Gmail opens by itself after a booking when that is switched on (Settings → Email).
      if (App.settings.emailEnabled && App.settings.sender) {
        const a = await Rules.get(id);
        if (a) setTimeout(() => sendGmail(a), 600);
      }
    } catch (e) {
      if (e instanceof SlotTakenError) { toast(e.message, "warning"); Screens.slots(args); return; }
      if (e instanceof UserError && e.allocation) { toast(e.errors[0], "warning"); nav("booking", { id: e.allocation.id, found: true }, true); return; }
      const errs = problem(e);
      sheet(`<h3>Not booked</h3>${errBox(errs.concat(e instanceof UserError ? [] : ["The booking was NOT saved. Check the internet and try again."]))}
             <button class="btn" onclick="closeSheet()">OK</button>`);
      $("#confirm").disabled = false; $("#confirm").textContent = "Confirm booking";
    }
  };
};
