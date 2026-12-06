"""File-based message bus for coding agents (Claude, Codex) working on this repository.

Messages, read cursors and file claims live in ``<git common dir>/agentbus/bus.sqlite3``.
Every worktree shares that directory, which stays local and needs no network. Set
``VTRIM_AGENTBUS_DIR`` to use another directory (tests use this).

Usage (from any worktree; Windows: ``python``, WSL/Linux: ``python3``)::

    python scripts/agentbus/agentbus.py post --from claude --to codex --subject "..." --body "..."
    python scripts/agentbus/agentbus.py inbox --for codex            # unread, marks them read
    python scripts/agentbus/agentbus.py inbox --for codex --peek     # unread, keep unread
    python scripts/agentbus/agentbus.py log -n 20                    # recent traffic
    python scripts/agentbus/agentbus.py claim --by claude --branch feat/x --paths src/a.py docs/b.md
    python scripts/agentbus/agentbus.py release --by claude --paths src/a.py
    python scripts/agentbus/agentbus.py claims                       # who is editing what

Only the standard library is used, so it runs without the project environment.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import TypedDict

AGENTS = ("claude", "codex", "human")
_LOCK_TIMEOUT_S = 10
_SCHEMA_VERSION = 1


class Message(TypedDict):
    id: int
    ts: str
    sender: str
    to: str
    subject: str
    body: str
    refs: list[str]


_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    refs TEXT NOT NULL
)""",
    """CREATE TABLE IF NOT EXISTS cursors (
    reader TEXT PRIMARY KEY,
    message_id INTEGER NOT NULL
)""",
    """CREATE TABLE IF NOT EXISTS claims (
    path TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    branch TEXT NOT NULL,
    note TEXT NOT NULL,
    ts TEXT NOT NULL
)""",
)
_MESSAGE_COLUMNS = "id, ts, sender, recipient, subject, body, refs"


def bus_dir() -> Path:
    """Resolve the explicit override or shared Git directory across worktrees."""
    override = os.environ.get("VTRIM_AGENTBUS_DIR")
    if override:
        return Path(override).resolve()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as error:
        raise ValueError("Git is required unless VTRIM_AGENTBUS_DIR is set") from error
    except subprocess.CalledProcessError as error:
        raise ValueError("Run AgentBus from a Git worktree or set VTRIM_AGENTBUS_DIR") from error
    return Path(result.stdout.strip()).resolve() / "agentbus"


def _schema_version(connection: sqlite3.Connection) -> int:
    return int(connection.execute("PRAGMA user_version").fetchone()[0])


def _initialize(connection: sqlite3.Connection) -> None:
    version = _schema_version(connection)
    if version == _SCHEMA_VERSION:
        return
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        version = _schema_version(connection)
        if version == 0:
            for statement in _SCHEMA:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
        elif version != _SCHEMA_VERSION:
            raise ValueError(f"Unsupported AgentBus schema version: {version}")


