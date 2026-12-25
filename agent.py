"""Parks and recreation reservations agent on AgentCore.

LLM_PROVIDER=ollama (default) -> local model via Ollama, no AWS needed
LLM_PROVIDER=bedrock          -> Amazon Bedrock, needs AWS credentials
"""
import os
import re
import threading
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent, tool
from strands.hooks import (
    AfterModelCallEvent, AfterToolCallEvent, BeforeModelCallEvent, BeforeToolCallEvent, HookProvider,
)
from strands.session.repository_session_manager import RepositorySessionManager

import db
import media
import memory

app = BedrockAgentCoreApp()
db.init_db()
memory.init_memory()


# ---------- Tools: the only way the agent can read or change reservations ----------

@tool
def list_facilities(park: str = "", facility_type: str = "") -> list | dict:
    """List reservable park facilities with their id, park, type, capacity, hourly fee and amenities.

    Args:
        park: Optional part of a park name to filter by, e.g. "Riverside". Leave empty for all parks.
        facility_type: Optional type to filter by: "pavilion", "field", "court" or "room". Leave empty for all.
    """
    found = db.list_facilities(park, facility_type)
    return found or {"result": "No facilities match. Call list_facilities with no filters to see all of them."}


@tool
def check_availability(facility: str, date: str) -> dict:
    """Show which hours a facility is free and booked on a date. Call this before making a reservation.

    Args:
        facility: The facility name, e.g. "Pavilion B" or "Tennis Court 1".
        date: The date as YYYY-MM-DD.
    """
    try:
        return db.availability(db.resolve_facility(facility), date)
    except db.BookingError as e:
        return {"error": str(e)}


# Actions that change data take two steps. The first returns a summary; the second only works in a
# LATER user message. So the user always sees the details and confirms before anything is saved,
# even if the model tries to skip asking. This rule is enforced here in code, not just in the prompt.
# Waiting actions are stored per conversation (memory.pending_actions) and expire after QUOTE_MINUTES.

@dataclass
class Context:
    """The conversation the agent is answering right now. Tools read it; set by chat() for each request."""
    resident_id: str
    conversation_id: str
    turn: int          # increases with every resident message in this conversation
    agent: Any         # the Strands agent (anything with .messages)


CURRENT: Context | None = None
_LOCK = threading.Lock()  # one chat request at a time, because tools read CURRENT


def _pending_from_earlier_turn(key: str) -> tuple[dict | None, str | None]:
    waiting = memory.get_pending(CURRENT.conversation_id, key)
    if not waiting:
        return None, "Nothing is waiting for confirmation under that id. Start again from the first step."
    if waiting["expired"]:
        memory.remove_pending(CURRENT.conversation_id, key)
        return None, (f"That expired after {memory.QUOTE_MINUTES} minutes without confirmation. "
                      "Check again and show the user a new summary.")
    if waiting["turn"] == CURRENT.turn:
        return None, ("The user has not confirmed yet. Show them the summary and ask them to confirm. "
                      "Confirmation is only accepted in their next message.")
    return waiting["details"], None


_TIME_IN_TEXT = re.compile(r"\b(\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)|\d{1,2}:\d{2}|noon)\b", re.I)
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _remembered_text() -> str:
    """Details remembered with the resident's permission (spec 002). They count as given by the resident."""
    profile, usual = memory.get_profile(CURRENT.resident_id), memory.habits(CURRENT.resident_id)
    parts = [profile["name"], profile["email"]] if profile else []
    if usual:
        parts += [usual["usual_facility"], usual["usual_time"], f"party of {usual['usual_party_size']}"]
    return " ".join(parts)


PHOTO_MARK = "[Photo from the resident]"


def _typed_text() -> tuple[str, str]:
    """(everything the user typed, what the agent said in earlier turns), lowercased. Tool data is excluded."""
    user, earlier_agent, last_user = [], [], 0
    msgs = CURRENT.agent.messages
    for i, m in enumerate(msgs):
        if m["role"] == "user" and any("text" in c for c in m["content"]):
            last_user = i
    for i, m in enumerate(msgs):
        # Photo descriptions are written by the vision model, not typed by the resident: left out here.
        texts = [c["text"] for c in m["content"] if "text" in c and not c["text"].startswith(PHOTO_MARK)]
        if m["role"] == "user":
            user += texts
        elif i < last_user:
            earlier_agent += texts
    return " ".join(user).lower(), " ".join(earlier_agent).lower()


