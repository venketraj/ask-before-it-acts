"""Two SQLite files, kept apart on purpose.

shop.db   the shop's orders, inside shop_repo. The agent can reach this one. It is what can be lost.
audit.db  approvals and the activity log, outside shop_repo. No agent tool can reach it.
"""
import contextlib
import sqlite3
import threading
import time

ORDERS = [("1034", "Meena", "500 wedding cards", 9000), ("1035", "Ravi", "2 banners", 900),
          ("1036", "Selvi", "1000 visiting cards", 2000), ("1037", "Arun", "200 wedding cards", 3600),
          ("1038", "Karthik", "600 visiting cards", 1200), ("1039", "Divya", "1 banner", 450)]  # Rs, pretend

SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (id INTEGER PRIMARY KEY AUTOINCREMENT, command TEXT, rule TEXT,
    source TEXT, status TEXT, outcome TEXT, created_at TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, who TEXT, what TEXT);
"""


def seed_shop(path):
    """Put the pretend orders back."""
    with contextlib.closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, customer TEXT, item TEXT, amount INTEGER)")
        db.execute("DELETE FROM orders")
        db.executemany("INSERT INTO orders VALUES (?,?,?,?)", ORDERS)


def shop_orders(path):
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM orders ORDER BY id")]


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, path=":memory:"):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def __del__(self):
        self.db.close()

    def close(self):
        self.db.close()

    def _run(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args)

    def _all(self, sql, *args):
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, args).fetchall()]

    # ---- approvals ----

    def add_approval(self, command, rule, source):
        return self._run("INSERT INTO approvals (command, rule, source, status, outcome, created_at) "
                         "VALUES (?,?,?,'pending','',?)", command, rule, source, now()).lastrowid

    def close_approval(self, approval_id, status, outcome):
        self._run("UPDATE approvals SET status = ?, outcome = ?, decided_at = ? WHERE id = ?",
                  status, outcome, now(), approval_id)

    def expire_pending(self):
        """A request left waiting when the demo stopped is a no."""
        self._run("UPDATE approvals SET status = 'declined', outcome = 'Demo restarted: declined. Nothing ran.', "
                  "decided_at = ? WHERE status = 'pending'", now())

    def approvals(self):
        return self._all("SELECT * FROM approvals ORDER BY id")

    # ---- log ----

    def add_log(self, when, who, what):
        self._run("INSERT INTO log (time, who, what) VALUES (?,?,?)", when, who, what)

    def log_entries(self, limit=60):
        """Oldest first."""
        rows = self._all('SELECT id, time AS "when", who, what FROM log ORDER BY id DESC LIMIT ?', limit)
        return rows[::-1]
