"""Agent bus: post/inbox cursors, broadcast, claims and conflicts (scripts/agentbus)."""

from __future__ import annotations

import contextlib
import importlib.util
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "agentbus" / "agentbus.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("agentbus", _PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["agentbus"] = mod
    spec.loader.exec_module(mod)
    return mod


bus = _load()


def test_post_and_inbox_cursor(tmp_path: Path) -> None:
    bus.post("claude", "codex", "hello", "body", ["feat/x"], tmp_path)
    bus.post("codex", "claude", "reply", "", [], tmp_path)
    first = bus.inbox("codex", tmp_path, mark_read=True)
    assert [m["subject"] for m in first] == ["hello"]
    assert bus.inbox("codex", tmp_path, mark_read=True) == []  # cursor advanced
    assert [m["subject"] for m in bus.inbox("claude", tmp_path, mark_read=False)] == ["reply"]
    assert len(bus.inbox("claude", tmp_path, mark_read=False)) == 1  # peek keeps unread


def test_broadcast_excludes_sender(tmp_path: Path) -> None:
    bus.post("human", "all", "status", "", [], tmp_path)
    assert len(bus.inbox("claude", tmp_path, mark_read=False)) == 1
    assert len(bus.inbox("codex", tmp_path, mark_read=False)) == 1
    assert bus.inbox("human", tmp_path, mark_read=False) == []


def test_claims_conflict_and_release(tmp_path: Path) -> None:
    assert bus.claim("claude", ["a.py", "b.md"], "feat/x", "", tmp_path) == []
    assert bus.claim("codex", ["b.md", "c.md"], "feat/y", "", tmp_path) == ["b.md"]
    assert bus.release("codex", ["b.md"], tmp_path) == []  # not the holder
    assert bus.release("claude", ["b.md"], tmp_path) == ["b.md"]
    assert bus.claim("codex", ["b.md"], "feat/y", "", tmp_path) == []


@pytest.mark.parametrize(
    ("sender", "to", "subject"), [("eve", "codex", "x"), ("claude", "codex", " ")]
)
def test_post_rejects_bad_input(tmp_path: Path, sender: str, to: str, subject: str) -> None:
    with pytest.raises(ValueError):
        bus.post(sender, to, subject, "", [], tmp_path)


def test_concurrent_cli_posts_keep_ids_and_messages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VTRIM_AGENTBUS_DIR", str(tmp_path))

    def post_one(item: int) -> int:
        argv = [
            sys.executable,
            str(_PATH),
            "post",
            "--from",
            "codex",
            "--to",
            "claude",
            "--subject",
            f"update {item}",
            "--body",
            "ΔVth",
        ]
        result = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=15)
        return int(result.stdout.removeprefix("posted #"))

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sorted(pool.map(post_one, range(18))) == list(range(1, 19))
    received = bus.inbox("claude", tmp_path, mark_read=True)
    assert [message["id"] for message in received] == list(range(1, 19))
    assert all(message["body"] == "ΔVth" for message in received)
    assert [message["id"] for message in bus.recent(tmp_path, 2)] == [17, 18]
    assert bus.recent(tmp_path, 0) == []


def test_existing_unversioned_bus_keeps_messages(tmp_path: Path) -> None:
    assert bus.post("claude", "codex", "existing", "", [], tmp_path)["id"] == 1
    with contextlib.closing(sqlite3.connect(tmp_path / "bus.sqlite3")) as connection:
        connection.execute("PRAGMA user_version=0")
    assert bus.post("claude", "codex", "new", "", [], tmp_path)["id"] == 2
    assert [message["subject"] for message in bus.recent(tmp_path, 2)] == ["existing", "new"]


def test_wait_for_message_or_timeout(tmp_path: Path) -> None:
    assert bus.wait_inbox("codex", tmp_path, mark_read=False, seconds=0.02) == []
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(bus.wait_inbox, "codex", tmp_path, mark_read=True, seconds=2)
        bus.post("claude", "codex", "ACK", "", [], tmp_path)
        assert [message["subject"] for message in pending.result(timeout=3)] == ["ACK"]
    assert bus.inbox("codex", tmp_path, mark_read=False) == []
    with pytest.raises(ValueError, match="between 0 and 60"):
        bus.wait_inbox("codex", tmp_path, mark_read=False, seconds=float("inf"))


def test_alias_claim_and_atomic_conflict(tmp_path: Path) -> None:
    assert bus.claim("claude", ["Research\\a.md"], "docs/cl", "", tmp_path) == []
    assert bus.claim("codex", ["research/a.md", "research/b.md"], "docs/co", "", tmp_path) == [
        "research/a.md"
    ]
    assert set(bus.claims(tmp_path)) == {"research/a.md"}
    assert bus.release("claude", ["RESEARCH/a.md"], tmp_path) == ["research/a.md"]
    with pytest.raises(ValueError, match="repository-relative"):
        bus.claim("codex", ["../elsewhere"], "docs/co", "", tmp_path)
