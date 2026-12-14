"""Booking rules, tested directly against the database layer (no LLM involved)."""
from datetime import date, timedelta

import pytest

import db

DAY = (date.today() + timedelta(days=7)).isoformat()


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def book(**overrides):
    args = dict(facility_id=1, day=DAY, start_hour=10, end_hour=12, name="Alex Rivera",
                email="Alex@Example.com", party_size=20)
    args.update(overrides)
    return db.make_reservation(**args)


def test_sample_facilities_loaded_once():
    count = len(db.list_facilities())
    db.init_db()
    assert count == len(db.FACILITIES) == len(db.list_facilities())


def test_filters():
    assert {f["park"] for f in db.list_facilities(park="riverside")} == {"Riverside Park"}
    assert {f["type"] for f in db.list_facilities(type="courts")} == {"court"}


def test_booking_returns_code_and_fee():
    r = book()
    assert r["confirmation_code"].startswith("PR-")
    assert r["total_fee"] == "$100.00"  # Pavilion A: $50/hour x 2 hours
    assert r["status"] == "confirmed"


def test_availability_reflects_booking():
    assert db.availability(1, DAY)["free"] == ["8:00 AM - 8:00 PM"]
    book()
    a = db.availability(1, DAY)
    assert a["booked"] == ["10:00 AM - 12:00 PM"]
    assert a["free"] == ["8:00 AM - 10:00 AM", "12:00 PM - 8:00 PM"]


def test_dry_run_does_not_save():
    quote = book(dry_run=True)
    assert quote["total_fee"] == "$100.00" and "confirmation_code" not in quote
    assert db.availability(1, DAY)["booked"] == ["Nothing booked"]


@pytest.mark.parametrize("text,hour", [
    ("1 PM", 13), ("1:00 pm", 13), ("1 p.m.", 13), ("13:00", 13), ("13", 13), (13, 13),
    ("noon", 12), ("12 PM", 12), ("12 am", 0), ("8am", 8),
])
def test_parse_time(text, hour):
    assert db.parse_time(text) == hour


@pytest.mark.parametrize("text", ["1:30 PM", "25", "13 PM", "soon"])
def test_parse_time_rejects(text):
    with pytest.raises(db.BookingError):
        db.parse_time(text)


@pytest.mark.parametrize("start,end,ok", [(11, 13, False), (9, 11, False), (8, 10, True), (12, 14, True)])
def test_overlaps_rejected_adjacent_allowed(start, end, ok):
    book()
    if ok:
        book(start_hour=start, end_hour=end)
    else:
        with pytest.raises(db.BookingError, match="already booked"):
            book(start_hour=start, end_hour=end)


@pytest.mark.parametrize("overrides,message", [
    ({"party_size": 61}, "holds up to 60"),
    ({"start_hour": 7}, "whole hours between 8:00 AM and 8:00 PM"),
    ({"start_hour": 19, "end_hour": 21}, "whole hours"),
    ({"start_hour": 12, "end_hour": 12}, "whole hours"),
    ({"day": (date.today() - timedelta(days=1)).isoformat()}, "in the past"),
    ({"day": "next tuesday"}, "not a valid date"),
    ({"email": "not-an-email"}, "valid email"),
    ({"facility_id": 999}, "no facility"),
])
def test_rule_violations(overrides, message):
    with pytest.raises(db.BookingError, match=message):
        book(**overrides)


def test_find_is_case_insensitive_by_email():
    book()
    assert len(db.find_reservations("alex@example.com")) == 1
    assert db.find_reservations("nobody@example.com") == []


def test_cancel_frees_the_slot():
    code = book()["confirmation_code"]
    assert db.cancel_reservation(code.lower())["status"] == "cancelled"
    assert db.availability(1, DAY)["booked"] == ["Nothing booked"]
    book()  # the same slot can be booked again
    with pytest.raises(db.BookingError, match="already cancelled"):
        db.cancel_reservation(code)
