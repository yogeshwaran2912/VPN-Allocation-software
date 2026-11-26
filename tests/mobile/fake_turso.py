"""A small stand-in for the Turso online database (Hrana v2 HTTP pipeline),
backed by a local SQLite file, plus the phone screens as static files.
Used only to test the phone app on this PC.

    python tests/mobile/fake_turso.py <database.db> <port>
"""
import json
import sqlite3
import sys
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WWW = Path(__file__).resolve().parents[2] / "apk" / "app" / "assets" / "www"


def _value(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    if isinstance(v, bytes):
        import base64
        return {"type": "blob", "base64": base64.b64encode(v).decode()}
    return {"type": "text", "value": str(v)}


def _arg(a):
    t = a.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(a["value"])
    if t == "float":
        return float(a["value"])
    return a.get("value")


class Server(ThreadingHTTPServer):
    def __init__(self, addr, db_path):
        super().__init__(addr, Handler)
        self.db_path = db_path
        self.streams = {}
        self.lock = threading.Lock()
        self.requests_seen = 0


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WWW), **kw)

    def log_message(self, *a):
        pass

    def do_POST(self):
        if not self.path.endswith("/v2/pipeline"):
            self.send_error(404)
            return
        if self.headers.get("Authorization") != "Bearer tok":
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"error":"Unauthorized"}')
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        srv = self.server
        srv.requests_seen += 1
        baton = body.get("baton")
        with srv.lock:
            conn = srv.streams.pop(baton, None) if baton else None
        if conn is None:
            conn = sqlite3.connect(srv.db_path, isolation_level=None, check_same_thread=False, timeout=15)
        results, closed = [], False
        for req in body["requests"]:
            if req["type"] == "close":
                closed = True
                results.append({"type": "ok", "response": {"type": "close"}})
                continue
            stmt = req["stmt"]
            try:
                cur = conn.execute(stmt["sql"], [_arg(a) for a in stmt.get("args", [])])
                rows = cur.fetchall() if cur.description else []
                results.append({"type": "ok", "response": {"type": "execute", "result": {
                    "cols": [{"name": d[0], "decltype": None} for d in (cur.description or [])],
                    "rows": [[_value(v) for v in r] for r in rows],
                    "affected_row_count": max(cur.rowcount, 0),
                    "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid else None}}})
            except sqlite3.Error as exc:
                results.append({"type": "error", "error": {"message": str(exc), "code": "SQLITE_ERROR"}})
        new_baton = None
        if closed:
            conn.close()
        else:
            new_baton = uuid.uuid4().hex
            with srv.lock:
                srv.streams[new_baton] = conn
        out = json.dumps({"baton": new_baton, "base_url": None, "results": results}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def serve(db_path, port):
    srv = Server(("127.0.0.1", port), db_path)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    s = serve(sys.argv[1], int(sys.argv[2]))
    print(f"Serving on http://127.0.0.1:{sys.argv[2]}")
    threading.Event().wait()
