/* Tiny Excel (.xlsx) writer and reader, so the phone can export reports and
   import "Candidate Details" sheets like the PC (no extra libraries). */
"use strict";

/* ------------------------------------------------------------------ zip */
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
function crc32(bytes) { let c = 0xFFFFFFFF; for (let i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }

function zipStore(files) {          // files: [[name, string]] -> Uint8Array (no compression)
  const te = new TextEncoder(), parts = [], central = [];
  let offset = 0;
  for (const [name, text] of files) {
    const nameB = te.encode(name), data = te.encode(text), crc = crc32(data);
    const h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(8, 0, true);
    h.setUint32(14, crc, true); h.setUint32(18, data.length, true); h.setUint32(22, data.length, true);
    h.setUint16(26, nameB.length, true);
    parts.push(new Uint8Array(h.buffer), nameB, data);
    const c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true);
    c.setUint32(16, crc, true); c.setUint32(20, data.length, true); c.setUint32(24, data.length, true);
    c.setUint16(28, nameB.length, true); c.setUint32(42, offset, true);
    central.push(new Uint8Array(c.buffer), nameB);
    offset += 30 + nameB.length + data.length;
  }
  const cdSize = central.reduce((n, p) => n + p.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
  end.setUint32(12, cdSize, true); end.setUint32(16, offset, true);
  const all = parts.concat(central, [new Uint8Array(end.buffer)]);
  const out = new Uint8Array(all.reduce((n, p) => n + p.length, 0));
  let pos = 0; all.forEach(p => { out.set(p, pos); pos += p.length; });
  return out;
}

async function unzip(buf) {           // -> {name: Uint8Array}
  const v = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65557); i--) if (v.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  if (eocd < 0) throw new Error("This is not an Excel (.xlsx) file.");
  const count = v.getUint16(eocd + 10, true);
  let p = v.getUint32(eocd + 16, true);
  const out = {}, td = new TextDecoder();
  for (let i = 0; i < count; i++) {
    const method = v.getUint16(p + 10, true), csize = v.getUint32(p + 20, true);
    const nlen = v.getUint16(p + 28, true), elen = v.getUint16(p + 30, true), clen = v.getUint16(p + 32, true);
    const local = v.getUint32(p + 42, true), name = td.decode(buf.subarray(p + 46, p + 46 + nlen));
    const lstart = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
    const raw = buf.subarray(lstart, lstart + csize);
    if (method === 0) out[name] = raw;
    else if (method === 8) {
      const ds = new DecompressionStream("deflate-raw");
      out[name] = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(ds)).arrayBuffer());
    }
    p += 46 + nlen + elen + clen;
  }
  return out;
}

/* --------------------------------------------------------------- writer */
const xesc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
  .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "");
function colName(i) { let s = ""; i++; while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; }

/** sheets: [{name, rows: [[value...]], header: true, widths: [n...]}]; a value may be
 *  a number, a string, {date: dayNumber} or {bold: text}. Returns base64. */
