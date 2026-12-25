"""Spec 003: photo problem reports and voice input. The vision and speech models are replaced by stand-ins."""
import base64
from datetime import timedelta

import pytest

import agent
import db
import media
import memory
from test_agent_tools import (  # noqa: F401
    RESIDENT, fresh_state, messages, next_turn, nothing_pending, say, use_conversation,
)
from test_memory import ScriptedModel

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
BENCH = "A wooden bench with two broken slats; the seat is cracked and unsafe."


def photo(raw=JPEG, media_type="image/jpeg"):
    return {"media_type": media_type, "data": base64.b64encode(raw).decode()}


@pytest.fixture
def scripted(monkeypatch):
    model = ScriptedModel("I can see a broken bench. Which facility is it at?")
    monkeypatch.setattr(agent, "MODEL", model)
    return model


@pytest.fixture
def vision(monkeypatch):
    calls = []

    def describe(raw):
        calls.append(raw)
        return BENCH
    monkeypatch.setattr(media, "describe_photo", describe)
    return calls


def photo_message(description=BENCH):
    """A resident message with a photo block, as chat() builds it."""
    messages().append({"role": "user", "content": [{"text": "Here is a photo."},
                                                    {"text": f"{agent.PHOTO_MARK} {description}"}]})


def table_count(table):
    with db.connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ---------- Checking photos ----------

def test_photo_types_are_read_from_the_bytes():
    assert media.check_photo(photo(PNG, "image/jpeg"))[1] == "image/png"
    with pytest.raises(media.MediaError, match="JPEG, PNG or WebP"):
        media.check_photo(photo(b"%PDF-1.7 not a photo", "image/jpeg"))
    with pytest.raises(media.MediaError, match="could not be read"):
        media.check_photo({"data": "not base64!!"})


def test_photo_over_the_size_limit_is_refused(monkeypatch):
    monkeypatch.setattr(media, "MAX_PHOTO_MB", 0.0001)
    with pytest.raises(media.MediaError, match="MB or smaller"):
        media.check_photo(photo())


def test_bad_photo_is_refused_and_nothing_is_stored(scripted, vision):
    result = agent.invoke({"resident_id": RESIDENT, "prompt": "look", "photo": photo(b"GIF89a....")})
    assert result == {"error": "Photos must be JPEG, PNG or WebP."}
    assert table_count("photos") == 0 and vision == [] and scripted.seen == []


# ---------- User story 1: chat with a photo ----------

def test_photo_is_stored_described_and_given_to_the_model(scripted, vision):
    result = agent.invoke({"resident_id": RESIDENT, "prompt": "This bench at Pavilion B is broken",
                           "photo": photo()})
    assert result["trace"][0].startswith("PHOTO described <- 'A wooden bench")
    last_user = [m for m in scripted.seen[-1] if m["role"] == "user"][-1]
    texts = [c["text"] for c in last_user["content"]]
    assert texts == ["This bench at Pavilion B is broken", f"{agent.PHOTO_MARK} {BENCH}"]
    assert vision == [JPEG]
    opened = agent.invoke({"action": "open", "resident_id": RESIDENT, "conversation_id": result["conversation_id"]})
    assert opened["messages"][0]["photo"] == "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()
    assert "photo" not in opened["messages"][1]


def test_photo_without_text_gets_a_default_prompt(scripted, vision):
    result = agent.invoke({"resident_id": RESIDENT, "photo": photo()})
    assert result["title"] == "Here is a photo."


def test_vision_model_unavailable_still_answers(scripted, monkeypatch):
    def broken(raw):
        raise media.MediaUnavailable("qwen2.5vl:3b: model not found")
    monkeypatch.setattr(media, "describe_photo", broken)
    result = agent.invoke({"resident_id": RESIDENT, "prompt": "broken bench", "photo": photo()})
    assert result["trace"][0] == "PHOTO not described <- qwen2.5vl:3b: model not found"
    last_user = [m for m in scripted.seen[-1] if m["role"] == "user"][-1]
    assert "cannot be looked at right now" in last_user["content"][1]["text"]
    assert result["result"]


def test_photos_are_only_returned_to_their_resident(scripted, vision):
    cid = agent.invoke({"resident_id": RESIDENT, "prompt": "bench", "photo": photo()})["conversation_id"]
    assert agent.invoke({"action": "open", "resident_id": "someone-else", "conversation_id": cid}) == \
        {"error": "Conversation not found."}


# ---------- User story 1: filing a report takes two steps ----------

def test_report_needs_a_facility_the_resident_typed():
    use_conversation(RESIDENT)
    photo_message("Graffiti on the wall of Pavilion B.")  # the photo text names a facility; it does not count
    result = agent.request_problem_report("Pavilion B", "graffiti on the wall")
    assert "has not said which facility" in result["error"]
    assert "no facility called" in agent.request_problem_report("Pavilion Z", "graffiti")["error"]
    assert nothing_pending()


def test_report_problem_must_come_from_the_resident_or_the_photo():
    use_conversation(RESIDENT)
    say("There is a problem at Pavilion B")
    assert "Describe the problem" in agent.request_problem_report("Pavilion B", "flooded parking lot")["error"]
    assert nothing_pending()


