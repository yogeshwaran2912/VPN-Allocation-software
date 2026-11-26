/* Core of the phone app: navigation, helpers, colours, clock, live updates, start-up.
   The screens themselves are in screens_*.js. */
"use strict";

const $ = sel => document.querySelector(sel);
const view = $("#view");
const esc = s => String(s === null || s === undefined ? "" : s)
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const App = {
  tab: "home",
  stack: [],          // screens opened on top of a tab (Back goes through them)
  current: null,      // {name, args}
  settings: { company: COMPANY, code: "91", sender: "", emailEnabled: false, reminders: true },
  syncVersion: null,
  lookups: null,
};
const Screens = {};

/* ------------------------------------------------------------- helpers */
function toast(msg, kind) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "show " + (kind || "");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { t.className = ""; }, kind === "error" ? 6000 : 3500);
}
function setOnline(ok) { $("#net").classList.toggle("hidden", ok); }
function errBox(errors) { return `<div class="errors">${errors.map(e => `<div>${esc(e)}</div>`).join("")}</div>`; }
function loading(text) { view.innerHTML = `<div class="spin">${esc(text || "Loading…")}</div>`; }
function problem(e) {
  if (e instanceof UserError) return e.errors;
  const msg = (e && e.message) || String(e);
  if (/internet|network|failed to fetch/i.test(msg)) setOnline(false);
  return [msg];
}
/** Runs a database call for a screen. If staff moved to another screen while it was
 *  loading, the old screen simply stops (it never draws over the new one). */
async function guard(fn) {
  const seq = App.seq;
  let r;
  try { r = await fn(); setOnline(true); }
  catch (e) {
    if (seq !== App.seq) return new Promise(() => {});
    toast(problem(e)[0], "error"); throw e;
  }
  if (seq !== App.seq) return new Promise(() => {});
  return r;
}
function setTitle(t) { $("#top-title").textContent = t; }

function nav(name, args, push) {
  App.seq = (App.seq || 0) + 1;
  if (push && App.current) App.stack.push(App.current);
  App.current = { name, args: args || {} };
  $("#back").classList.toggle("hidden", App.stack.length === 0);
  closeSheet();
  window.scrollTo(0, 0);
  return Screens[name](args || {});
}
function back() {
  if (!$("#sheet").classList.contains("hidden")) { closeSheet(); return true; }
  if (!App.stack.length) return false;
  App.seq = (App.seq || 0) + 1;
  App.current = App.stack.pop();
  $("#back").classList.toggle("hidden", App.stack.length === 0);
  Screens[App.current.name](App.current.args);
  return true;
}
window.__back = () => (back() ? "1" : "0");
$("#back").addEventListener("click", back);

const TABS = { home: "dashboard", book: "book", list: "list", machines: "machines", more: "more" };
function showTab(tab) {
  App.tab = tab;
  App.stack = [];
  document.querySelectorAll("nav#tabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === tab));
  nav(TABS[tab], {});
}
document.querySelectorAll("nav#tabs button").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));

function sheet(html) {
  const s = $("#sheet");
  s.innerHTML = `<div class="panel">${html}</div>`;
  s.classList.remove("hidden");
  s.onclick = e => { if (e.target === s) closeSheet(); };
}
function closeSheet() { $("#sheet").classList.add("hidden"); }

/** Yes / No question in a bottom sheet. Resolves true / false. */
function ask(title, text, yes, danger) {
  return new Promise(resolve => {
    sheet(`<h3>${esc(title)}</h3><p class="hint" style="white-space:pre-line">${esc(text)}</p>
      <button class="btn ${danger ? "danger" : "primary"}" id="ask-yes">${esc(yes || "Yes")}</button>
      <button class="btn" id="ask-no">No</button>`);
    $("#ask-yes").onclick = () => { closeSheet(); resolve(true); };
    $("#ask-no").onclick = () => { closeSheet(); resolve(false); };
  });
}
/** One-line question with a text box. Resolves the text or null. */
function prompt2(title, label, value, type) {
  return new Promise(resolve => {
    sheet(`<h3>${esc(title)}</h3><label>${esc(label)}</label><input id="p2" type="${type || "text"}" value="${esc(value || "")}">
      <button class="btn primary" id="p2-ok">OK</button><button class="btn" id="p2-no">Cancel</button>`);
    $("#p2").focus();
    $("#p2-ok").onclick = () => { const v = $("#p2").value; closeSheet(); resolve(v); };
    $("#p2-no").onclick = () => { closeSheet(); resolve(null); };
  });
}

