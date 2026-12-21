"""Parks and recreation reservations: SQLite storage and booking rules.

SQLite keeps development simple (one file, no server). The SQL is plain and portable,
so moving to Postgres later mainly means swapping the connection code.
"""
import os
import random
import re
import sqlite3
import string
from contextlib import contextmanager
from datetime import date as Date
from pathlib import Path

DB_PATH = Path(os.getenv("PARKS_DB", Path(__file__).parent / "data" / "parks.db"))

OPEN_HOUR = 8    # facilities open 08:00
CLOSE_HOUR = 20  # and close 20:00; bookings are whole hours inside this window

SCHEMA = """
CREATE TABLE IF NOT EXISTS facilities (
    id            INTEGER PRIMARY KEY,
    park          TEXT    NOT NULL,
    name          TEXT    NOT NULL,
    type          TEXT    NOT NULL,   -- pavilion, field, court, room
    capacity      INTEGER NOT NULL,
    hourly_fee    REAL    NOT NULL,
    amenities     TEXT    NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS reservations (
    id            INTEGER PRIMARY KEY,
    code          TEXT    NOT NULL UNIQUE,
    facility_id   INTEGER NOT NULL REFERENCES facilities(id),
    date          TEXT    NOT NULL,   -- YYYY-MM-DD
    start_hour    INTEGER NOT NULL,   -- 24h clock, inclusive
    end_hour      INTEGER NOT NULL,   -- 24h clock, exclusive
    name          TEXT    NOT NULL,
    email         TEXT    NOT NULL,
    party_size    INTEGER NOT NULL,
    total_fee     REAL    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'confirmed',  -- confirmed, cancelled
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_res_facility_date ON reservations(facility_id, date);
"""

# Sample data: fictional parks.
FACILITIES = [
    ("Riverside Park", "Pavilion A", "pavilion", 60, 50.0, "picnic tables, grills, electricity, restrooms"),
    ("Riverside Park", "Pavilion B", "pavilion", 30, 35.0, "picnic tables, grills"),
    ("Riverside Park", "Soccer Field 1", "field", 40, 40.0, "goals, lights"),
    ("Maple Grove Park", "Tennis Court 1", "court", 4, 15.0, "lights"),
    ("Maple Grove Park", "Tennis Court 2", "court", 4, 15.0, ""),
    ("Maple Grove Park", "Basketball Court", "court", 20, 20.0, "lights"),
    ("Cedar Hills Community Center", "Multipurpose Room", "room", 80, 75.0, "tables, chairs, kitchen, projector"),
    ("Cedar Hills Community Center", "Meeting Room", "room", 20, 30.0, "table, whiteboard, TV"),
]


class BookingError(ValueError):
    """A reservation request that breaks a booking rule. The message is safe to show to users."""


