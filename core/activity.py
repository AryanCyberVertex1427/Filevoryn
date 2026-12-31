"""Optional local summaries. Only UTC minute and three counts are stored."""
from collections import Counter
from contextlib import closing, contextmanager
import sqlite3
from core import database

KINDS = ("Added", "Changed", "No longer seen")
LIMIT = 200


@contextmanager
def _open(mode):
    path = database.DATA_DIR / "monitor-history.sqlite3"
    if path.is_symlink() or path.is_dir():
        raise ValueError("Invalid history path")
    uri = path.absolute().as_uri() + "?mode=" + mode
    with closing(sqlite3.connect(uri, uri=True, timeout=.2)) as con, con:
        con.execute("PRAGMA trusted_schema=OFF")
        if mode != "ro":
            con.execute("PRAGMA secure_delete=ON")
        con.execute("BEGIN" if mode == "ro" else "BEGIN IMMEDIATE")
        # Check the dedicated history database inside the same transaction.
        objects = con.execute(
            "SELECT type, name FROM sqlite_master LIMIT 2"
        ).fetchall()
        if objects != [("table", "activity")] and not (mode == "rwc" and not objects):
            raise sqlite3.DatabaseError("Unexpected history schema")
        yield con


def record(kinds):
    totals = Counter(kinds)
    if not totals:
        return
    if totals.keys() - set(KINDS):
        raise ValueError("Unsupported event")
    with _open("rwc") as con:
        con.execute("""CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY, minute INTEGER NOT NULL,
            added INTEGER NOT NULL, changed INTEGER NOT NULL, absent INTEGER NOT NULL)""")
        con.execute("INSERT INTO activity(minute,added,changed,absent) "
                    "VALUES (unixepoch()/60,?,?,?)", tuple(totals[k] for k in KINDS))
        con.execute("DELETE FROM activity WHERE id NOT IN "
                    "(SELECT id FROM activity ORDER BY id DESC LIMIT ?)", (LIMIT,))


def summaries():
    if not (database.DATA_DIR / "monitor-history.sqlite3").exists():
        return []
    with _open("ro") as con:
        return con.execute("""SELECT strftime('%Y-%m-%d %H:%M',minute*60,'unixepoch','localtime'),
            CAST(added AS INTEGER),CAST(changed AS INTEGER),CAST(absent AS INTEGER)
            FROM activity ORDER BY id DESC LIMIT ?""", (LIMIT,)).fetchall()


def erase():
    if (database.DATA_DIR / "monitor-history.sqlite3").exists():
        with _open("rw") as con:
            con.execute("DELETE FROM activity")
