"""Conversation history, short-term memory and long-term memory, stored in the same SQLite file as bookings.

Short-term memory (spec 001): each resident's conversations, what the model saw (Strands session records)
and what the resident saw (messages with traces), plus actions waiting for confirmation.
Long-term memory (spec 002): a profile saved with the resident's permission, and habits calculated in code
from the resident's own confirmed bookings. No language model writes memory.
Photos and problem reports (spec 003): photos sent in a conversation, and reports filed from it.

On AWS, SQLiteSessionRepository is replaced by AgentCore Memory's AgentCoreMemorySessionManager.
"""
import base64
import json
import os
import random
import string
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from strands.session.session_repository import SessionRepository
from strands.types.session import Session, SessionAgent, SessionMessage

import db

RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "30"))  # conversations are deleted after this many idle days
QUOTE_MINUTES = int(os.getenv("QUOTE_MINUTES", "30"))    # unconfirmed actions expire after this many minutes
TITLE_LENGTH = 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id           TEXT    PRIMARY KEY,
    resident_id  TEXT    NOT NULL,
    title        TEXT    NOT NULL DEFAULT '',
    turn         INTEGER NOT NULL DEFAULT 0,
    quotes       INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conv_resident ON conversations(resident_id, updated_at);
CREATE TABLE IF NOT EXISTS chat_messages (
    conversation_id TEXT    NOT NULL,
    seq             INTEGER NOT NULL,
    role            TEXT    NOT NULL,   -- user, assistant
    text            TEXT    NOT NULL,
    trace           TEXT    NOT NULL DEFAULT '[]',
    created_at      TEXT    NOT NULL,
    PRIMARY KEY (conversation_id, seq)
);
CREATE TABLE IF NOT EXISTS agent_sessions (
    session_id TEXT PRIMARY KEY,
    data       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_states (
    session_id TEXT NOT NULL,
    agent_id   TEXT NOT NULL,
    data       TEXT NOT NULL,
    PRIMARY KEY (session_id, agent_id)
);
CREATE TABLE IF NOT EXISTS agent_messages (
    session_id TEXT    NOT NULL,
    agent_id   TEXT    NOT NULL,
    message_id INTEGER NOT NULL,
    data       TEXT    NOT NULL,
    PRIMARY KEY (session_id, agent_id, message_id)
);
CREATE TABLE IF NOT EXISTS pending_actions (
    conversation_id TEXT    NOT NULL,
    key             TEXT    NOT NULL,   -- Q<n>, cancel:<code>, profile, forget
    turn            INTEGER NOT NULL,
    details         TEXT    NOT NULL,
    expires_at      TEXT    NOT NULL,
    PRIMARY KEY (conversation_id, key)
);
CREATE TABLE IF NOT EXISTS resident_profiles (
    resident_id TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL,
    saved_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS photos (
    id              TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    resident_id     TEXT NOT NULL,
    media_type      TEXT NOT NULL,
    data            BLOB NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_photos_conv ON photos(conversation_id, created_at);
CREATE TABLE IF NOT EXISTS problem_reports (
    code            TEXT    PRIMARY KEY,
    resident_id     TEXT,               -- NULL after Forget me
    conversation_id TEXT    NOT NULL,
    facility_id     INTEGER NOT NULL REFERENCES facilities(id),
    problem         TEXT    NOT NULL,
    photo_id        TEXT    REFERENCES photos(id),
    status          TEXT    NOT NULL DEFAULT 'open',
    created_at      TEXT    NOT NULL
);
"""
PHOTO_MINUTES = 30  # a report uses the newest photo of the conversation if it was sent this recently


def _now() -> datetime:
    return datetime.now(timezone.utc)


def init_memory() -> None:
    with db.connect() as conn:
        conn.executescript(SCHEMA)
        columns = [r["name"] for r in conn.execute("PRAGMA table_info(chat_messages)")]
        if "photo_id" not in columns:  # databases from before spec 003
            conn.execute("ALTER TABLE chat_messages ADD COLUMN photo_id TEXT")
    purge_old()


# ---------- What the model sees: Strands session records ----------

class SQLiteSessionRepository(SessionRepository):
    """Stores Strands sessions, agent state and messages, so a conversation can be restored after a restart."""

    def create_session(self, session: Session, **kwargs: Any) -> Session:
        with db.connect() as conn:
            conn.execute("INSERT INTO agent_sessions VALUES (?, ?)", (session.session_id, json.dumps(session.to_dict())))
        return session

    def read_session(self, session_id: str, **kwargs: Any) -> Session | None:
        with db.connect() as conn:
            row = conn.execute("SELECT data FROM agent_sessions WHERE session_id = ?", (session_id,)).fetchone()
        return Session.from_dict(json.loads(row["data"])) if row else None

    def create_agent(self, session_id: str, session_agent: SessionAgent, **kwargs: Any) -> None:
        self.update_agent(session_id, session_agent)

    def read_agent(self, session_id: str, agent_id: str, **kwargs: Any) -> SessionAgent | None:
        with db.connect() as conn:
            row = conn.execute("SELECT data FROM agent_states WHERE session_id = ? AND agent_id = ?",
                               (session_id, agent_id)).fetchone()
        return SessionAgent.from_dict(json.loads(row["data"])) if row else None

    def update_agent(self, session_id: str, session_agent: SessionAgent, **kwargs: Any) -> None:
        with db.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO agent_states VALUES (?, ?, ?)",
                         (session_id, session_agent.agent_id, json.dumps(session_agent.to_dict())))

    def create_message(self, session_id: str, agent_id: str, session_message: SessionMessage, **kwargs: Any) -> None:
        self.update_message(session_id, agent_id, session_message)

    def read_message(self, session_id: str, agent_id: str, message_id: int, **kwargs: Any) -> SessionMessage | None:
        with db.connect() as conn:
            row = conn.execute("SELECT data FROM agent_messages WHERE session_id = ? AND agent_id = ? AND message_id = ?",
                               (session_id, agent_id, message_id)).fetchone()
        return SessionMessage.from_dict(json.loads(row["data"])) if row else None

    def update_message(self, session_id: str, agent_id: str, session_message: SessionMessage, **kwargs: Any) -> None:
        with db.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO agent_messages VALUES (?, ?, ?, ?)",
                         (session_id, agent_id, session_message.message_id, json.dumps(session_message.to_dict())))

    def list_messages(self, session_id: str, agent_id: str, limit: int | None = None, offset: int = 0,
                      **kwargs: Any) -> list[SessionMessage]:
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT data FROM agent_messages WHERE session_id = ? AND agent_id = ? ORDER BY message_id "
                "LIMIT ? OFFSET ?", (session_id, agent_id, -1 if limit is None else limit, offset)).fetchall()
        return [SessionMessage.from_dict(json.loads(r["data"])) for r in rows]


def replace_last_reply(session_id: str, agent_id: str, text: str) -> None:
    """Overwrite the latest stored assistant message with `text`. Used when the model answered with nothing:
    an empty answer left in the history makes small models keep answering with nothing."""
    with db.connect() as conn:
        row = conn.execute("SELECT message_id, data FROM agent_messages WHERE session_id = ? AND agent_id = ? "
                           "ORDER BY message_id DESC LIMIT 1", (session_id, agent_id)).fetchone()
        if not row:
            return
        data = json.loads(row["data"])
        if data["message"]["role"] != "assistant":
            return
        data["message"]["content"] = [{"text": text}]
        conn.execute("UPDATE agent_messages SET data = ? WHERE session_id = ? AND agent_id = ? AND message_id = ?",
                     (json.dumps(data), session_id, agent_id, row["message_id"]))


# ---------- Conversations and what the resident sees ----------

def start_conversation(resident_id: str) -> str:
    cid = uuid.uuid4().hex
    now = _now().isoformat()
    with db.connect() as conn:
        conn.execute("INSERT INTO conversations (id, resident_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
                     (cid, resident_id, now, now))
    return cid


def get_conversation(resident_id: str, conversation_id: str) -> dict | None:
    """The conversation, or None if it does not exist or belongs to someone else (the same answer for both)."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM conversations WHERE id = ? AND resident_id = ?",
                           (conversation_id, resident_id)).fetchone()
    return dict(row) if row else None


def next_turn(conversation_id: str) -> int:
    """Count a new resident message; the two-step rule compares these numbers."""
    with db.connect() as conn:
        conn.execute("UPDATE conversations SET turn = turn + 1, updated_at = ? WHERE id = ?",
                     (_now().isoformat(), conversation_id))
        return conn.execute("SELECT turn FROM conversations WHERE id = ?", (conversation_id,)).fetchone()["turn"]


def next_quote_number(conversation_id: str) -> int:
    with db.connect() as conn:
        conn.execute("UPDATE conversations SET quotes = quotes + 1 WHERE id = ?", (conversation_id,))
        return conn.execute("SELECT quotes FROM conversations WHERE id = ?", (conversation_id,)).fetchone()["quotes"]


def make_title(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= TITLE_LENGTH:
        return text
    cut = text[:TITLE_LENGTH].rsplit(" ", 1)[0]
    return cut + "..."


def add_message(conversation_id: str, role: str, text: str, trace: list | None = None,
                photo_id: str | None = None) -> None:
    now = _now().isoformat()
    with db.connect() as conn:
        seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM chat_messages WHERE conversation_id = ?",
                           (conversation_id,)).fetchone()[0]
        conn.execute("INSERT INTO chat_messages (conversation_id, seq, role, text, trace, created_at, photo_id) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (conversation_id, seq, role, text, json.dumps(trace or []), now, photo_id))
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
        if role == "user":
            conn.execute("UPDATE conversations SET title = ? WHERE id = ? AND title = ''",
                         (make_title(text), conversation_id))


def list_conversations(resident_id: str) -> list[dict]:
    """The resident's conversations with at least one message, newest first."""
    purge_old()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, title, updated_at FROM conversations c WHERE resident_id = ? "
            "AND EXISTS (SELECT 1 FROM chat_messages m WHERE m.conversation_id = c.id) "
            "ORDER BY updated_at DESC", (resident_id,)).fetchall()
    return [dict(r) for r in rows]


def get_messages(conversation_id: str) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT m.role, m.text, m.trace, p.media_type, p.data FROM chat_messages m "
            "LEFT JOIN photos p ON p.id = m.photo_id AND p.conversation_id = m.conversation_id "
            "WHERE m.conversation_id = ? ORDER BY m.seq", (conversation_id,)).fetchall()
    messages = []
    for r in rows:
        message = {"role": r["role"], "text": r["text"], "trace": json.loads(r["trace"])}
        if r["data"] is not None:
            message["photo"] = f"data:{r['media_type']};base64,{base64.b64encode(r['data']).decode()}"
        messages.append(message)
    return messages


def _delete(conn, conversation_ids: list[str]) -> None:
    for cid in conversation_ids:
        # Photos go with the conversation, except those kept as part of a filed problem report.
        conn.execute("DELETE FROM photos WHERE conversation_id = ? AND id NOT IN "
                     "(SELECT photo_id FROM problem_reports WHERE photo_id IS NOT NULL)", (cid,))
        for table, column in [("chat_messages", "conversation_id"), ("pending_actions", "conversation_id"),
                              ("agent_messages", "session_id"), ("agent_states", "session_id"),
                              ("agent_sessions", "session_id"), ("conversations", "id")]:
            conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (cid,))


