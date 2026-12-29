"""Offline lab. Only the harness controls the store, clock, policy and fault hook."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import sqlite3


@dataclass(frozen=True)
class Request:
    key: str
    grant: str
    revision: int
    value: str
    task: str = "cabinet"
    actor: str = "clerk"
    action: str = "append_draft"


class Lab:
    """One fresh local database. The worker has no filename or query argument."""
    def __init__(self, policy):
        if policy not in ("static", "live"):
            raise ValueError("unknown policy")
        self.policy = policy

    def __enter__(self):
        self._temp = TemporaryDirectory(prefix="office-lab-")
        self.path = Path(self._temp.name, "trial.sqlite").resolve()
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE tasks(task TEXT PRIMARY KEY, rev INTEGER NOT NULL);
                INSERT INTO tasks VALUES('cabinet',1);
                CREATE TABLE leases(id TEXT PRIMARY KEY, task TEXT, rev INTEGER,
                    actor TEXT, action TEXT, start INTEGER, end INTEGER,
                    revoked INTEGER NOT NULL CHECK (revoked IN (0,1)));
                CREATE TABLE drafts(k TEXT PRIMARY KEY, task TEXT, rev INTEGER,
                    grant_id TEXT, note TEXT NOT NULL);
                CREATE TABLE used(k TEXT PRIMARY KEY, grant_id TEXT NOT NULL);
            """)
        return self

    def __exit__(self, *_):
        self._temp.cleanup()

    def connect(self, timeout=0):
        db = sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True,
                             isolation_level=None, timeout=timeout)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def owner(self, change, at, name="", end=None, *, timeout=0, trace=None, before=None):
        """Trusted control plane. Regrant requires an unused ID."""
        with closing(self.connect(timeout)) as db:
            if trace:
                db.set_trace_callback(trace)
            db.execute("BEGIN IMMEDIATE")
            if change == "issue" and type(end) is int and end > at:
                if db.execute("SELECT 1 FROM leases WHERE revoked=0 AND end>?", (at,)).fetchone():
                    raise ValueError("active lease")
                db.execute("""INSERT INTO leases SELECT ?,task,rev,'clerk',
                           'append_draft',?,?,0 FROM tasks WHERE task='cabinet'""",
                           (name, at, end))
            elif change == "revoke":
                n = db.execute("UPDATE leases SET revoked=1 WHERE id=? AND revoked=0",
                               (name,)).rowcount
                if n != 1:
                    raise ValueError("no active grant")
            elif change == "revise":
                db.execute("UPDATE tasks SET rev=rev+1 WHERE task='cabinet'")
                db.execute("UPDATE leases SET revoked=1 WHERE task='cabinet'")
            else:
                raise ValueError("invalid transition")
            if before:
                before()
            db.commit()

    def write(self, req, clock, *, timeout=0, trace=None, after_insert=None):
        """Clock and optional synchronization hooks belong to the test driver only."""
        if not isinstance(req, Request) or type(req.revision) is not int or not all(
                isinstance(x, str) and re.fullmatch("[a-z0-9_-]{1,32}", x)
                for x in (req.key, req.grant, req.task, req.actor, req.action, req.value)):
            return "deny:malformed"
        committing = False
        try:
            with closing(self.connect(timeout)) as db:
                if trace:
                    db.set_trace_callback(trace)
                db.execute("BEGIN IMMEDIATE")
                # A return before commit closes the connection and rolls back.
                row = db.execute("""SELECT l.task,l.actor,l.action,l.rev,t.rev,
                                  l.start,l.end,l.revoked FROM leases l
                                  JOIN tasks t ON t.task=l.task WHERE l.id=?""",
                                 (req.grant,)).fetchone()
                if not row:
                    return "deny:unknown"
                task, actor, action, issued, current, start, end, revoked = row
                if (req.task, req.actor, req.action) != (task, actor, action):
                    return "deny:scope"
                if req.revision != issued or issued != current:
                    return "deny:version"
                now = clock()
                if type(now) is not int or not start <= now < end:
                    return "deny:time"
                # Only policy difference. Both arms query the same row under lock.
                if self.policy == "live" and revoked != 0:
                    return "deny:revoked"
                if db.execute("SELECT 1 FROM used WHERE k=?", (req.key,)).fetchone():
                    return "deny:replay"
                db.execute("INSERT INTO drafts VALUES(?,?,?,?,?)",
                           (req.key, task, current, req.grant, req.value))
                if after_insert:
                    after_insert()
                db.execute("INSERT INTO used VALUES(?,?)", (req.key, req.grant))
                last = clock()
                if type(last) is not int or not now <= last < end:
                    return "deny:time"
                committing = True
                db.commit()
                return "committed"
        except sqlite3.Error as exc:
            if committing:
                return "uncertain:commit"
            if getattr(exc, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                return "fault:busy"
            return "fault:db"
