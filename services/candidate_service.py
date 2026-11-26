"""Candidate records. A candidate is reused when name, phone and Gmail ID all
match an existing record, so repeat allocations do not duplicate details."""


def get_or_create_candidate(conn, name, phone, gmail, timestamp):
    row = conn.execute(
        """
        SELECT id FROM candidates
        WHERE name = ? COLLATE NOCASE AND phone = ? AND gmail = ? COLLATE NOCASE
        ORDER BY id LIMIT 1
        """,
        (name, phone, gmail),
    ).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO candidates (name, phone, gmail, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (name, phone, gmail, timestamp, timestamp),
    )
    return cur.lastrowid


def list_candidates(db, text=None):
    sql = "SELECT * FROM candidates"
    params = []
    if text:
        like = f"%{text.strip()}%"
        sql += " WHERE name LIKE ? OR phone LIKE ? OR gmail LIKE ?"
        params = [like, like, like]
    sql += " ORDER BY name COLLATE NOCASE"
    with db.read() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
