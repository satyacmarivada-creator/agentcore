"""Parks and recreation reservations agent on AgentCore.

LLM_PROVIDER=ollama (default) -> local model via Ollama, no AWS needed
LLM_PROVIDER=bedrock          -> Amazon Bedrock, needs AWS credentials
"""
import itertools
import os
import re
from datetime import date, timedelta

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent, tool
from strands.hooks import (
    AfterModelCallEvent, AfterToolCallEvent, BeforeModelCallEvent, BeforeToolCallEvent, HookProvider,
)

import db

app = BedrockAgentCoreApp()
db.init_db()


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
TURN = 0          # increases with every user message
PENDING = {}      # key -> (turn it was created, details)
_quote_numbers = itertools.count(1)


def _pending_from_earlier_turn(key: str) -> tuple[dict | None, str | None]:
    if key not in PENDING:
        return None, "Nothing is waiting for confirmation under that id. Start again from the first step."
    turn, details = PENDING[key]
    if turn == TURN:
        return None, ("The user has not confirmed yet. Show them the summary and ask them to confirm. "
                      "Confirmation is only accepted in their next message.")
    return details, None


_TIME_IN_TEXT = re.compile(r"\b(\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)|\d{1,2}:\d{2}|noon)\b", re.I)
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _conversation_text() -> tuple[str, str]:
    """(everything the user typed, what the agent said in earlier turns), lowercased. Tool data is excluded."""
    user, earlier_agent, last_user = [], [], 0
    msgs = agent.messages
    for i, m in enumerate(msgs):
        if m["role"] == "user" and any("text" in c for c in m["content"]):
            last_user = i
    for i, m in enumerate(msgs):
        texts = [c["text"] for c in m["content"] if "text" in c]
        if m["role"] == "user":
            user += texts
        elif i < last_user:
            earlier_agent += texts
    return " ".join(user).lower(), " ".join(earlier_agent).lower()


def check_grounded(facility_id: int, day: str, start_hour: int, end_hour: int,
                   name: str, email: str, party_size: int) -> None:
    """Refuse quotes containing details the user never gave. Small models invent emails, names and facilities."""
    user, earlier_agent = _conversation_text()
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
    quote_id = f"Q{next(_quote_numbers)}"
    PENDING[quote_id] = (TURN, args)
    return {"quote_id": quote_id, **summary, "status": "NOT BOOKED YET - ask the user to confirm"}


@tool
def confirm_reservation(quote_id: str) -> dict:
    """Step 2 of booking: book a quoted reservation. Only call this after the user has said yes to the quote.

    Args:
        quote_id: The quote_id returned by quote_reservation, e.g. "Q1".
    """
    args, problem = _pending_from_earlier_turn(quote_id.strip().upper())
    if problem:
        return {"error": problem}
    try:
        booked = db.make_reservation(**args)
    except db.BookingError as e:
        return {"error": str(e)}
    del PENDING[quote_id.strip().upper()]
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
    PENDING["cancel:" + code] = (TURN, {"code": code})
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
    del PENDING["cancel:" + code]
    return cancelled


TOOLS = [list_facilities, check_availability, quote_reservation, confirm_reservation,
         find_reservations, request_cancellation, confirm_cancellation]


def system_prompt() -> str:
    today = date.today()
    # A ready-made calendar: small models are unreliable at date arithmetic, so they look dates up instead.
    calendar = "\n".join(
        f"  {d:%A %B} {d.day}: {d.isoformat()}" + (" (today)" if i == 0 else " (tomorrow)" if i == 1 else "")
        for i, d in enumerate(today + timedelta(days=n) for n in range(15))
    )
    return f"""You are the reservations assistant for the city Parks and Recreation department.
You help residents find park facilities (picnic pavilions, sports fields, courts, community center rooms),
check availability, make reservations, look up reservations and cancel them.

Today is {today:%A}, {today.isoformat()}. Use this calendar for dates like "tomorrow" or "next Saturday";
the first date with that weekday after today is the one meant. Never calculate dates yourself.
{calendar}
Facilities (refer to them by name; there are no others):
{db.catalog()}

Facilities can be booked in whole hours between {db.fmt_hour(db.OPEN_HOUR)} and {db.fmt_hour(db.CLOSE_HOUR)}.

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


tracer = Tracer()
agent = Agent(model=build_model(), tools=TOOLS, system_prompt=system_prompt(), hooks=[tracer])


@app.entrypoint
def invoke(payload):
    global TURN
    if payload.get("reset"):  # start a new conversation
        agent.messages.clear()
        PENDING.clear()
        return {"result": "New conversation started.", "trace": []}
    TURN += 1
    tracer.steps = []
    agent.system_prompt = system_prompt()  # keeps "today" correct on a long-running server
    result = agent(payload.get("prompt", "Hello"))
    return {"result": str(result), "trace": tracer.steps}


if __name__ == "__main__":
    app.run()  # serves POST /invocations and GET /ping on :8080