@contextlib.contextmanager
def _database(root: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    root.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(
        sqlite3.connect(root / "bus.sqlite3", timeout=_LOCK_TIMEOUT_S)
    ) as connection:
        connection.row_factory = sqlite3.Row
        _initialize(connection)
        with connection:
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _message(row: sqlite3.Row) -> Message:
    refs: object = json.loads(row["refs"])
    if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
        raise ValueError("agentbus message references must be a list of strings")
    return Message(
        id=row["id"],
        ts=row["ts"],
        sender=row["sender"],
        to=row["recipient"],
        subject=row["subject"],
        body=row["body"],
        refs=refs,
    )


def post(sender: str, to: str, subject: str, body: str, refs: list[str], root: Path) -> Message:
    """Append one message and return its sequence ID."""
    if sender not in AGENTS or (to not in AGENTS and to != "all"):
        raise ValueError(f"unknown agent: from={sender!r} to={to!r}; known: {AGENTS} or 'all'")
    if not subject.strip():
        raise ValueError("subject must not be empty")
    now = _now()
    with _database(root, write=True) as db:
        cursor = db.execute(
            "INSERT INTO messages(ts, sender, recipient, subject, body, refs) VALUES(?,?,?,?,?,?)",
            (now, sender, to, subject, body, json.dumps(refs)),
        )
        msg_id = cursor.lastrowid
        if msg_id is None:
            raise RuntimeError("AgentBus insert did not return a message ID")
    return Message(id=msg_id, ts=now, sender=sender, to=to, subject=subject, body=body, refs=refs)


def inbox(reader: str, root: Path, *, mark_read: bool) -> list[Message]:
    """Return unread messages for this reader, with an optional atomic cursor update."""
    if reader not in AGENTS:
        raise ValueError(f"unknown reader: {reader!r}")
    with _database(root, write=mark_read) as db:
        rows = db.execute(
            f"SELECT {_MESSAGE_COLUMNS} FROM messages "
            "WHERE id > COALESCE((SELECT message_id FROM cursors WHERE reader=?), 0) "
            "AND recipient IN (?, 'all') AND sender != ? ORDER BY id",
            (reader, reader, reader),
        )
        messages = [_message(row) for row in rows]
        if mark_read and messages:
            db.execute(
                "INSERT INTO cursors(reader, message_id) VALUES(?,?) "
                "ON CONFLICT(reader) DO UPDATE SET message_id=excluded.message_id",
                (reader, messages[-1]["id"]),
            )
    return messages


def wait_inbox(reader: str, root: Path, *, mark_read: bool, seconds: float) -> list[Message]:
    """Poll for a bounded interval, releasing the database between reads."""
    if not math.isfinite(seconds) or not 0 <= seconds <= 60:
        raise ValueError("wait must be between 0 and 60 seconds")
    if seconds == 0:
        return inbox(reader, root, mark_read=mark_read)
    deadline = time.monotonic() + seconds
    while True:
        messages = inbox(reader, root, mark_read=False)
        if messages and mark_read:
            messages = inbox(reader, root, mark_read=True)
        remaining = deadline - time.monotonic()
        if messages or remaining <= 0:
            return messages
        time.sleep(min(remaining, 0.25))


def recent(root: Path, limit: int) -> list[Message]:
    if limit < 0:
        raise ValueError("message limit must be nonnegative")
    with _database(root) as db:
        rows = db.execute(
            f"SELECT {_MESSAGE_COLUMNS} FROM messages ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [_message(row) for row in reversed(rows.fetchall())]


def _claim_paths(paths: list[str]) -> list[str]:
    result: list[str] = []
    for raw in paths:
        path = PureWindowsPath(raw)
        if path.anchor or ".." in path.parts or not path.parts:
            raise ValueError(f"expected a repository-relative file path: {raw!r}")
        result.append(path.as_posix().casefold())
    return list(dict.fromkeys(result))


def claim(by: str, paths: list[str], branch: str, note: str, root: Path) -> list[str]:
    """Claim all paths or return the conflicting paths without changing any claims."""
    names = _claim_paths(paths)
    with _database(root, write=True) as db:
        conflicts = [
            name
            for name in names
            if db.execute(
                "SELECT 1 FROM claims WHERE path = ? AND owner != ?", (name, by)
            ).fetchone()
        ]
        if not conflicts:
            now = _now()
            db.executemany(
                "INSERT INTO claims(path, owner, branch, note, ts) VALUES(?,?,?,?,?) "
                "ON CONFLICT(path) DO UPDATE SET branch=excluded.branch, note=excluded.note, "
                "ts=excluded.ts",
                ((name, by, branch, note, now) for name in names),
            )
    return conflicts


def release(by: str, paths: list[str], root: Path) -> list[str]:
    """Release claims belonging to this agent."""
    with _database(root, write=True) as db:
        return [
            name
            for name in _claim_paths(paths)
            if db.execute("DELETE FROM claims WHERE path = ? AND owner = ?", (name, by)).rowcount
        ]


def claims(root: Path) -> dict[str, tuple[str, str, str, str]]:
    with _database(root) as db:
        return {
            str(row["path"]): (row["owner"], row["branch"], row["ts"], row["note"])
            for row in db.execute("SELECT path, owner, branch, ts, note FROM claims ORDER BY path")
        }


def _fmt(m: Message) -> str:
    refs = f"\n  refs: {', '.join(m['refs'])}" if m["refs"] else ""
    body = "\n".join(f"  {line}" for line in m["body"].splitlines())
    head = f"#{m['id']} {m['ts']} {m['sender']} -> {m['to']}: {m['subject']}"
    return f"{head}{refs}\n{body}" if body else f"{head}{refs}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("post")
    p.add_argument("--from", dest="sender", required=True, choices=AGENTS)
    p.add_argument("--to", required=True, choices=(*AGENTS, "all"))
    p.add_argument("--subject", required=True)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--body", default="")
    g.add_argument("--body-file", type=Path)
    p.add_argument("--refs", nargs="*", default=[], help="branches, files, PRs")
    i = sub.add_parser("inbox")
    i.add_argument("--for", dest="reader", required=True, choices=AGENTS)
    i.add_argument("--peek", action="store_true", help="do not mark as read")
    i.add_argument("--wait", type=float, default=0, metavar="SECONDS")
    lg = sub.add_parser("log")
    lg.add_argument("-n", type=int, default=20)
    c = sub.add_parser("claim")
    c.add_argument("--by", required=True, choices=AGENTS)
    c.add_argument("--paths", nargs="+", required=True)
    c.add_argument("--branch", required=True)
    c.add_argument("--note", default="")
    r = sub.add_parser("release")
    r.add_argument("--by", required=True, choices=AGENTS)
    r.add_argument("--paths", nargs="+", required=True)
    sub.add_parser("claims")
    args = ap.parse_args(argv)
    root = bus_dir()

    if args.cmd == "post":
        body = args.body_file.read_text(encoding="utf-8") if args.body_file else args.body
        msg = post(args.sender, args.to, args.subject, body, args.refs, root)
        print(f"posted #{msg['id']}")
    elif args.cmd == "inbox":
        msgs = wait_inbox(args.reader, root, mark_read=not args.peek, seconds=args.wait)
        print("\n\n".join(_fmt(m) for m in msgs) if msgs else "no unread messages")
    elif args.cmd == "log":
        print("\n\n".join(_fmt(m) for m in recent(root, args.n)) or "empty")
    elif args.cmd == "claim":
        conflicts = claim(args.by, args.paths, args.branch, args.note, root)
        if conflicts:
            for p_ in conflicts:
                print(f"CONFLICT {p_}: already claimed by another agent")
            return 1
        print(f"claimed {len(args.paths)} path(s)")
    elif args.cmd == "release":
        print(f"released {len(release(args.by, args.paths, root))} path(s)")
    else:
        held = claims(root)
        for path, (owner, branch, ts, note) in held.items():
            print(f"{path}  {owner}  {branch}  {ts}  {note}")
        if not held:
            print("no claims")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(f"agentbus: {error}")
