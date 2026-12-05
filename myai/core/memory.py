"""Persistent local memory (SQLite, stdlib)."""
import sqlite3, time


class _Conn:
    def __init__(self, p):
        self.con = sqlite3.connect(p)

    def __enter__(self):
        return self.con

    def __exit__(self, et, ev, tb):
        (self.con.commit if et is None else self.con.rollback)()
        self.con.close()


class Memory:
    def __init__(self, path):
        self.path = path
        with self._c() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, ts REAL, role TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, ts REAL, tool TEXT, ok INTEGER, summary TEXT);
            CREATE TABLE IF NOT EXISTS freq(cmd TEXT PRIMARY KEY, n INTEGER);""")

    def _c(self):
        return _Conn(self.path)

    def add_message(self, role, text):
        with self._c() as c:
            c.execute("INSERT INTO messages(ts,role,text) VALUES(?,?,?)", (time.time(), role, text))

    def recent(self, n=50):
        with self._c() as c:
            rows = c.execute("SELECT id,role,text FROM messages ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return rows[::-1]

    def search(self, q, n=20):
        with self._c() as c:
            return c.execute("SELECT id,role,text FROM messages WHERE text LIKE ? ORDER BY id DESC LIMIT ?",
                             ("%" + q + "%", n)).fetchall()

    def delete_message(self, mid):
        with self._c() as c:
            c.execute("DELETE FROM messages WHERE id=?", (mid,))

    def clear_messages(self):
        with self._c() as c:
            c.execute("DELETE FROM messages")

    def set_pref(self, k, v):
        with self._c() as c:
            c.execute("INSERT OR REPLACE INTO prefs VALUES(?,?)", (k, v))

    def get_pref(self, k, default=None):
        with self._c() as c:
            r = c.execute("SELECT v FROM prefs WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    def prefs(self):
        with self._c() as c:
            return c.execute("SELECT k,v FROM prefs ORDER BY k").fetchall()

    def delete_pref(self, k):
        with self._c() as c:
            c.execute("DELETE FROM prefs WHERE k=?", (k,))

    def log_task(self, tool, ok, summary):
        with self._c() as c:
            c.execute("INSERT INTO tasks(ts,tool,ok,summary) VALUES(?,?,?,?)", (time.time(), tool, int(ok), summary[:300]))

    def tasks(self, n=20):
        with self._c() as c:
            return c.execute("SELECT id,tool,ok,summary FROM tasks ORDER BY id DESC LIMIT ?", (n,)).fetchall()

    def bump(self, cmd):
        with self._c() as c:
            c.execute("INSERT INTO freq VALUES(?,1) ON CONFLICT(cmd) DO UPDATE SET n=n+1", (cmd[:200],))

    def top_commands(self, n=5):
        with self._c() as c:
            return c.execute("SELECT cmd,n FROM freq ORDER BY n DESC LIMIT ?", (n,)).fetchall()

    def wipe_all(self):
        with self._c() as c:
            for t in ("messages", "prefs", "tasks", "freq"):
                c.execute("DELETE FROM " + t)