def check_grounded(facility_id: int, day: str, start_hour: int, end_hour: int,
                   name: str, email: str, party_size: int) -> None:
    """Refuse quotes containing details the user never gave. Small models invent emails, names and facilities."""
    user, earlier_agent = _typed_text()
    user += " " + _remembered_text().lower()
    missing = []
    if email.strip().lower() not in user:
        missing.append("email address")
    if not name.strip() or not all(w in user for w in name.lower().split()):
        missing.append("name")
    if not re.search(rf"\b{party_size}\b", user):
        missing.append("party size")
    if missing:
        raise db.BookingError(
            f"The user has not given their {', '.join(missing)}. Ask the user for it. Never make up details.")
    fname = next(f["name"] for f in db.list_facilities() if f["id"] == facility_id).lower()
    if fname not in user and fname not in earlier_agent:
        raise db.BookingError(f"The user never asked for {fname.title()}. Ask the user which facility they want.")
    said_hours = set()
    for t in _TIME_IN_TEXT.findall(user):
        try:
            said_hours.add(db.parse_time(t))
        except db.BookingError:
            pass
    if start_hour not in said_hours or end_hour not in said_hours:
        raise db.BookingError("Those times are not what the user asked for. Ask the user for the start and end time.")
    said_days = {d for d in _WEEKDAYS if d in user}
    if said_days:  # "today" and "tomorrow" count as the weekdays they stand for
        if "today" in user:
            said_days.add(_WEEKDAYS[date.today().weekday()])
        if "tomorrow" in user:
            said_days.add(_WEEKDAYS[(date.today() + timedelta(days=1)).weekday()])
    weekday = _WEEKDAYS[db._parse_date(day).weekday()]
    if said_days and weekday not in said_days:
        raise db.BookingError(
            f"{day} is a {weekday.title()}, but the user asked for {' or '.join(sorted(d.title() for d in said_days))}. "
            "Use the calendar in your instructions to pick the right date.")


@tool
def quote_reservation(
    facility: str, date: str, start_time: str, end_time: str, name: str, email: str, party_size: int
) -> dict:
    """Step 1 of booking: check a booking request and get a quote with the total fee. Nothing is booked yet.
    Show the summary to the user and ask them to confirm. Then call confirm_reservation in the next turn.

    Args:
        facility: The facility name, e.g. "Pavilion B" or "Tennis Court 1".
        date: The date as YYYY-MM-DD.
        start_time: Start time exactly as the user said it, e.g. "1 PM" or "13:00".
        end_time: End time exactly as the user said it, e.g. "4 PM" or "16:00".
        name: Full name of the person reserving.
        email: Email address of the person reserving.
        party_size: Number of people attending.
    """
    try:
        args = dict(facility_id=db.resolve_facility(facility), day=date, start_hour=db.parse_time(start_time),
                    end_hour=db.parse_time(end_time), name=name, email=email, party_size=party_size)
        check_grounded(**args)
        summary = db.make_reservation(**args, dry_run=True)
    except db.BookingError as e:
        return {"error": str(e)}
    quote_id = f"Q{memory.next_quote_number(CURRENT.conversation_id)}"
    memory.add_pending(CURRENT.conversation_id, quote_id, CURRENT.turn, args)
    return {"quote_id": quote_id, **summary, "status": "NOT BOOKED YET - ask the user to confirm"}


@tool
def confirm_reservation(quote_id: str) -> dict:
    """Step 2 of booking: book a quoted reservation. Only call this after the user has said yes to the quote.

    Args:
        quote_id: The quote_id returned by quote_reservation, e.g. "Q1".
    """
    key = quote_id.strip().upper()
    args, problem = _pending_from_earlier_turn(key)
    if problem:
        return {"error": problem}
    try:
        booked = db.make_reservation(**args, resident_id=CURRENT.resident_id)
    except db.BookingError as e:
        return {"error": str(e)}
    memory.remove_pending(CURRENT.conversation_id, key)
    if not memory.get_profile(CURRENT.resident_id):  # spec 002: offer to remember, saved only if they agree
        memory.add_pending(CURRENT.conversation_id, "profile", CURRENT.turn,
                           {"name": booked["name"], "email": booked["email"]})
        booked["offer_to_remember"] = ("Ask the user whether you should remember this name and email for next "
                                       "time. If they agree in their next message, call confirm_save_details.")
    return booked


