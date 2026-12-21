"""Spec 002: details remembered only with permission, habits from real bookings, and forgetting. No LLM needed."""
from datetime import date, timedelta

import agent
import db
import memory
from test_agent_tools import (  # noqa: F401
    DAY, RESIDENT, fresh_state, messages, next_turn, quote, say, use_conversation,
)


def book_and_confirm():
    q = quote()
    next_turn()
    return agent.confirm_reservation(q["quote_id"])


def booking(resident, days_ahead, facility_id=1, start=13, end=16, party=25, email="jordan@example.com"):
    day = (date.today() + timedelta(days=days_ahead)).isoformat()
    return db.make_reservation(facility_id, day, start, end, "Jordan Lee", email, party, resident_id=resident)


# ---------- User story 1: remember my details, with permission ----------

def test_booking_offers_to_remember_and_saves_only_in_a_later_message():
    booked = book_and_confirm()
    assert "offer_to_remember" in booked
    assert "not confirmed yet" in agent.confirm_save_details()["error"]
    assert memory.get_profile(RESIDENT) is None
    next_turn()
    assert agent.confirm_save_details()["status"] == "remembered"
    assert memory.get_profile(RESIDENT)["email"] == "jordan@example.com"
    assert memory.get_profile(RESIDENT)["name"] == "Jordan Lee"


def test_declined_offer_saves_nothing():
    book_and_confirm()
    next_turn()  # the resident says "no thanks"; the model does not call confirm_save_details
    assert memory.get_profile(RESIDENT) is None


def test_no_offer_when_details_are_already_saved():
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    assert "offer_to_remember" not in book_and_confirm()


def test_request_to_remember_typed_details():
    say("Please remember me: Sam Park, sam@example.com")
    assert agent.request_save_details("Sam Park", "sam@example.com")["status"].startswith("NOT SAVED")
    assert "not confirmed yet" in agent.confirm_save_details()["error"]
    next_turn()
    assert agent.confirm_save_details()["email"] == "sam@example.com"


def test_agreeing_to_the_offer_through_request_save_details_saves_once():
    book_and_confirm()
    next_turn()  # "yes, please remember me": the model calls step 1 instead of step 2
    assert agent.request_save_details("Jordan Lee", "jordan@example.com")["status"] == "remembered"
    assert memory.get_profile(RESIDENT)["name"] == "Jordan Lee"


def test_details_the_resident_never_typed_are_not_remembered():
    assert "Only details the user typed" in agent.request_save_details("John Doe", "johndoe@example.com")["error"]
    assert "Only details the user typed" in agent.request_save_details("Jordan Lee", "other@example.com")["error"]


def test_remembered_details_count_as_given_in_a_new_conversation():
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    use_conversation(RESIDENT)
    say("Book Pavilion A from 1 PM to 4 PM for 25 people")
    assert "quote_id" in quote()
    memory.forget_resident(RESIDENT)
    assert "email address" in quote()["error"]


def test_prompt_shows_what_is_remembered():
    assert "Nothing yet." in agent.system_prompt(RESIDENT)
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    assert "- Email: jordan@example.com" in agent.system_prompt(RESIDENT)


# ---------- User story 2: "my usual" ----------

def test_habits_need_two_confirmed_bookings():
    booking(RESIDENT, 3)
    assert memory.habits(RESIDENT) is None
    booking(RESIDENT, 4)
    assert memory.habits(RESIDENT) == {"bookings": 2, "usual_facility": "Pavilion A",
                                       "usual_time": "1:00 PM - 4:00 PM", "usual_party_size": 25}


def test_cancelled_and_other_residents_bookings_do_not_count():
    booking(RESIDENT, 3)
    db.cancel_reservation(booking(RESIDENT, 4)["confirmation_code"])
    booking("resident-2", 5)
    booking(None, 6)
    assert memory.habits(RESIDENT) is None


def test_ties_go_to_the_most_recent_booking():
    booking(RESIDENT, 3, facility_id=1, party=25)
    booking(RESIDENT, 4, facility_id=2, party=12)
    usual = memory.habits(RESIDENT)
    assert usual["usual_facility"] == "Pavilion B" and usual["usual_party_size"] == 12


def test_my_usual_is_accepted_by_the_grounding_check():
    booking(RESIDENT, 3)
    booking(RESIDENT, 4)
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    use_conversation(RESIDENT)
    weekday = date.fromisoformat(DAY).strftime("%A")
    say(f"Book my usual on {weekday}")
    q = quote(start_time="1:00 PM", end_time="4:00 PM")
    assert q["facility"].startswith("Pavilion A") and q["party_size"] == 25 and q["email"] == "jordan@example.com"
    assert "party size" in quote(party_size=30)["error"]


def test_confirmed_booking_is_linked_to_the_resident():
    book_and_confirm()
    with db.connect() as conn:
        assert conn.execute("SELECT resident_id FROM reservations").fetchone()[0] == RESIDENT


# ---------- User story 3: see and erase ----------

def test_what_do_you_remember():
    assert "Nothing is remembered" in agent.what_do_you_remember()["result"]
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    assert agent.what_do_you_remember()["saved_details"]["name"] == "Jordan Lee"


def test_forget_me_takes_two_steps_and_keeps_bookings():
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    booking(RESIDENT, 3)
    booking(RESIDENT, 4)
    assert agent.request_forget_me()["status"].startswith("NOT ERASED")
    assert "not confirmed yet" in agent.confirm_forget_me()["error"]
    next_turn()
    assert agent.confirm_forget_me()["status"] == "erased"
    assert memory.get_profile(RESIDENT) is None and memory.habits(RESIDENT) is None
    assert len(db.find_reservations("jordan@example.com")) == 2


def test_forget_me_with_nothing_remembered():
    assert "Nothing is remembered" in agent.request_forget_me()["result"]


def test_memory_and_forget_actions_are_per_resident():
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    assert agent.invoke({"action": "memory", "resident_id": "resident-2"}) == {"profile": None, "habits": None}
    assert agent.invoke({"action": "memory", "resident_id": RESIDENT})["profile"]["name"] == "Jordan Lee"
    assert agent.invoke({"action": "forget", "resident_id": RESIDENT}) == {"forgotten": True}
    assert agent.invoke({"action": "memory", "resident_id": RESIDENT})["profile"] is None


def test_deleting_a_conversation_keeps_remembered_details():
    memory.save_profile(RESIDENT, "Jordan Lee", "jordan@example.com")
    memory.delete_conversation(RESIDENT, agent.CURRENT.conversation_id)
    assert memory.get_profile(RESIDENT) is not None
