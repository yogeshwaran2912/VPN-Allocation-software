/* Shared online database (Turso / libSQL) over its HTTP API ("Hrana v2 pipeline").
   Same database as the PC software (database/shared.py). On the phone the
   requests go through the Android app (no browser limits); in the PC preview
   they use fetch(). */
"use strict";

const Native = window.Android || null;
const _pending = {};
let _seq = 0;

window.__nativeDone = function (id, status, b64) {
  const p = _pending[id];
  if (!p) return;
  delete _pending[id];
  let text = "";
  try { text = b64 ? decodeURIComponent(escape(atob(b64))) : ""; } catch (e) { text = ""; }
  if (status === 0) p.reject(new Error(text || "No internet connection"));
  else p.resolve({ status: status, text: text });
};

function httpPost(url, token, body) {
  if (Native && Native.httpPost) {
    return new Promise((resolve, reject) => {
      const id = "r" + (++_seq);
      _pending[id] = { resolve, reject };
      Native.httpPost(id, url, token || "", body);
    });
  }
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  return fetch(url, { method: "POST", headers, body })
    .then(r => r.text().then(text => ({ status: r.status, text })))
    .catch(() => { throw new Error("No internet connection"); });
}

class DbError extends Error {}

function friendly(status, text) {
  if (status === 401 || status === 403) return "The online database refused the token. Check the link and token in More → Connection.";
  if (status === 404) return "Database not found. Check the database link in More → Connection.";
  return "Online database problem (" + status + "): " + (text || "").slice(0, 160);
}

function encodeArg(v) {
  if (v === null || v === undefined) return { type: "null" };
  if (typeof v === "boolean") return { type: "integer", value: v ? "1" : "0" };
  if (typeof v === "number") {
    return Number.isInteger(v) ? { type: "integer", value: String(v) } : { type: "float", value: v };
  }
  return { type: "text", value: String(v) };
}

function decodeVal(v) {
  if (!v || v.type === "null") return null;
  if (v.type === "integer") return Number(v.value);
  if (v.type === "float") return Number(v.value);
  if (v.type === "blob") return v.base64;
  return v.value;
}

function toResult(res) {
  const cols = (res.cols || []).map(c => c.name);
  const rows = (res.rows || []).map(r => {
    const o = {};
    r.forEach((v, i) => { o[cols[i]] = decodeVal(v); });
    return o;
  });
  return { rows, lastId: res.last_insert_rowid != null ? Number(res.last_insert_rowid) : null,
           changes: res.affected_row_count || 0 };
}

