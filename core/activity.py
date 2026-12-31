"""Optional local summaries. Only UTC minute and three counts are stored."""
from collections import Counter
from contextlib import closing
import sqlite3
from core import database

KINDS = ("Added", "Changed", "No longer seen")
LIMIT = 200


def _open(mode):
    path = database.DATA_DIR / "monitor-history.sqlite3"
    if path.is_symlink() or path.is_dir():
        raise ValueError("Invalid history path")
    return sqlite3.connect(path.absolute().as_uri() + "?mode=" + mode, uri=True, timeout=.2)


def record(kinds):
    totals = Counter(kinds)
    if not totals:
        return
    if totals.keys() - set(KINDS):
        raise ValueError("Unsupported event")
    with closing(_open("rwc")) as con, con:
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("BEGIN IMMEDIATE")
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
    with closing(_open("ro")) as con:
        con.execute("PRAGMA trusted_schema=OFF")
        return con.execute("""SELECT strftime('%Y-%m-%d %H:%M',minute*60,'unixepoch','localtime'),
            CAST(added AS INTEGER),CAST(changed AS INTEGER),CAST(absent AS INTEGER)
            FROM activity ORDER BY id DESC LIMIT ?""", (LIMIT,)).fetchall()


def erase():
    if (database.DATA_DIR / "monitor-history.sqlite3").exists():
        with closing(_open("rw")) as con, con:
            con.execute("PRAGMA trusted_schema=OFF")
            con.execute("PRAGMA secure_delete=ON")
            con.execute("DELETE FROM activity")