function dateInput(id, day, min) {
  return `<input type="date" id="${id}" value="${day !== null && day !== undefined ? D.toIso(day) : ""}" ${min !== undefined ? `min="${D.toIso(min)}"` : ""}>`;
}
function readDate(id) { const el = $("#" + id); return el && el.value ? D.fromIso(el.value) : null; }
function options(list, selected) {
  return list.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(selected) ? "selected" : ""}>${esc(l)}</option>`).join("");
}
function kpi(value, label, sub, color, extra) {
  return `<div class="kpi"><div class="n" ${color ? `style="color:var(--${color})"` : ""}>${esc(value)}</div>
    <div class="l">${esc(label)}</div>${sub ? `<div class="s">${esc(sub)}</div>` : ""}${extra || ""}</div>`;
}
function statusOf(a) {
  if (a.status === STATUS_CANCELLED) return ["Cancelled", "Cancelled"];
  if (a.display_status === "Completed") return ["Completed", "Completed"];
  const days = a.start - D.today();
  if (days >= 10) return ["Booked (≥10d)", "Advance"];
  if (days > 0) return ["Booked (<10d)", "Upcoming"];
  return ["Booked (Active)", "Active"];
}
function badge(a) { const [t, c] = statusOf(a); return `<span class="badge b-${c}">${esc(t)}</span>`; }
function bookingCard(a, extra) {
  return `<div class="card tap list-item" data-open="${a.id}">
    <div class="top"><div class="name">${esc(a.candidate_name)}</div>${badge(a)}</div>
    <div class="sub">${esc(a.phone)} · ${esc(a.course)}</div>
    <div class="sub">${esc(a.pc_label)} ${esc(a.ip_address)} · Shift ${a.shift_number} · ${D.display(a.start)} → ${D.display(a.end)}</div>
    ${extra ? `<div class="sub">${extra}</div>` : ""}</div>`;
}
function wireOpen(root) {
  (root || view).querySelectorAll("[data-open]").forEach(el => el.onclick = e => {
    if (e.target.closest("button") && e.target.closest("button") !== el) return;
    nav("booking", { id: Number(el.dataset.open) }, true);
  });
}
async function lookups(force) {
  if (!App.lookups || force) App.lookups = await Rules.lookups();
  return App.lookups;
}

/* ------------------------------------------------------- phone features */
function nativeShare(kind, a, text, subject) {
  const doc = vpnDocument(a.course, a.category_name);
  if (window.Android && Android.share) {
    const r = Android.share(kind, doc, text, V.waNumber(a.phone, App.settings.code), a.gmail || "", subject || "");
    return r === "ok" ? null : r;
  }
  if (kind === "whatsapp") window.open("https://wa.me/" + V.waNumber(a.phone, App.settings.code) + "?text=" + encodeURIComponent(text));
  else window.open("mailto:" + encodeURIComponent(a.gmail) + "?subject=" + encodeURIComponent(subject) + "&body=" + encodeURIComponent(text));
  return null;
}
function openLink(url) { if (window.Android && Android.openUrl) Android.openUrl(url); else window.open(url); }
function copyText(text) {
  if (window.Android && Android.copy) { Android.copy(text); return; }
  if (navigator.clipboard) navigator.clipboard.writeText(text);
}
function shareFile(name, base64, title) {
  if (window.Android && Android.shareFile) {
    const r = Android.shareFile(name, base64, title);
    if (r !== "ok") toast(r, "warning");
    return;
  }
  const a = document.createElement("a");
  a.href = "data:application/octet-stream;base64," + base64; a.download = name; document.body.appendChild(a); a.click(); a.remove();
}
function printHtml(html, job) {
  if (window.Android && Android.printHtml) { Android.printHtml(html, job); return; }
  const w = window.open("", "_blank"); if (!w) return; w.document.write(html); w.document.close(); setTimeout(() => w.print(), 400);
}

async function sendWhatsApp(a) {
  const text = await whatsappText(a, App.settings.company);
  const err = nativeShare("whatsapp", a, text);
  if (err) { toast(err, "warning"); return; }
  Rules.markSent(a.id, "whatsapp_status", "Opened in WhatsApp").catch(() => {});
  toast("WhatsApp opened with the message and the VPN document. Press Send there.");
}
async function sendGmail(a) {
  const m = await emailText(a, App.settings.company);
  const err = nativeShare("gmail", a, m.body, m.subject);
  if (err) { toast(err, "warning"); return; }
  Rules.markSent(a.id, "email_status", "Opened in Gmail").catch(() => {});
  toast("Gmail opened with the email and the VPN document. Press Send there.");
}

/* ------------------------------------------------------------- colours */
const PALETTES = {
  dark: ["Lavender", "#100D1B", "#211A38", "#3A2F5C", "#B69AFF", "#9575E8", "#9DB7FF", "#F5F0FF", "#B8ACD5", "#8A7EB0", "#7B5CE0"],
  light: ["Lavender Dusk", "#1E1835", "#30274F", "#4A3E78", "#C2A8FF", "#A084F0", "#A9C1FF", "#FAF6FF", "#CFC4EA", "#9E92C4", "#8E6CF0"],
  aurora: ["Aurora (teal + violet)", "#0A0E1C", "#152038", "#2A3A5E", "#5EE6D8", "#9B87F5", "#A78BFA", "#EEF6FF", "#A9BCD8", "#7488AA", "#1FA2B8"],
  gold_royal: ["Royal Gold", "#120D14", "#241A28", "#43334A", "#E8C47C", "#C98AA8", "#B89AD8", "#FBF5EC", "#D2C2B4", "#9C8A90", "#8A5A2E"],
  ocean: ["Ocean (sky blue)", "#08111F", "#14243D", "#28426A", "#7CC4FF", "#5ED6E6", "#8FA8FF", "#EEF5FF", "#A8C0DE", "#7690B4", "#1E64C8"],
  emerald: ["Emerald Night", "#08130F", "#13281F", "#284A3B", "#5EE6A8", "#7FD8E0", "#E8D27C", "#EFFBF5", "#A9CFBE", "#75A08E", "#11875A"],
  rose: ["Rose Quartz", "#150C14", "#2A1828", "#4C3048", "#FF9EC4", "#C3A0FF", "#FFB38A", "#FFF2F7", "#DDB8CB", "#A88397", "#B8336E"],
};
const ROTATION = ["dark", "aurora", "gold_royal", "ocean", "emerald", "rose"];
const Look = {
  load() {
    let s = {};
    try { s = JSON.parse(localStorage.getItem("vpn_look") || "{}"); } catch (e) { s = {}; }
    return Object.assign({ mode: "dark", rotate: true, seconds: 10 }, s);
  },
  save(s) { localStorage.setItem("vpn_look", JSON.stringify(s)); },
  apply(mode) {
    const p = PALETTES[mode] || PALETTES.dark, r = document.documentElement.style;
    const [, bg, surf, border, accent, accent2, cyan, text, text2, muted, glow] = p;
    r.setProperty("--bg", bg); r.setProperty("--bg2", surf); r.setProperty("--line", border + "cc");
    r.setProperty("--accent", accent); r.setProperty("--accent2", accent2); r.setProperty("--cyan", cyan);
    r.setProperty("--text", text); r.setProperty("--text2", text2); r.setProperty("--muted", muted); r.setProperty("--glow", glow);
    $("meta[name=theme-color]").setAttribute("content", bg);
    if (window.Android && Android.setBarColor) Android.setBarColor(bg);
  },
  start() {
    const s = this.load();
    this.mode = s.mode;
    this.apply(s.mode);
    clearInterval(this.timer);
    if (s.rotate) this.timer = setInterval(() => {
      if (document.hidden || !$("#sheet").classList.contains("hidden")) return;
      const i = ROTATION.indexOf(this.mode);
      this.mode = ROTATION[(i + 1) % ROTATION.length];
      document.body.classList.add("fade"); this.apply(this.mode);
      setTimeout(() => document.body.classList.remove("fade"), 900);
    }, Math.max(5, Number(s.seconds) || 10) * 1000);
  },
};

/* ------------------------------------------------------------ live clock */
function tickClock() {
  const n = new Date();
  $("#clock-time").textContent = n.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: true });
  $("#clock-date").textContent = n.toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", month: "short" });
}
setInterval(tickClock, 1000); tickClock();

/* ---------------------------------------------- live updates from the PCs */
const LIVE = ["dashboard", "today", "list", "machines", "booking", "monthly", "pcRecords"];
async function checkChanges() {
  if (!DB.cfg || document.hidden || !App.current || !$("#sheet").classList.contains("hidden")) return;
  try {
    const row = await DB.one("SELECT COALESCE(SUM(version), 0) AS v FROM v3_sync_tables");
    setOnline(true);
    if (App.syncVersion !== null && row.v !== App.syncVersion) {
      App.lookups = null;
      const name = App.current.name;
      if (name === "list" && App.listRun) App.listRun();
      else if (LIVE.includes(name)) Screens[name](Object.assign({}, App.current.args, { quiet: true }));
      else if (name === "slots") { toast("List updated: another PC just made a booking.", "warning"); Screens.slots(App.current.args); }
    }
    App.syncVersion = row.v;
  } catch (e) { setOnline(false); }
}
setInterval(checkChanges, 8000);

/* ---------------------------------------------------------------- search */
/** Live hint under a phone box (same words as the PC's search page). */
function phoneHint(text) {
  const phone = V.normalizePhone(text), digits = (phone.match(/\d/g) || []).length;
  if (!text) return ["India: 10 digits · Other countries: + and country code (e.g. +971…)", "muted"];
  if (phone.startsWith("+")) {
    return V.phoneError(phone) === null ? [`✓ International number (${digits} digits). Press Search`, "ok"]
      : [`International number: ${digits} digits typed · needs 8 to 15 after +`, "text2"];
  }
  if (!/^\d*$/.test(phone)) return ["Searching bookings by name, Gmail, course or IP…", "text2"];
  if (digits < 10) return [`${digits} of 10 digits typed · ${10 - digits} more to go`, "text2"];
  if (digits === 10) return ["✓ 10 digits. Press Search", "ok"];
  return ["More than 10 digits: for another country, start with + and the country code", "warn"];
}
function wireHint(input, hintEl) {
  const upd = () => { const [t, c] = phoneHint(input.value); hintEl.textContent = t; hintEl.style.color = `var(--${c})`; };
  input.addEventListener("input", upd); upd();
}
/** The PC's phone search: an open booking opens it, otherwise the new-booking form. */
async function searchPhone(raw, errEl) {
  const phone = V.normalizePhone(raw), err = V.phoneError(phone);
  if (err) { if (errEl) errEl.innerHTML = errBox([err]); else toast(err, "warning"); return false; }
  const active = await guard(() => Rules.activeBooking(phone));
  if (active) { nav("booking", { id: active.id, found: true }, true); return true; }
  const known = await Rules.knownCandidate(phone);
  nav("form", { phone, name: known ? known.name : "", gmail: known ? known.gmail : "" }, true);
  return true;
}
/** Search box on every screen (top bar): phone number → book / open; any text → matching bookings. */
function openSearch() {
  sheet(`<h3>Search</h3>
    <input id="qs" type="search" inputmode="search" autocomplete="off" placeholder="Phone number, name, Gmail, course or IP">
    <div class="hint" id="qs-hint"></div><div id="qs-err"></div>
    <button class="btn primary" id="qs-go">Search phone number</button>
    <div id="qs-res"></div>`);
  const input = $("#qs");
  wireHint(input, $("#qs-hint"));
  setTimeout(() => input.focus(), 50);
  let t, seq = 0;
  const live = async () => {
    const q = input.value.trim(), my = ++seq;
    if (q.length < 2) { $("#qs-res").innerHTML = ""; return; }
    try {
      const rows = await Rules.search({ text: q, limit: 20 });
      if (my !== seq || !$("#qs-res")) return;
      $("#qs-res").innerHTML = `<h3>Matching bookings <span class="count">${rows.length}${rows.length === 20 ? "+" : ""}</span></h3>` +
        (rows.length ? rows.map(a => bookingCard(a)).join("") : `<div class="empty small">No bookings match.</div>`);
      $("#qs-res").querySelectorAll("[data-open]").forEach(el => el.onclick = () => { closeSheet(); nav("booking", { id: Number(el.dataset.open) }, true); });
    } catch (e) { /* offline: the phone search still explains */ }
  };
  input.addEventListener("input", () => { clearTimeout(t); t = setTimeout(live, 300); });
  const go = async () => { const v = input.value; if (await searchPhone(v, $("#qs-err"))) closeSheet(); };
  $("#qs-go").onclick = go;
  input.addEventListener("keydown", e => { if (e.key === "Enter") go(); });
}
$("#search-btn").addEventListener("click", openSearch);

/* ----------------------------------------------------------------- start */
function enterApp() {
  $("#tabs").classList.remove("hidden");
  $("#clock").classList.remove("hidden");
  $("#search-btn").classList.remove("hidden");
  showTab("home");
  if (!localStorage.getItem("vpn_tour_seen")) setTimeout(() => Screens.tour({ first: true }), 300);
}

async function start() {
  Look.start();
  if (!DB.load()) { Screens.setup({}); return; }
  loading("Connecting…");
  try {
    App.settings = await Data.settings();
    setOnline(true);
    if (await Rules.hasUsers()) {
      let saved = null;
      try { saved = JSON.parse(localStorage.getItem("vpn_user") || "null"); } catch (e) { saved = null; }
      if (saved) {
        const row = await DB.one("SELECT username, full_name, role, is_active FROM v3_users WHERE username = ?", [saved.username]);
        if (row && row.is_active) { Rules.user = { username: row.username, full_name: row.full_name, role: row.role }; enterApp(); return; }
      }
      Screens.login();
    } else {
      Rules.user = null;
      enterApp();
    }
  } catch (e) {
    view.innerHTML = `<h2>Cannot connect</h2>${errBox(problem(e))}
      <button class="btn primary" id="retry">Try again</button><button class="btn" id="conn">Change connection</button>`;
    $("#retry").onclick = start;
    $("#conn").onclick = () => Screens.setup({});
  }
}
window.addEventListener("load", start);