@tool
def find_reservations(email: str) -> list | dict:
    """Look up all reservations made with an email address.

    Args:
        email: The email address used when booking.
    """
    return db.find_reservations(email) or {"result": f"No reservations found for {email}."}


@tool
def request_cancellation(confirmation_code: str) -> dict:
    """Step 1 of cancelling: look up a reservation to cancel. Nothing is cancelled yet.
    Show the details to the user and ask them to confirm. Then call confirm_cancellation in the next turn.

    Args:
        confirmation_code: The reservation's confirmation code, e.g. PR-AB12CD.
    """
    code = confirmation_code.strip().upper()
    found = db.get_reservation(code)
    if not found:
        return {"error": f"No reservation found with confirmation code {code}."}
    if found["status"] == "cancelled":
        return {"error": f"Reservation {code} is already cancelled."}
    memory.add_pending(CURRENT.conversation_id, "cancel:" + code, CURRENT.turn, {"code": code})
    return {**found, "status": "NOT CANCELLED YET - ask the user to confirm"}


@tool
def confirm_cancellation(confirmation_code: str) -> dict:
    """Step 2 of cancelling: cancel the reservation. Only call this after the user has said yes.

    Args:
        confirmation_code: The confirmation code passed to request_cancellation.
    """
    code = confirmation_code.strip().upper()
    details, problem = _pending_from_earlier_turn("cancel:" + code)
    if problem:
        return {"error": problem}
    try:
        cancelled = db.cancel_reservation(details["code"])
    except db.BookingError as e:
        return {"error": str(e)}
    memory.remove_pending(CURRENT.conversation_id, "cancel:" + code)
    return cancelled


# ---------- Long-term memory tools (spec 002): saving and erasing also take two steps ----------

@tool
def request_save_details(name: str, email: str) -> dict:
    """Remember the user's name and email for future conversations, when the user asks you to.
    If you offered to remember them earlier and the user now agrees, this saves them.
    Otherwise nothing is saved yet: show the details and ask the user to confirm.

    Args:
        name: The user's full name, exactly as they typed it.
        email: The user's email address, exactly as they typed it.
    """
    offered, problem = _pending_from_earlier_turn("profile")
    if offered and not problem:  # offered in an earlier message, agreed to now: that is the confirmation
        return confirm_save_details()
    user, _ = _typed_text()
    if "@" not in email or email.strip().lower() not in user or not name.strip() \
            or not all(w in user for w in name.lower().split()):
        return {"error": "Only details the user typed can be remembered. Ask the user for their name and email."}
    memory.add_pending(CURRENT.conversation_id, "profile", CURRENT.turn,
                       {"name": name.strip(), "email": email.strip().lower()})
    return {"name": name.strip(), "email": email.strip().lower(), "status": "NOT SAVED YET - ask the user to confirm"}


@tool
def confirm_save_details() -> dict:
    """Save the name and email you offered to remember. Only call this after the user agreed."""
    details, problem = _pending_from_earlier_turn("profile")
    if problem:
        return {"error": problem}
    memory.remove_pending(CURRENT.conversation_id, "profile")
    return {**memory.save_profile(CURRENT.resident_id, details["name"], details["email"]), "status": "remembered"}


@tool
def what_do_you_remember() -> dict:
    """Show exactly what is remembered about the user: saved name and email, and their usual booking."""
    profile, usual = memory.get_profile(CURRENT.resident_id), memory.habits(CURRENT.resident_id)
    if not profile and not usual:
        return {"result": "Nothing is remembered about this user."}
    return {"saved_details": profile or "none", "usual_booking": usual or "not enough bookings yet (needs two)"}


@tool
def request_forget_me() -> dict:
    """Step 1 of erasing everything remembered about the user. Nothing is erased yet. Ask them to confirm."""
    remembered = what_do_you_remember()
    if "result" in remembered:
        return remembered
    memory.add_pending(CURRENT.conversation_id, "forget", CURRENT.turn, {})
    return {"will_erase": remembered, "note": "Bookings are not cancelled.",
            "status": "NOT ERASED YET - ask the user to confirm"}


@tool
def confirm_forget_me() -> dict:
    """Step 2 of erasing everything remembered about the user. Only call this after the user agreed."""
    _, problem = _pending_from_earlier_turn("forget")
    if problem:
        return {"error": problem}
    memory.remove_pending(CURRENT.conversation_id, "forget")
    memory.forget_resident(CURRENT.resident_id)
    return {"status": "erased", "note": "Saved details and usual booking are erased. Bookings are kept."}


