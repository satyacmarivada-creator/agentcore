"""Spec 001: per-resident conversations, restarts, expiry, history, deletion and retention. No LLM needed."""
from datetime import datetime, timedelta, timezone

import pytest
from strands import Agent
from strands.models import Model
from strands.session.repository_session_manager import RepositorySessionManager

import agent
import db
import memory
from test_agent_tools import RESIDENT, fresh_state, next_turn, nothing_pending, quote, use_conversation  # noqa: F401


class ScriptedModel(Model):
    """Stands in for the LLM: answers every message with fixed text, so chat() runs end to end offline."""

    def __init__(self, reply="Happy to help."):
        self.reply, self.seen = reply, []

    def update_config(self, **kwargs):
        pass

    def get_config(self):
        return {}

    async def structured_output(self, *args, **kwargs):
        raise NotImplementedError

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        self.seen.append(list(messages))
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockDelta": {"delta": {"text": self.reply}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "end_turn"}}


@pytest.fixture
def scripted(monkeypatch):
    model = ScriptedModel()
    monkeypatch.setattr(agent, "MODEL", model)
    return model


# ---------- Storage of what the model sees ----------

def test_session_repository_restores_messages_into_a_new_agent():
    repo, cid = memory.SQLiteSessionRepository(), "conv-1"
    first = Agent(model=ScriptedModel(), agent_id="a", session_manager=RepositorySessionManager(
        session_id=cid, session_repository=repo))
    for m in [{"role": "user", "content": [{"text": "hi"}]}, {"role": "assistant", "content": [{"text": "hello"}]}]:
        first.messages.append(m)
        first._session_manager.append_message(m, first)
    restored = Agent(model=ScriptedModel(), agent_id="a", session_manager=RepositorySessionManager(
        session_id=cid, session_repository=repo))
    assert [m["content"][0]["text"] for m in restored.messages] == ["hi", "hello"]


# ---------- User story 1: private conversations ----------

def test_quote_cannot_be_confirmed_from_another_residents_conversation():
    q = quote()
    use_conversation("resident-2")
    next_turn()
    assert "Nothing is waiting" in agent.confirm_reservation(q["quote_id"])["error"]
    assert db.find_reservations("jordan@example.com") == []


def test_quote_cannot_be_confirmed_from_a_new_conversation_of_the_same_resident():
    q = quote()
    use_conversation(RESIDENT)
    next_turn()
    assert "Nothing is waiting" in agent.confirm_reservation(q["quote_id"])["error"]


def test_cancellation_cannot_be_confirmed_from_another_conversation():
    q = quote()
    next_turn()
    code = agent.confirm_reservation(q["quote_id"])["confirmation_code"]
    agent.request_cancellation(code)
    use_conversation("resident-2")
    next_turn()
    assert "Nothing is waiting" in agent.confirm_cancellation(code)["error"]


def test_chat_keeps_conversations_apart(scripted):
    a = agent.chat("resident-a", None, "Is Pavilion A free on Saturday?")
    b = agent.chat("resident-b", None, "Is Tennis Court 1 free on Saturday?")
    agent.chat("resident-b", b["conversation_id"], "and Sunday?")
    texts = [c["content"][0]["text"] for c in scripted.seen[-1] if c["role"] == "user"]
    assert texts == ["Is Tennis Court 1 free on Saturday?", "and Sunday?"]
    assert a["conversation_id"] != b["conversation_id"]


def test_chat_refuses_someone_elses_conversation(scripted):
    a = agent.chat("resident-a", None, "hello")
    assert agent.chat("resident-b", a["conversation_id"], "hi")["error"] == "Conversation not found."


# ---------- User story 2: survives restarts ----------

def test_chat_history_survives_a_restart(scripted):
    first = agent.chat(RESIDENT, None, "Is Pavilion A free on Saturday?")
    # A restart: nothing is kept in memory except the database. chat() builds a new agent from storage.
    agent.chat(RESIDENT, first["conversation_id"], "What about Sunday?")
    texts = [c["content"][0]["text"] for c in scripted.seen[-1]]
    assert texts == ["Is Pavilion A free on Saturday?", "Happy to help.", "What about Sunday?"]


def test_pending_quote_survives_a_restart():
    q = quote()
    use_conversation(RESIDENT, agent.CURRENT.conversation_id)  # new process, same conversation, next message
    assert agent.confirm_reservation(q["quote_id"])["status"] == "confirmed"


def test_expired_quote_is_refused(monkeypatch):
    monkeypatch.setattr(memory, "QUOTE_MINUTES", -1)
    q = quote()
    next_turn()
    assert "expired" in agent.confirm_reservation(q["quote_id"])["error"]
    assert db.find_reservations("jordan@example.com") == [] and nothing_pending()