const DB = {
  cfg: null,

  load() {
    try { this.cfg = JSON.parse(localStorage.getItem("vpn_db") || "null"); } catch (e) { this.cfg = null; }
    return this.cfg;
  },
  save(url, token) {
    this.cfg = { url: url.trim(), token: token.trim() };
    localStorage.setItem("vpn_db", JSON.stringify(this.cfg));
  },
  clear() { localStorage.removeItem("vpn_db"); this.cfg = null; },

  base(override) {
    if (override) return override.replace(/\/+$/, "");
    let u = (this.cfg && this.cfg.url || "").trim();
    u = u.replace(/^libsql:\/\//i, "https://").replace(/^wss?:\/\//i, "https://");
    if (!/^https?:\/\//i.test(u)) u = "https://" + u;
    return u.replace(/\/+$/, "");
  },

  async pipeline(requests, baton, baseUrl) {
    const body = JSON.stringify({ baton: baton || null, requests });
    const r = await httpPost(this.base(baseUrl) + "/v2/pipeline", this.cfg && this.cfg.token, body);
    if (r.status < 200 || r.status >= 300) throw new DbError(friendly(r.status, r.text));
    let data;
    try { data = JSON.parse(r.text); } catch (e) { throw new DbError("Unexpected reply from the online database."); }
    return data;
  },

  stmt(sql, args) {
    return { type: "execute", stmt: { sql, args: (args || []).map(encodeArg), want_rows: true } };
  },

  check(result) {
    if (result.type === "error") {
      const msg = (result.error && result.error.message) || "Database error";
      throw new DbError(msg);
    }
    return toResult(result.response.result);
  },

  async query(sql, args) {
    const data = await this.pipeline([this.stmt(sql, args), { type: "close" }]);
    return this.check(data.results[0]).rows;
  },

  async one(sql, args) {
    const rows = await this.query(sql, args);
    return rows.length ? rows[0] : null;
  },

  /** Several reads in one trip: [[sql, args], ...] -> [rows, rows, ...] */
  async many(list) {
    const data = await this.pipeline(list.map(([s, a]) => this.stmt(s, a)).concat([{ type: "close" }]));
    return list.map((_, i) => this.check(data.results[i]).rows);
  },

  /** Interactive transaction: same rules as the PC (BEGIN IMMEDIATE ... COMMIT). */
  async transaction(work) {
    const tx = new Tx(this);
    await tx.execute("BEGIN IMMEDIATE");
    try {
      const out = await work(tx);
      for (const table of Array.from(tx.touched).sort()) {
        await tx.execute("INSERT INTO v3_sync_tables (name, version) VALUES (?, 1) " +
                         "ON CONFLICT(name) DO UPDATE SET version = version + 1", [table]);
      }
      await tx.finish("COMMIT");
      return out;
    } catch (e) {
      try { await tx.finish("ROLLBACK"); } catch (e2) { /* stream already gone */ }
      throw e;
    }
  },
};

const WRITE_RE = /^\s*(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+["`\[]?(\w+)/i;

class Tx {
  constructor(db) { this.db = db; this.baton = null; this.baseUrl = null; this.touched = new Set(); }
  async execute(sql, args) {
    const data = await this.db.pipeline([this.db.stmt(sql, args)], this.baton, this.baseUrl);
    this.baton = data.baton;
    if (data.base_url) this.baseUrl = data.base_url;
    const res = this.db.check(data.results[0]);
    const m = WRITE_RE.exec(sql);
    if (m && m[1].toLowerCase() !== "v3_sync_tables") this.touched.add(m[1]);
    return res;
  }
  async rows(sql, args) { return (await this.execute(sql, args)).rows; }
  async one(sql, args) { const r = await this.rows(sql, args); return r.length ? r[0] : null; }
  async finish(sql) {
    const data = await this.db.pipeline([this.db.stmt(sql), { type: "close" }], this.baton, this.baseUrl);
    this.baton = null;
    this.db.check(data.results[0]);
  }
}

/* ------------------------------------------------------------- crypto */
const enc = new TextEncoder();

function hex(buf) { return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, "0")).join(""); }
function fromHex(h) { const a = new Uint8Array(h.length / 2); for (let i = 0; i < a.length; i++) a[i] = parseInt(h.substr(i * 2, 2), 16); return a; }

const Crypto = {
  /** Same as user_service._hash: PBKDF2-SHA256, 200 000 rounds, hex. */
  async passwordHash(password, saltHex, iterations) {
    if (Native && Native.pbkdf2) return Native.pbkdf2(password, saltHex, iterations);
    const key = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
    const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: fromHex(saltHex), iterations }, key, 256);
    return hex(bits);
  },
  randomHex(bytes) {
    const a = new Uint8Array(bytes);
    crypto.getRandomValues(a);
    return hex(a);
  },
  /** Locks a machine password the same way as secret_store.shared_encrypt ("shk1:"). */
  async lock(text, secret) {
    if (!text) return "";
    if (Native && Native.sharedEncrypt) return Native.sharedEncrypt(text, secret);
    const data = enc.encode(text), nonce = new Uint8Array(16);
    crypto.getRandomValues(nonce);
    const master = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode("vpn-allocation-shared:" + secret)));
    const hmac = async (key, d) => {
      const k = await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
      return new Uint8Array(await crypto.subtle.sign("HMAC", k, d));
    };
    const encKey = await hmac(master, enc.encode("enc")), macKey = await hmac(master, enc.encode("mac"));
    const ct = new Uint8Array(data.length);
    for (let block = 0, pos = 0; pos < data.length; block++) {
      const ctr = new Uint8Array(20); ctr.set(nonce);
      new DataView(ctr.buffer).setUint32(16, block);
      const ks = await hmac(encKey, ctr);
      for (let i = 0; i < 32 && pos < data.length; i++, pos++) ct[pos] = data[pos] ^ ks[i];
    }
    const joined = new Uint8Array(16 + ct.length); joined.set(nonce); joined.set(ct, 16);
    const tag = (await hmac(macKey, joined)).slice(0, 16);
    const out = new Uint8Array(joined.length + 16); out.set(joined); out.set(tag, joined.length);
    let bin = ""; out.forEach(b => { bin += String.fromCharCode(b); });
    return "shk1:" + btoa(bin);
  },
  /** SHA-1 hex (record fingerprints of imported Excel rows, same as the PC). */
  sha1(str) {
    const msg = enc.encode(str);
    const ml = msg.length, words = new Uint32Array((((ml + 8) >> 6) + 1) * 16);
    for (let i = 0; i < ml; i++) words[i >> 2] |= msg[i] << (24 - (i % 4) * 8);
    words[ml >> 2] |= 0x80 << (24 - (ml % 4) * 8);
    words[words.length - 1] = ml * 8;
    let h0 = 0x67452301, h1 = 0xEFCDAB89, h2 = 0x98BADCFE, h3 = 0x10325476, h4 = 0xC3D2E1F0;
    const w = new Uint32Array(80), rol = (x, n) => (x << n) | (x >>> (32 - n));
    for (let blk = 0; blk < words.length; blk += 16) {
      for (let t = 0; t < 16; t++) w[t] = words[blk + t];
      for (let t = 16; t < 80; t++) w[t] = rol(w[t - 3] ^ w[t - 8] ^ w[t - 14] ^ w[t - 16], 1);
      let a = h0, b = h1, c = h2, d = h3, e = h4;
      for (let t = 0; t < 80; t++) {
        const f = t < 20 ? (b & c) | (~b & d) : t < 40 ? b ^ c ^ d : t < 60 ? (b & c) | (b & d) | (c & d) : b ^ c ^ d;
        const k = t < 20 ? 0x5A827999 : t < 40 ? 0x6ED9EBA1 : t < 60 ? 0x8F1BBCDC : 0xCA62C1D6;
        const tmp = (rol(a, 5) + f + e + k + w[t]) >>> 0;
        e = d; d = c; c = rol(b, 30) >>> 0; b = a; a = tmp;
      }
      h0 = (h0 + a) >>> 0; h1 = (h1 + b) >>> 0; h2 = (h2 + c) >>> 0; h3 = (h3 + d) >>> 0; h4 = (h4 + e) >>> 0;
    }
    return [h0, h1, h2, h3, h4].map(x => x.toString(16).padStart(8, "0")).join("");
  },
  /** Opens machine passwords saved as "shk1:" by services/secret_store.py. */
  async unlock(stored, secret) {
    if (!stored || stored.indexOf("shk1:") !== 0) return "";
    if (Native && Native.sharedDecrypt) return Native.sharedDecrypt(stored, secret);
    try {
      const raw = Uint8Array.from(atob(stored.slice(5)), c => c.charCodeAt(0));
      const nonce = raw.slice(0, 16), ct = raw.slice(16, raw.length - 16), tag = raw.slice(raw.length - 16);
      const master = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode("vpn-allocation-shared:" + secret)));
      const hmac = async (key, data) => {
        const k = await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
        return new Uint8Array(await crypto.subtle.sign("HMAC", k, data));
      };
      const encKey = await hmac(master, enc.encode("enc")), macKey = await hmac(master, enc.encode("mac"));
      const joined = new Uint8Array(nonce.length + ct.length); joined.set(nonce); joined.set(ct, nonce.length);
      const want = (await hmac(macKey, joined)).slice(0, 16);
      if (hex(want) !== hex(tag)) return "";
      const out = new Uint8Array(ct.length);
      for (let block = 0, pos = 0; pos < ct.length; block++) {
        const ctr = new Uint8Array(nonce.length + 4); ctr.set(nonce);
        new DataView(ctr.buffer).setUint32(nonce.length, block);
        const ks = await hmac(encKey, ctr);
        for (let i = 0; i < 32 && pos < ct.length; i++, pos++) out[pos] = ct[pos] ^ ks[i];
      }
      return new TextDecoder().decode(out);
    } catch (e) { return ""; }
  },
};