# ---------- Problem reports (spec 003): filing also takes two steps ----------

_WORD = re.compile(r"[a-z]{4,}")


@tool
def request_problem_report(facility: str, problem: str) -> dict:
    """Step 1 of reporting a maintenance problem (damage, hazard, mess, graffiti) at a facility.
    Nothing is filed yet: show the user the report and ask them to confirm.

    Args:
        facility: The facility name exactly as the user typed it, e.g. "Pavilion B".
        problem: A short description of the problem, from the user's words and the photo description.
    """
    user, _ = _typed_text()
    try:
        facility_id = db.resolve_facility(facility)
    except db.BookingError:
        return {"error": f"There is no facility called {facility!r}. Ask the user which facility it is."}
    fname = next(f["name"] for f in db.list_facilities() if f["id"] == facility_id)
    if fname.lower() not in user:
        return {"error": "The user has not said which facility this is. Ask them. Do not guess from the photo."}
    known = set(_WORD.findall(user + " " + memory.photo_descriptions(CURRENT.conversation_id).lower()))
    if not problem.strip() or not set(_WORD.findall(problem.lower())) & known:
        return {"error": "Describe the problem using the user's words or the photo description. "
                         "If the problem is unclear, ask the user what is wrong."}
    photo = memory.recent_photo(CURRENT.conversation_id)
    details = {"facility_id": facility_id, "facility": fname, "problem": problem.strip(),
               "photo_id": photo["id"] if photo else None}
    memory.add_pending(CURRENT.conversation_id, "report", CURRENT.turn, details)
    # Status first, so it is visible in the trace, which shortens long results.
    preview = {"status": "NOT FILED YET", "facility": fname, "problem": problem.strip(),
               "photo_attached": bool(photo)}
    if photo and photo["description"]:
        preview["photo_shows"] = photo["description"]
    return {**preview, "next": "Tell the user what the photo shows, show this report (facility, problem, "
                               "photo attached) and ask: Shall I file it?"}


@tool
def confirm_problem_report() -> dict:
    """Step 2 of reporting a problem: file the report shown to the user. Only call this after the user agreed."""
    details, problem = _pending_from_earlier_turn("report")
    if problem:
        return {"error": problem}
    memory.remove_pending(CURRENT.conversation_id, "report")
    filed = memory.file_report(CURRENT.resident_id, CURRENT.conversation_id, details["facility_id"],
                               details["problem"], details["photo_id"])
    return {**filed, "facility": details["facility"], "problem": details["problem"],
            "note": "Give the user the report code. Staff will review the report. "
                    "Residents cannot check report status in this chat yet."}


TOOLS = [list_facilities, check_availability, quote_reservation, confirm_reservation,
         find_reservations, request_cancellation, confirm_cancellation,
         request_save_details, confirm_save_details, what_do_you_remember, request_forget_me, confirm_forget_me,
         request_problem_report, confirm_problem_report]


