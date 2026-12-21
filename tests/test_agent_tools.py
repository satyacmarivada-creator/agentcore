"""The two-step confirm guard in the agent's tools. Calls the tools directly; no LLM involved."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import agent
import db
import memory

RESIDENT = "resident-1"

DAY = (date.today() + timedelta(days=7)).isoformat()


@pytest.fixture(autouse=True)
def fresh_state(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    memory.init_memory()
    use_conversation(RESIDENT)
    say("Book Pavilion A from 1 PM to 4 PM for Jordan Lee, jordan@example.com, 25 people")


def use_conversation(resident, conversation_id=None):
    """Make the tools act in a conversation, as chat() does for a request."""
    cid = conversation_id or memory.start_conversation(resident)
    agent.CURRENT = agent.Context(resident, cid, memory.next_turn(cid), SimpleNamespace(messages=[]))
    return cid


def next_turn():
    """The resident sends another message."""
    agent.CURRENT.turn = memory.next_turn(agent.CURRENT.conversation_id)


def messages():
    return agent.CURRENT.agent.messages


def nothing_pending():
    with db.connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM pending_actions").fetchone()[0] == 0


def say(text, role="user"):
    messages().append({"role": role, "content": [{"text": text}]})


def quote(**overrides):
    args = dict(facility="Pavilion A", date=DAY, start_time="1 PM", end_time="4 PM",
                name="Jordan Lee", email="jordan@example.com", party_size=25)
    args.update(overrides)
    return agent.quote_reservation(**args)


def test_quote_converts_times_and_books_nothing():
    q = quote()
    assert q["time"] == "1:00 PM - 4:00 PM" and q["total_fee"] == "$150.00"
    assert db.availability(1, DAY)["booked"] == ["Nothing booked"]


def test_confirm_in_same_turn_is_refused():
    q = quote()
    assert "not confirmed yet" in agent.confirm_reservation(q["quote_id"])["error"]
    assert db.availability(1, DAY)["booked"] == ["Nothing booked"]


def test_confirm_in_next_turn_books():
    q = quote()
    next_turn()
    booked = agent.confirm_reservation(q["quote_id"])
    assert booked["status"] == "confirmed" and booked["confirmation_code"].startswith("PR-")
    assert db.availability(1, DAY)["booked"] == ["1:00 PM - 4:00 PM"]
    assert "Nothing is waiting" in agent.confirm_reservation(q["quote_id"])["error"]  # no double booking


def test_quote_ids_stay_unique_after_confirming():
    first = quote()["quote_id"]
    next_turn()
    agent.confirm_reservation(first)
    say("also 5 PM to 6 PM please")
    assert quote(start_time="5 PM", end_time="6 PM")["quote_id"] != first


def test_slot_taken_between_quote_and_confirm():
    say("and the same for Sam Park, sam@example.com")
    q1, q2 = quote(), quote(name="Sam Park", email="sam@example.com")
    next_turn()
    agent.confirm_reservation(q1["quote_id"])
    assert "already booked" in agent.confirm_reservation(q2["quote_id"])["error"]


def test_cancel_needs_a_later_turn():
    q = quote()
    next_turn()
    code = agent.confirm_reservation(q["quote_id"])["confirmation_code"]
    next_turn()
    agent.request_cancellation(code)
    assert "not confirmed yet" in agent.confirm_cancellation(code)["error"]
    next_turn()
    assert agent.confirm_cancellation(code)["status"] == "cancelled"
    assert db.availability(1, DAY)["booked"] == ["Nothing booked"]


@pytest.mark.parametrize("ref,fid", [
    (1, 1), ("1", 1), ("Pavilion B", 2), ("pavilion b", 2), ("Tennis Court 2", 5),
    ("basketball court", 6), ("meeting room", 8), ("Pavilion A at Riverside Park", 1), ("Pavilion B (Riverside Park)", 2),
])
def test_resolve_facility(ref, fid):
    assert db.resolve_facility(ref) == fid


@pytest.mark.parametrize("ref,message", [("pavilion", "several"), ("tennis court", "several"), ("pool", "No facility")])
def test_resolve_facility_rejects(ref, message):
    with pytest.raises(db.BookingError, match=message):
        db.resolve_facility(ref)


def test_reset_from_older_clients_is_accepted_and_changes_nothing():
    quote()
    assert agent.invoke({"reset": True})["result"] == "New conversation started."
    assert not nothing_pending()


@pytest.mark.parametrize("overrides,message", [
    ({"email": "johndoe@example.com"}, "email address"),
    ({"name": "John Doe"}, "name"),
    ({"party_size": 20}, "party size"),
    ({"facility": "Meeting Room"}, "never asked for Meeting Room"),
    ({"start_time": "10 AM"}, "not what the user asked"),
    ({"end_time": "6 PM"}, "not what the user asked"),
])
def test_invented_details_are_refused(overrides, message):
    assert message in quote(**overrides)["error"]
    assert nothing_pending()


def test_facility_offered_earlier_by_agent_is_allowed():
    messages().clear()
    say("I need a pavilion")
    say("Pavilion B is free all day. Would you like it?", role="assistant")
    say("Yes, from 1 PM to 4 PM for Jordan Lee, jordan@example.com, 25 people")
    assert "quote_id" in quote(facility="Pavilion B")


def test_weekday_must_match():
    messages().clear()
    say("Book Pavilion A next Saturday 1 PM to 4 PM for Jordan Lee, jordan@example.com, 25 people")
    saturday = date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)
    assert "is a Sunday" in quote(date=(saturday + timedelta(days=1)).isoformat())["error"]
    assert "quote_id" in quote(date=saturday.isoformat())


def test_weekday_checked_even_after_earlier_tomorrow_question():
    messages().clear()
    say("Is Tennis Court 1 free tomorrow morning?")
    say("Book Pavilion A next Saturday 1 PM to 4 PM for Jordan Lee, jordan@example.com, 25 people")
    saturday = date.today() + timedelta(days=(5 - date.today().weekday()) % 7 or 7)
    sunday = saturday + timedelta(days=1)
    if sunday != date.today() + timedelta(days=1):  # unless Sunday happens to be "tomorrow"
        assert "is a Sunday" in quote(date=sunday.isoformat())["error"]