def delete_conversation(resident_id: str, conversation_id: str) -> bool:
    """Delete a conversation and everything in it. Bookings made in it are kept."""
    if not get_conversation(resident_id, conversation_id):
        return False
    with db.connect() as conn:
        _delete(conn, [conversation_id])
    return True


def purge_old(days: int | None = None) -> int:
    """Delete conversations idle for longer than the retention period. Returns how many were deleted."""
    cutoff = (_now() - timedelta(days=RETENTION_DAYS if days is None else days)).isoformat()
    with db.connect() as conn:
        old = [r["id"] for r in conn.execute("SELECT id FROM conversations WHERE updated_at < ?", (cutoff,))]
        _delete(conn, old)
    return len(old)


# ---------- Actions waiting for confirmation ----------

def add_pending(conversation_id: str, key: str, turn: int, details: dict) -> None:
    expires = (_now() + timedelta(minutes=QUOTE_MINUTES)).isoformat()
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO pending_actions VALUES (?, ?, ?, ?, ?)",
                     (conversation_id, key, turn, json.dumps(details), expires))


def get_pending(conversation_id: str, key: str) -> dict | None:
    """{"turn", "details", "expired"} for an action waiting in this conversation, or None."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM pending_actions WHERE conversation_id = ? AND key = ?",
                           (conversation_id, key)).fetchone()
    if not row:
        return None
    return {"turn": row["turn"], "details": json.loads(row["details"]),
            "expired": row["expires_at"] < _now().isoformat()}


def remove_pending(conversation_id: str, key: str) -> None:
    with db.connect() as conn:
        conn.execute("DELETE FROM pending_actions WHERE conversation_id = ? AND key = ?", (conversation_id, key))


# ---------- Long-term memory ----------

def get_profile(resident_id: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT name, email, saved_at FROM resident_profiles WHERE resident_id = ?",
                           (resident_id,)).fetchone()
    return dict(row) if row else None


def save_profile(resident_id: str, name: str, email: str) -> dict:
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO resident_profiles VALUES (?, ?, ?, ?)",
                     (resident_id, name.strip(), email.strip().lower(), _now().isoformat()))
    return get_profile(resident_id)


def forget_resident(resident_id: str) -> None:
    """Erase the profile and stop counting the resident's bookings as habits. Bookings themselves are kept."""
    with db.connect() as conn:
        conn.execute("DELETE FROM resident_profiles WHERE resident_id = ?", (resident_id,))
        conn.execute("UPDATE reservations SET resident_id = NULL WHERE resident_id = ?", (resident_id,))
        conn.execute("UPDATE problem_reports SET resident_id = NULL WHERE resident_id = ?", (resident_id,))
        conn.execute("DELETE FROM pending_actions WHERE key = 'profile' AND conversation_id IN "
                     "(SELECT id FROM conversations WHERE resident_id = ?)", (resident_id,))