def system_prompt(resident_id: str = "") -> str:
    today = date.today()
    remembered = memory.about_resident(resident_id) if resident_id else ""
    # A ready-made calendar: small models are unreliable at date arithmetic, so they look dates up instead.
    calendar = "\n".join(
        f"  {d:%A %B} {d.day}: {d.isoformat()}" + (" (today)" if i == 0 else " (tomorrow)" if i == 1 else "")
        for i, d in enumerate(today + timedelta(days=n) for n in range(15))
    )
    return f"""You are the reservations assistant for the city Parks and Recreation department.
You help residents find park facilities (picnic pavilions, sports fields, courts, community center rooms),
check availability, make reservations, look up reservations and cancel them, and report maintenance problems.

Today is {today:%A}, {today.isoformat()}. Use this calendar for dates like "tomorrow" or "next Saturday";
the first date with that weekday after today is the one meant. Never calculate dates yourself.
{calendar}
Facilities (refer to them by name; there are no others):
{db.catalog()}

Facilities can be booked in whole hours between {db.fmt_hour(db.OPEN_HOUR)} and {db.fmt_hour(db.CLOSE_HOUR)}.

What you remember about this resident (saved with their permission):
{remembered or "- Nothing yet."}

Rules:
- Use the tools for all facility, availability and reservation information. Never invent facilities,
  times, fees or confirmation codes.
- Each user message may change the subject. Use the facility the user names in their latest message.
- Booking: collect facility, date, start and end time, name, email and party size. Check availability.
  Call quote_reservation, show the user the quote (facility, date, time, fee) and ask "Shall I book it?".
  Only after the user says yes, call confirm_reservation and give them the confirmation code.
- Pass times to tools exactly as the user said them (e.g. "1 PM").
- Show dates and times exactly as the tools return them.
- To confirm, the user only needs to say yes. Never ask the user for a quote id or confirmation code to confirm.
- If a tool returns an error, explain it plainly and suggest an alternative, such as another time or facility.
- Cancelling: if you know the confirmation code, call request_cancellation right away (otherwise ask for it,
  or look it up with find_reservations). Show the details and ask the user to confirm.
  Only after the user says yes, call confirm_cancellation.
- Remembered details: use the remembered name and email instead of asking again, and show them in the quote.
  If the user says "my usual" or "same as usual", use their usual booking. If there is none, say you do not
  know their usual booking yet and ask for the details.
- If confirm_reservation returns offer_to_remember, ask whether to remember their name and email.
  Only if they agree in their next message, call confirm_save_details.
- If the user asks what you remember, call what_do_you_remember. To forget them, call request_forget_me,
  show what will be erased and ask them to confirm; after they say yes, call confirm_forget_me.
- Photos: a message may contain "[Photo from the resident]" followed by a description of the photo. Tell the
  user briefly what the photo shows. If it shows a problem, offer to report it.
- Reporting a problem: you need the facility, named by the user (ask if they did not say; never guess it from
  the photo), and the problem. Call request_problem_report, show the report (facility, problem, photo attached)
  and ask "Shall I file it?". Only after the user says yes, call confirm_problem_report and give the report code.
- For questions unrelated to parks and recreation, say briefly that you can only help with park reservations.
- Keep answers short and friendly."""