@contextmanager
def connect():
    """One transaction: commits on success, rolls back on error, always closes."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create tables and load sample facilities if the database is empty."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM facilities").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO facilities (park, name, type, capacity, hourly_fee, amenities) VALUES (?,?,?,?,?,?)",
                FACILITIES,
            )
        # Added for long-term memory (spec 002): which resident's browser made the booking.
        if "resident_id" not in {r["name"] for r in conn.execute("PRAGMA table_info(reservations)")}:
            conn.execute("ALTER TABLE reservations ADD COLUMN resident_id TEXT")


def list_facilities(park: str = "", type: str = "") -> list[dict]:
    sql, args = "SELECT * FROM facilities WHERE 1=1", []
    if park:
        sql += " AND park LIKE ?"
        args.append(f"%{park}%")
    if type:
        sql += " AND type LIKE ?"
        args.append(f"%{type.rstrip('s')}%")
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY park, name", args)]


def get_facility(conn: sqlite3.Connection, facility_id: int) -> dict:
    row = conn.execute("SELECT * FROM facilities WHERE id = ?", (facility_id,)).fetchone()
    if not row:
        raise BookingError(f"There is no facility with id {facility_id}.")
    return dict(row)


def resolve_facility(ref: str | int) -> int:
    """Facility id from an id or a name such as "Pavilion B" or "tennis court 1 maple grove"."""
    if isinstance(ref, int) or str(ref).strip().isdigit():
        return int(ref)
    words = re.sub(r"[,()]", " ", str(ref).lower()).split()  # also "Pavilion B (Riverside Park)", as tools show it
    words = [w for w in words if w not in ("the", "at", "in", "park")]
    facilities = list_facilities()
    exact = [f for f in facilities if f["name"].lower() == str(ref).strip().lower()]
    matches = exact or [f for f in facilities if set(words) <= set(f"{f['name']} {f['park']}".lower().split())]
    if len(matches) == 1:
        return matches[0]["id"]
    if not matches:
        names = ", ".join(f"{f['name']} ({f['park']})" for f in facilities)
        raise BookingError(f"No facility called '{ref}'. Facilities are: {names}.")
    names = ", ".join(f"{f['name']} ({f['park']})" for f in matches)
    raise BookingError(f"'{ref}' could mean several facilities: {names}. Ask the user which one.")


def catalog() -> str:
    """One line per facility, for the system prompt."""
    return "\n".join(
        f"  - {f['name']} at {f['park']}: {f['type']}, up to {f['capacity']} people, ${f['hourly_fee']:.0f}/hour"
        + (f", {f['amenities']}" if f["amenities"] else "")
        for f in list_facilities()
    )


def _parse_date(day: str) -> Date:
    try:
        return Date.fromisoformat(day)
    except ValueError:
        raise BookingError(f"'{day}' is not a valid date. Use YYYY-MM-DD.") from None


def fmt_hour(h: int) -> str:
    """24-hour int -> '1:00 PM'. Formatting is done in code so the model never converts times."""
    return f"{(h % 12) or 12}:00 {'AM' if h < 12 or h == 24 else 'PM'}"


def fmt_range(start: int, end: int) -> str:
    return f"{fmt_hour(start)} - {fmt_hour(end)}"


def fmt_date(day: str) -> str:
    return f"{_parse_date(day):%A, %B} {_parse_date(day).day}, {_parse_date(day).year}"


_TIME_RE = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*([ap])?\.?\s*m?\.?\s*$", re.I)


def parse_time(text: str | int) -> int:
    """'1 PM', '1:00 pm', '13:00', '13', 13 -> 13. Only whole hours are accepted."""
    if isinstance(text, int):
        hour, minutes, ampm = text, 0, None
    else:
        t = str(text).strip().lower()
        if t in ("noon", "midday"):
            return 12
        m = _TIME_RE.match(t)
        if not m:
            raise BookingError(f"'{text}' is not a time I understand. Use a form like '2 PM' or '14:00'.")
        hour, minutes, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        if ampm:
            if not 1 <= hour <= 12:
                raise BookingError(f"'{text}' is not a valid time.")
            hour = hour % 12 + (12 if ampm == "p" else 0)
    if minutes:
        raise BookingError("Reservations start and end on the hour, e.g. 2:00 PM.")
    if not 0 <= hour <= 24:
        raise BookingError(f"'{text}' is not a valid time.")
    return hour


def availability(facility_id: int, day: str) -> dict:
    """Free and booked time ranges for one facility on one day, already in 12-hour format."""
    _parse_date(day)
    with connect() as conn:
        facility = get_facility(conn, facility_id)
        booked = conn.execute(
            "SELECT start_hour, end_hour FROM reservations "
            "WHERE facility_id = ? AND date = ? AND status = 'confirmed' ORDER BY start_hour",
            (facility_id, day),
        ).fetchall()
    taken = {h for r in booked for h in range(r["start_hour"], r["end_hour"])}
    free, start = [], None
    for h in range(OPEN_HOUR, CLOSE_HOUR + 1):
        is_free = h < CLOSE_HOUR and h not in taken
        if is_free and start is None:
            start = h
        elif not is_free and start is not None:
            free.append(fmt_range(start, h))
            start = None
    return {
        "facility": f"{facility['name']} ({facility['park']})",
        "date": fmt_date(day),
        "open_hours": fmt_range(OPEN_HOUR, CLOSE_HOUR),
        "free": free or ["Fully booked"],
        "booked": [fmt_range(r["start_hour"], r["end_hour"]) for r in booked] or ["Nothing booked"],
    }


def _new_code() -> str:
    return "PR-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))


def make_reservation(
    facility_id: int, day: str, start_hour: int, end_hour: int, name: str, email: str, party_size: int,
    today: Date | None = None, dry_run: bool = False, resident_id: str | None = None,
) -> dict:
    """Validate a booking and, unless dry_run, save it. dry_run returns the same summary without saving."""
    when = _parse_date(day)
    if when < (today or Date.today()):
        raise BookingError(f"{day} is in the past.")
    if not (OPEN_HOUR <= start_hour < end_hour <= CLOSE_HOUR):
        raise BookingError(
            f"Bookings must be whole hours between {fmt_hour(OPEN_HOUR)} and {fmt_hour(CLOSE_HOUR)}, "
            "with the end after the start."
        )
    if not name.strip():
        raise BookingError("A name is required for the reservation.")
    if "@" not in email:
        raise BookingError("A valid email address is required for the reservation.")
    if party_size < 1:
        raise BookingError("Party size must be at least 1.")

    with connect() as conn:
        facility = get_facility(conn, facility_id)
        if party_size > facility["capacity"]:
            raise BookingError(
                f"{facility['name']} holds up to {facility['capacity']} people; the party size is {party_size}."
            )
        clash = conn.execute(
            "SELECT start_hour, end_hour FROM reservations WHERE facility_id = ? AND date = ? "
            "AND status = 'confirmed' AND start_hour < ? AND end_hour > ?",
            (facility_id, day, end_hour, start_hour),
        ).fetchone()
        if clash:
            raise BookingError(
                f"{facility['name']} is already booked {fmt_range(clash['start_hour'], clash['end_hour'])} "
                f"on {fmt_date(day)}."
            )
        fee = facility["hourly_fee"] * (end_hour - start_hour)
        summary = {
            "facility": f"{facility['name']} ({facility['park']})",
            "date": fmt_date(day),
            "time": fmt_range(start_hour, end_hour),
            "hours": end_hour - start_hour,
            "name": name.strip(),
            "email": email.strip().lower(),
            "party_size": party_size,
            "total_fee": f"${fee:.2f}",
        }
        if dry_run:
            return summary
        code = _new_code()
        conn.execute(
            "INSERT INTO reservations (code, facility_id, date, start_hour, end_hour, name, email, party_size, "
            "total_fee, resident_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (code, facility_id, day, start_hour, end_hour, name.strip(), email.strip().lower(), party_size, fee,
             resident_id),
        )
    return {"confirmation_code": code, **summary, "status": "confirmed"}


def _describe(r: sqlite3.Row) -> dict:
    return {
        "confirmation_code": r["code"],
        "facility": f"{r['fname']} ({r['park']})",
        "date": fmt_date(r["date"]),
        "time": fmt_range(r["start_hour"], r["end_hour"]),
        "name": r["name"],
        "party_size": r["party_size"],
        "total_fee": f"${r['total_fee']:.2f}",
        "status": r["status"],
    }


_RES_SELECT = (
    "SELECT r.*, f.name AS fname, f.park FROM reservations r JOIN facilities f ON f.id = r.facility_id "
)


def find_reservations(email: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(_RES_SELECT + "WHERE r.email = ? ORDER BY r.date, r.start_hour", (email.strip().lower(),))
        return [_describe(r) for r in rows]


def get_reservation(code: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(_RES_SELECT + "WHERE r.code = ?", (code.strip().upper(),)).fetchone()
        return _describe(row) if row else None


def cancel_reservation(code: str) -> dict:
    code = code.strip().upper()
    with connect() as conn:
        row = conn.execute(_RES_SELECT + "WHERE r.code = ?", (code,)).fetchone()
        if not row:
            raise BookingError(f"No reservation found with confirmation code {code}.")
        if row["status"] == "cancelled":
            raise BookingError(f"Reservation {code} is already cancelled.")
        conn.execute("UPDATE reservations SET status = 'cancelled' WHERE code = ?", (code,))
        row = conn.execute(_RES_SELECT + "WHERE r.code = ?", (code,)).fetchone()
    return _describe(row)