def test_report_is_filed_only_after_a_later_confirmation_with_the_photo(scripted, vision):
    cid = agent.invoke({"resident_id": RESIDENT, "prompt": "This bench at Pavilion B is broken",
                        "photo": photo()})["conversation_id"]
    use_conversation(RESIDENT, cid)
    say("This bench at Pavilion B is broken")
    preview = agent.request_problem_report("Pavilion B", "Bench with broken slats, unsafe to sit on")
    assert preview["status"].startswith("NOT FILED") and preview["photo_attached"] is True
    assert "not confirmed yet" in agent.confirm_problem_report()["error"]
    assert table_count("problem_reports") == 0
    next_turn()
    filed = agent.confirm_problem_report()
    assert filed["report_code"].startswith("MR-") and filed["status"] == "open"
    stored = memory.get_report(filed["report_code"])
    assert stored["facility_id"] == db.resolve_facility("Pavilion B") and stored["photo_id"]
    assert stored["resident_id"] == RESIDENT
    assert "Nothing is waiting" in agent.confirm_problem_report()["error"]  # filed once


def test_report_in_words_only_has_no_photo():
    use_conversation(RESIDENT)
    say("The trash bin at Tennis Court 1 is overflowing")
    preview = agent.request_problem_report("Tennis Court 1", "Overflowing trash bin")
    assert preview["photo_attached"] is False
    next_turn()
    assert memory.get_report(agent.confirm_problem_report()["report_code"])["photo_id"] is None


def test_report_preview_expires(monkeypatch):
    use_conversation(RESIDENT)
    say("The trash bin at Tennis Court 1 is overflowing")
    agent.request_problem_report("Tennis Court 1", "Overflowing trash bin")
    real_now = memory._now
    monkeypatch.setattr(memory, "_now", lambda: real_now() + timedelta(minutes=memory.QUOTE_MINUTES + 1))
    next_turn()
    assert "expired" in agent.confirm_problem_report()["error"]
    assert table_count("problem_reports") == 0


# ---------- Deleting photos ----------

def test_deleting_a_conversation_deletes_its_photos_but_keeps_reported_ones(scripted, vision):
    kept = agent.invoke({"resident_id": RESIDENT, "prompt": "This bench at Pavilion B is broken",
                         "photo": photo()})["conversation_id"]
    use_conversation(RESIDENT, kept)
    say("This bench at Pavilion B is broken")
    agent.request_problem_report("Pavilion B", "broken bench")
    next_turn()
    code = agent.confirm_problem_report()["report_code"]
    other = agent.invoke({"resident_id": RESIDENT, "prompt": "just a photo", "photo": photo(PNG)})["conversation_id"]
    assert table_count("photos") == 2
    agent.invoke({"action": "delete", "resident_id": RESIDENT, "conversation_id": other})
    agent.invoke({"action": "delete", "resident_id": RESIDENT, "conversation_id": kept})
    assert table_count("photos") == 1 and memory.get_report(code)["photo_id"]


def test_expired_conversations_take_their_photos(scripted, vision):
    agent.invoke({"resident_id": RESIDENT, "prompt": "photo", "photo": photo()})
    memory.purge_old(days=-1)
    assert table_count("photos") == 0


def test_forget_me_removes_the_resident_from_reports():
    use_conversation(RESIDENT)
    say("The trash bin at Tennis Court 1 is overflowing")
    agent.request_problem_report("Tennis Court 1", "Overflowing trash bin")
    next_turn()
    code = agent.confirm_problem_report()["report_code"]
    memory.forget_resident(RESIDENT)
    assert memory.get_report(code)["resident_id"] is None


# ---------- User story 2: voice ----------

def test_transcribe_returns_text_and_stores_nothing(monkeypatch):
    heard = []

    def fake(raw, hint=""):
        heard.append(raw)
        assert "Tennis Court 1" in hint  # facility names help Whisper spell them
        return "Is Tennis Court 1 free tomorrow morning?"
    monkeypatch.setattr(media, "transcribe", fake)
    before = {t: table_count(t) for t in ("chat_messages", "conversations", "photos", "agent_messages")}
    audio = {"media_type": "audio/webm", "data": base64.b64encode(b"\x1aE\xdf\xa3 fake webm").decode()}
    assert agent.invoke({"action": "transcribe", "resident_id": RESIDENT, "audio": audio}) == \
        {"text": "Is Tennis Court 1 free tomorrow morning?"}
    assert heard == [b"\x1aE\xdf\xa3 fake webm"]
    assert {t: table_count(t) for t in before} == before


def test_transcribe_refuses_large_or_missing_audio(monkeypatch):
    monkeypatch.setattr(media, "MAX_AUDIO_MB", 0.00001)
    audio = {"data": base64.b64encode(b"x" * 100).decode()}
    assert "MB or smaller" in agent.invoke({"action": "transcribe", "audio": audio})["error"]
    assert "empty" in agent.invoke({"action": "transcribe"})["error"]


def test_transcribe_unavailable(monkeypatch):
    def broken(raw, hint=""):
        raise media.MediaUnavailable("no model")
    monkeypatch.setattr(media, "transcribe", broken)
    audio = {"data": base64.b64encode(b"audio").decode()}
    assert agent.invoke({"action": "transcribe", "audio": audio}) == \
        {"error": "Speech-to-text is not available right now."}


def test_report_tools_are_offered_and_explained():
    names = [t.tool_name for t in agent.TOOLS]
    assert "request_problem_report" in names and "confirm_problem_report" in names
    assert "Shall I file it?" in agent.system_prompt(RESIDENT)