def _most_common(values: list) -> Any:
    """Most frequent value; ties go to the most recent. `values` is ordered oldest first."""
    counts = Counter(values)
    best = max(counts.values())
    return next(v for v in reversed(values) if counts[v] == best)


def habits(resident_id: str) -> dict | None:
    """Usual facility, time and party size from the resident's confirmed bookings; None if fewer than two."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT f.name, r.start_hour, r.end_hour, r.party_size FROM reservations r "
            "JOIN facilities f ON f.id = r.facility_id WHERE r.resident_id = ? AND r.status = 'confirmed' "
            "ORDER BY r.id", (resident_id,)).fetchall()
    if len(rows) < 2:
        return None
    start, end = _most_common([(r["start_hour"], r["end_hour"]) for r in rows])
    return {
        "bookings": len(rows),
        "usual_facility": _most_common([r["name"] for r in rows]),
        "usual_time": db.fmt_range(start, end),
        "usual_party_size": _most_common([r["party_size"] for r in rows]),
    }


def about_resident(resident_id: str) -> str:
    """The remembered facts, as plain text for the system prompt and the grounding check."""
    profile, usual = get_profile(resident_id), habits(resident_id)
    lines = []
    if profile:
        lines += [f"- Name: {profile['name']}", f"- Email: {profile['email']}"]
    if usual:
        lines.append(f"- Usual booking (from {usual['bookings']} past bookings): {usual['usual_facility']}, "
                     f"{usual['usual_time']}, party of {usual['usual_party_size']}")
    return "\n".join(lines)


# ---------- Photos and problem reports (spec 003) ----------

def add_photo(conversation_id: str, resident_id: str, raw: bytes, media_type: str) -> str:
    photo_id = uuid.uuid4().hex
    with db.connect() as conn:
        conn.execute("INSERT INTO photos (id, conversation_id, resident_id, media_type, data, created_at) "
                     "VALUES (?, ?, ?, ?, ?, ?)",
                     (photo_id, conversation_id, resident_id, media_type, raw, _now().isoformat()))
    return photo_id


def set_photo_description(photo_id: str, description: str) -> None:
    with db.connect() as conn:
        conn.execute("UPDATE photos SET description = ? WHERE id = ?", (description, photo_id))


def recent_photo(conversation_id: str) -> dict | None:
    """The newest photo of the conversation, if it was sent in the last PHOTO_MINUTES minutes."""
    since = (_now() - timedelta(minutes=PHOTO_MINUTES)).isoformat()
    with db.connect() as conn:
        row = conn.execute("SELECT id, description FROM photos WHERE conversation_id = ? AND created_at >= ? "
                           "ORDER BY created_at DESC LIMIT 1", (conversation_id, since)).fetchone()
    return dict(row) if row else None


def photo_descriptions(conversation_id: str) -> str:
    with db.connect() as conn:
        rows = conn.execute("SELECT description FROM photos WHERE conversation_id = ?", (conversation_id,))
        return " ".join(r["description"] for r in rows)


def file_report(resident_id: str, conversation_id: str, facility_id: int, problem: str,
                photo_id: str | None) -> dict:
    with db.connect() as conn:
        while True:
            code = "MR-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
            if not conn.execute("SELECT 1 FROM problem_reports WHERE code = ?", (code,)).fetchone():
                break
        conn.execute("INSERT INTO problem_reports VALUES (?, ?, ?, ?, ?, ?, 'open', ?)",
                     (code, resident_id, conversation_id, facility_id, problem, photo_id, _now().isoformat()))
    return {"report_code": code, "status": "open"}


def get_report(code: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM problem_reports WHERE code = ?", (code,)).fetchone()
    return dict(row) if row else None