# ---------- User story 3: list and reopen ----------

def test_list_is_newest_first_and_hides_empty_conversations(scripted):
    old = agent.chat(RESIDENT, None, "first question")
    new = agent.chat(RESIDENT, None, "second question")
    memory.start_conversation(RESIDENT)  # opened, nothing sent
    listed = agent.invoke({"action": "list", "resident_id": RESIDENT})["conversations"]
    assert [c["id"] for c in listed] == [new["conversation_id"], old["conversation_id"]]
    assert listed[0]["title"] == "second question"
    assert agent.invoke({"action": "list", "resident_id": "resident-2"})["conversations"] == []


def test_open_returns_messages_with_traces(scripted):
    c = agent.chat(RESIDENT, None, "hello")
    opened = agent.invoke({"action": "open", "resident_id": RESIDENT, "conversation_id": c["conversation_id"]})
    assert [(m["role"], m["text"]) for m in opened["messages"]] == [("user", "hello"), ("assistant", "Happy to help.")]
    assert opened["messages"][1]["trace"] and opened["title"] == "hello"


def test_open_refuses_someone_elses_conversation(scripted):
    c = agent.chat(RESIDENT, None, "hello")
    found = agent.invoke({"action": "open", "resident_id": "resident-2", "conversation_id": c["conversation_id"]})
    assert found == {"error": "Conversation not found."}


def test_long_titles_are_cut_at_a_word():
    title = memory.make_title("I would like to book a picnic pavilion for my daughter's birthday party next month")
    assert len(title) <= memory.TITLE_LENGTH + 3 and title.endswith("...") and " " in title


# ---------- User story 4: delete, and retention ----------

def test_delete_removes_everything_but_keeps_bookings(scripted):
    cid = agent.CURRENT.conversation_id
    q = quote()
    next_turn()
    agent.confirm_reservation(q["quote_id"])
    memory.add_message(cid, "user", "Book Pavilion A")
    assert agent.invoke({"action": "delete", "resident_id": "resident-2", "conversation_id": cid})["error"]
    assert agent.invoke({"action": "delete", "resident_id": RESIDENT, "conversation_id": cid}) == {"deleted": True}
    assert memory.get_conversation(RESIDENT, cid) is None and memory.get_messages(cid) == [] and nothing_pending()
    assert len(db.find_reservations("jordan@example.com")) == 1


def test_conversations_older_than_retention_are_deleted(scripted):
    c = agent.chat(RESIDENT, None, "hello")
    old = (datetime.now(timezone.utc) - timedelta(days=memory.RETENTION_DAYS + 1)).isoformat()
    with db.connect() as conn:
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (old, c["conversation_id"]))
    assert agent.invoke({"action": "list", "resident_id": RESIDENT})["conversations"] == []
    assert memory.get_messages(c["conversation_id"]) == []


def test_reset_and_unknown_actions():
    assert agent.invoke({"reset": True})["result"] == "New conversation started."
    assert "Unknown action" in agent.invoke({"action": "nope"})["error"]


def test_empty_model_answer_gets_a_fallback_and_is_not_kept_in_the_history(scripted):
    scripted.reply = ""
    r = agent.chat(RESIDENT, None, "Yes, book it")
    assert r["result"] == agent.FALLBACK_REPLY and any("EMPTY" in t for t in r["trace"])
    scripted.reply = "Booked."
    agent.chat(RESIDENT, r["conversation_id"], "Yes, book this reservation")
    history = [(m["role"], m["content"][0].get("text")) for m in scripted.seen[-1]]
    assert history == [("user", "Yes, book it"), ("assistant", agent.FALLBACK_REPLY),
                       ("user", "Yes, book this reservation")]


def test_local_model_does_not_see_narration_next_to_earlier_tool_calls(scripted):
    r = agent.chat(RESIDENT, None, "hello")
    mixed = {"role": "assistant", "content": [{"toolUse": {"toolUseId": "t1", "name": "list_facilities", "input": {}}},
                                              {"text": "Let me look that up."}]}
    result = {"role": "user", "content": [{"toolResult": {"toolUseId": "t1", "status": "success", "content": [{"text": "[]"}]}}]}
    for i, m in enumerate([mixed, result], start=2):
        memory.SQLiteSessionRepository().create_message(
            r["conversation_id"], "reservations", memory.SessionMessage.from_message(m, i))
    agent.chat(RESIDENT, r["conversation_id"], "and now?")
    seen = scripted.seen[-1][2]
    assert seen["role"] == "assistant" and [list(c) for c in seen["content"]] == [["toolUse"]]
    stored = memory.SQLiteSessionRepository().read_message(r["conversation_id"], "reservations", 2)
    assert any("text" in c for c in stored.message["content"])  # storage keeps it