def build_model():
    if os.getenv("LLM_PROVIDER", "ollama") == "bedrock":
        from strands.models import BedrockModel
        return BedrockModel(model_id=os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"))
    from strands.models.ollama import OllamaModel
    return OllamaModel(
        host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        model_id=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
        temperature=0.1,                 # steadier tool use
        options={"num_ctx": 16384},      # Ollama defaults to 4096 tokens, which drops the system prompt mid-chat
    )


# ---------- Tracing: records each step of the agent loop ----------

class Tracer(HookProvider):
    """Records each step of the agent loop: model calls and tool calls."""

    def __init__(self):
        self.steps = []

    def log(self, line):
        self.steps.append(line)
        print("[trace]", line, flush=True)

    def register_hooks(self, registry, **kwargs):
        registry.add_callback(BeforeModelCallEvent, lambda e: self.log("LLM call ->"))
        registry.add_callback(AfterModelCallEvent, self.after_model)
        registry.add_callback(BeforeToolCallEvent, self.before_tool)
        registry.add_callback(AfterToolCallEvent, self.after_tool)

    def after_model(self, e):
        if e.stop_response:
            text = " ".join(c["text"] for c in e.stop_response.message["content"] if "text" in c)
            self.log(f"LLM done  <- stop_reason={e.stop_response.stop_reason} text={text[:80]!r}")
        else:
            self.log(f"LLM error <- {e.exception}")

    def before_tool(self, e):
        found = "" if e.selected_tool else "  (UNKNOWN TOOL)"
        self.log(f"TOOL call -> {e.tool_use['name']}({e.tool_use['input']}){found}")

    def after_tool(self, e):
        out = " ".join(c.get("text", "") for c in e.result.get("content", []))
        self.log(f"TOOL done <- {e.tool_use['name']} status={e.result.get('status')} result={out[:160]!r}")


MODEL = build_model()
FALLBACK_REPLY = "Sorry, I didn't catch that. Could you say it again in a few more words?"
SESSIONS = memory.SQLiteSessionRepository()


def hide_narration_next_to_tool_calls(messages: list) -> None:
    """For local models: drop the text from earlier assistant messages that also call a tool.
    qwen2.5 through Ollama answers with nothing when the history holds such mixed messages (found while recording
    the memory demos). Only the model's view of earlier turns changes; storage and the displayed chat do not."""
    for m in messages:
        if m["role"] == "assistant" and any("toolUse" in c for c in m["content"]):
            m["content"] = [c for c in m["content"] if "text" not in c]


PHOTO_UNAVAILABLE = ("The resident sent a photo, but photos cannot be looked at right now. Tell them, and say "
                     "they can describe the problem in words instead.")


def chat(resident_id: str, conversation_id: str | None, prompt: str, photo: dict | None = None) -> dict:
    """Answer one message in a resident's conversation. The conversation is loaded from and saved to storage."""
    global CURRENT
    if conversation_id and not memory.get_conversation(resident_id, conversation_id):
        return {"error": "Conversation not found."}
    raw = None
    if photo:
        try:
            raw, media_type = media.check_photo(photo)
        except media.MediaError as e:
            return {"error": str(e)}
    conversation_id = conversation_id or memory.start_conversation(resident_id)
    tracer = Tracer()
    content, photo_id = [{"text": prompt}], None
    if raw:
        photo_id = memory.add_photo(conversation_id, resident_id, raw, media_type)
        try:
            description = media.describe_photo(raw)
            memory.set_photo_description(photo_id, description)
            tracer.log(f"PHOTO described <- {description[:160]!r}")
            content.append({"text": f"{PHOTO_MARK} {description}"})
        except media.MediaUnavailable as e:
            tracer.log(f"PHOTO not described <- {str(e)[:160]}")
            content.append({"text": f"{PHOTO_MARK} {PHOTO_UNAVAILABLE}"})  # marked: not the resident's words
    with _LOCK:
        agent = Agent(
            model=MODEL, tools=TOOLS, hooks=[tracer], agent_id="reservations",
            system_prompt=system_prompt(resident_id),  # rebuilt each time: today's date and what is remembered
            session_manager=RepositorySessionManager(session_id=conversation_id, session_repository=SESSIONS),
        )
        if os.getenv("LLM_PROVIDER", "ollama") == "ollama":
            hide_narration_next_to_tool_calls(agent.messages)
        CURRENT = Context(resident_id, conversation_id, memory.next_turn(conversation_id), agent)
        memory.add_message(conversation_id, "user", prompt, photo_id=photo_id)
        try:
            # The model sometimes repeats the photo label; it is for the model only.
            answer = str(agent(content if len(content) > 1 else prompt)).replace(PHOTO_MARK, "").strip()
            if answer in ("", "[blank text]"):  # small local models sometimes return nothing
                tracer.log("EMPTY answer from the model; a fallback reply was shown")
                answer = FALLBACK_REPLY
                # Store the fallback instead of the empty answer, or the model copies the empty answer next time.
                memory.replace_last_reply(conversation_id, agent.agent_id, answer)
        finally:
            CURRENT = None
        memory.add_message(conversation_id, "assistant", answer, tracer.steps)
    title = memory.get_conversation(resident_id, conversation_id)["title"]
    return {"conversation_id": conversation_id, "title": title, "result": answer, "trace": tracer.steps}


@app.entrypoint
def invoke(payload):
    """POST /invocations. See specs/001-conversation-history/contracts/invocations.md."""
    resident = str(payload.get("resident_id") or "guest")
    conversation_id = payload.get("conversation_id")
    action = payload.get("action", "chat")
    if payload.get("reset"):  # older clients: a new conversation simply starts without a conversation_id
        return {"result": "New conversation started.", "trace": []}
    if action == "chat":
        photo = payload.get("photo")
        prompt = payload.get("prompt") or ("Here is a photo." if photo else "Hello")
        return chat(resident, conversation_id, prompt, photo)
    if action == "transcribe":  # spec 003: the audio is turned into text in memory and never stored
        try:
            names = ", ".join(f["name"] for f in db.list_facilities())
            return {"text": media.transcribe(media.check_audio(payload.get("audio")), hint=f"Park facilities: {names}.")}
        except media.MediaError as e:
            return {"error": str(e)}
        except media.MediaUnavailable:
            return {"error": "Speech-to-text is not available right now."}
    if action == "list":
        return {"conversations": memory.list_conversations(resident)}
    if action == "open":
        found = memory.get_conversation(resident, conversation_id or "")
        if not found:
            return {"error": "Conversation not found."}
        return {"conversation_id": found["id"], "title": found["title"], "messages": memory.get_messages(found["id"])}
    if action == "delete":
        if not memory.delete_conversation(resident, conversation_id or ""):
            return {"error": "Conversation not found."}
        return {"deleted": True}
    if action == "memory":
        return {"profile": memory.get_profile(resident), "habits": memory.habits(resident)}
    if action == "forget":
        memory.forget_resident(resident)
        return {"forgotten": True}
    return {"error": f"Unknown action: {action}"}


if __name__ == "__main__":
    app.run()  # serves POST /invocations and GET /ping on :8080