function makeXlsx(sheets) {
  const sheetXml = sheets.map(sh => {
    const rows = sh.rows.map((r, ri) => `<row r="${ri + 1}">` + r.map((v, ci) => {
      const ref = colName(ci) + (ri + 1);
      const head = sh.header && ri === 0;
      if (v === null || v === undefined || v === "") return "";
      if (typeof v === "object" && v.date !== undefined) return `<c r="${ref}" s="3"><v>${v.date + 25569}</v></c>`;
      if (typeof v === "object" && v.bold !== undefined) return `<c r="${ref}" s="2" t="inlineStr"><is><t>${xesc(v.bold)}</t></is></c>`;
      if (typeof v === "number") return `<c r="${ref}"${head ? ' s="1"' : ""}><v>${v}</v></c>`;
      return `<c r="${ref}"${head ? ' s="1"' : ' s="4"'} t="inlineStr"><is><t xml:space="preserve">${xesc(v)}</t></is></c>`;
    }).join("") + "</row>").join("");
    const cols = sh.widths ? "<cols>" + sh.widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("") + "</cols>" : "";
    const freeze = sh.header ? '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>' : "";
    return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">${freeze}${cols}<sheetData>${rows}</sheetData></worksheet>`;
  });
  const files = [
    ["[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>' +
      '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>' +
      '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' +
      sheets.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("") + "</Types>"],
    ["_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'],
    ["xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" ' +
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' +
      sheets.map((s, i) => `<sheet name="${xesc(s.name.slice(0, 31))}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("") + "</sheets></workbook>"],
    ["xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      sheets.map((_, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join("") +
      `<Relationship Id="rId${sheets.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],
    ["xl/styles.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' +
      '<numFmts count="1"><numFmt numFmtId="164" formatCode="dd\\-mmm\\-yyyy"/></numFmts>' +
      '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>' +
      '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1E63D6"/></patternFill></fill></fills>' +
      '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>' +
      '<cellXfs count="5"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf fontId="2" applyFont="1"/><xf numFmtId="164" applyNumberFormat="1"/><xf numFmtId="49" applyNumberFormat="1"/></cellXfs></styleSheet>'],
  ].concat(sheetXml.map((x, i) => [`xl/worksheets/sheet${i + 1}.xml`, x]));
  const bytes = zipStore(files);
  let bin = ""; for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
  return btoa(bin);
}

/* --------------------------------------------------------------- reader */
const XML = s => new DOMParser().parseFromString(s, "application/xml");
const tdec = b => new TextDecoder().decode(b);
const BUILTIN_DATE = new Set([14, 15, 16, 17, 22, 27, 30, 36, 45, 46, 47, 50, 57]);
const BUILTIN_TIME = new Set([18, 19, 20, 21, 45, 46, 47]);

/** -> [{name, rows: [[value...]]}]; dates come as {date: day, time: minutes|null}. */
async function readXlsx(arrayBuffer) {
  const files = await unzip(new Uint8Array(arrayBuffer));
  const wb = XML(tdec(files["xl/workbook.xml"]));
  const rels = XML(tdec(files["xl/_rels/workbook.xml.rels"]));
  const target = {};
  Array.from(rels.getElementsByTagName("Relationship")).forEach(r => { target[r.getAttribute("Id")] = r.getAttribute("Target"); });
  const shared = files["xl/sharedStrings.xml"]
    ? Array.from(XML(tdec(files["xl/sharedStrings.xml"])).getElementsByTagName("si")).map(si =>
        Array.from(si.getElementsByTagName("t")).map(t => t.textContent).join("")) : [];
  const dateStyle = [], timeStyle = [];
  if (files["xl/styles.xml"]) {
    const st = XML(tdec(files["xl/styles.xml"]));
    const custom = {};
    Array.from(st.getElementsByTagName("numFmt")).forEach(n => { custom[n.getAttribute("numFmtId")] = n.getAttribute("formatCode") || ""; });
    const xfs = st.getElementsByTagName("cellXfs")[0];
    if (xfs) Array.from(xfs.getElementsByTagName("xf")).forEach((xf, i) => {
      const id = Number(xf.getAttribute("numFmtId") || 0), code = (custom[id] || "").replace(/"[^"]*"|\[[^\]]*\]/g, "").toLowerCase();
      dateStyle[i] = BUILTIN_DATE.has(id) || /[dy]/.test(code) || (/m/.test(code) && !/h/.test(code) && /[dy]/.test(code));
      timeStyle[i] = BUILTIN_TIME.has(id) || /h|ss/.test(code);
      if (!dateStyle[i] && id >= 164 && /[dmy]/.test(code) && !/h/.test(code)) dateStyle[i] = true;
    });
  }
  const sheets = [];
  for (const s of Array.from(wb.getElementsByTagName("sheet"))) {
    const rid = s.getAttribute("r:id") || s.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships", "id");
    let path = target[rid] || "";
    path = path.startsWith("/") ? path.slice(1) : "xl/" + path.replace(/^\.\//, "");
    if (!files[path]) continue;
    const doc = XML(tdec(files[path]));
    const rows = [];
    Array.from(doc.getElementsByTagName("row")).forEach(row => {
      const ri = Number(row.getAttribute("r")) - 1, cells = [];
      Array.from(row.getElementsByTagName("c")).forEach(c => {
        const ref = c.getAttribute("r") || "";
        const col = ref.replace(/\d+/g, "").split("").reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0) - 1;
        const t = c.getAttribute("t"), style = Number(c.getAttribute("s") || 0);
        const vEl = c.getElementsByTagName("v")[0];
        let val = null;
        if (t === "s") val = shared[Number(vEl ? vEl.textContent : 0)];
        else if (t === "inlineStr") val = Array.from(c.getElementsByTagName("t")).map(x => x.textContent).join("");
        else if (t === "str" || t === "e") val = vEl ? vEl.textContent : null;
        else if (t === "b") val = vEl ? vEl.textContent === "1" : null;
        else if (vEl) {
          const num = Number(vEl.textContent);
          if (dateStyle[style] || timeStyle[style]) {
            const day = Math.floor(num), mins = Math.round((num - day) * 1440);
            val = day === 0 && timeStyle[style] ? { time: mins } : { date: day - 25569, time: mins || null };
          } else val = num;
        }
        cells[col] = val;
      });
      rows[ri] = cells;
    });
    sheets.push({ name: s.getAttribute("name"), rows });
  }
  return sheets;
}

/* ------------------------------------- Candidate Details import (PC rules) */
const IMPORT_FIELDS = ["foundation_name", "course", "timing", "starting_date", "ending_date", "phone", "gmail"];
const HEADER_ALIASES = {
  foundation_name: ["foundation name", "foundation", "candidate name", "student name", "name"],
  course: ["course", "course name"],
  timing: ["timing", "timings", "time", "shift", "batch timing"],
  starting_date: ["starting date", "start date", "starting"],
  ending_date: ["exam/ending date", "exam/end date", "exam date", "ending date", "end date", "exam"],
  phone: ["phone number", "phone", "phone no", "mobile number", "mobile", "mobile no", "contact number", "contact"],
  gmail: ["gmail id", "gmail", "email", "email id", "mail id", "e-mail"],
};
const FIELD_LABELS = { foundation_name: "Foundation Name", course: "Course", timing: "Timing", starting_date: "Starting Date",
                       ending_date: "Exam / Ending Date", phone: "Phone number", gmail: "Gmail ID" };
const REQUIRED_FIELDS = ["foundation_name", "course", "timing", "starting_date", "ending_date", "phone"];

function normHeader(v) {
  return String(v == null ? "" : v).toLowerCase().replace(/\n/g, " ").replace(/\s*\/\s*/g, "/").replace(/\s+/g, " ").trim()
    .replace(/[.:]+$/, "").trim();
}
function cleanText(v) {
  if (v == null) return "";
  if (typeof v === "object" && v.date !== undefined) {
    const d = D.toIso(v.date);
    return v.time ? `${d} ${String(Math.floor(v.time / 60)).padStart(2, "0")}:${String(v.time % 60).padStart(2, "0")}` : d;
  }
  if (typeof v === "object" && v.time !== undefined) return D.time12(`${Math.floor(v.time / 60)}:${v.time % 60}`);
  if (typeof v === "number" && Number.isInteger(v)) return String(v);
  if (typeof v === "boolean") return v ? "True" : "False";
  return String(v).trim();
}
function parseDateText(v) {
  if (v && typeof v === "object" && v.date !== undefined) return D.toIso(v.date);
  const t = cleanText(v);
  const mon = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
  let m, y, mo, d;
  if ((m = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})$/.exec(t))) { d = +m[1]; mo = +m[2]; y = +m[3]; if (m[3].length === 2) y += y < 69 ? 2000 : 1900; }
  else if ((m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(t))) { y = +m[1]; mo = +m[2]; d = +m[3]; }
  else if ((m = /^(\d{1,2})[- ]([A-Za-z]+)[- ](\d{4})$/.exec(t))) {
    const k = m[2].toLowerCase(); mo = mon[k.slice(0, 3)];
    if (!mo || (k.length > 3 && !["january", "february", "march", "april", "may", "june", "july", "august", "september",
        "october", "november", "december"].includes(k))) return null;
    d = +m[1]; y = +m[3];
  } else return null;
  const day = Math.floor(Date.UTC(y, mo - 1, d) / 864e5);
  const back = new Date(day * 864e5);
  if (back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d) return null;
  return D.toIso(day);
}

/** import_export_service.read_candidate_details */
function readCandidateDetails(sheets) {
  let ws = sheets.find(s => normHeader(s.name) === "candidate details") ||
           sheets.find(s => { const t = normHeader(s.name); return t.includes("candidate") && t.includes("detail"); });
  if (!ws) throw new UserError(["No 'Candidate Details' worksheet was found. Sheets in this workbook: " + sheets.map(s => s.name).join(", ")]);
  const lookup = {};
  Object.entries(HEADER_ALIASES).forEach(([f, list]) => list.forEach(a => { lookup[a] = f; }));
  let headerRow = -1, mapping = null;
  for (let r = 0; r < Math.min(30, ws.rows.length); r++) {
    const m = {};
    (ws.rows[r] || []).forEach((v, c) => { const f = lookup[normHeader(v)]; if (f && !(f in m)) m[f] = c; });
    if (Object.keys(m).length >= 3) { headerRow = r; mapping = m; break; }
  }
  if (!mapping) throw new UserError(["Could not find the header row (expected columns such as Foundation Name, Course, Timing, Starting Date, Exam / Ending Date, Phone number)."]);
  const records = [];
  for (let r = headerRow + 1; r < ws.rows.length; r++) {
    const row = ws.rows[r] || [];
    const raw = {}; Object.entries(mapping).forEach(([f, c]) => { raw[f] = row[c]; });
    if (Object.values(raw).every(v => cleanText(v) === "")) continue;
    const rec = {}; IMPORT_FIELDS.forEach(f => { rec[f] = cleanText(raw[f]); });
    rec.source_row = r + 1;
    rec.starting_date_iso = parseDateText(raw.starting_date);
    rec.ending_date_iso = parseDateText(raw.ending_date);
    rec.missing_fields = REQUIRED_FIELDS.filter(f => !rec[f]).map(f => FIELD_LABELS[f]).join(", ");
    records.push(rec);
  }
  return { sheet: ws.name, headerRow: headerRow + 1, mapping, records };
}
