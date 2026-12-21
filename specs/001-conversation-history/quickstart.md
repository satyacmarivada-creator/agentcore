# Quickstart: validate conversation history

Prerequisites: the agent running (`python agent.py`), Ollama with `qwen2.5:3b`, and the UI (`npm run dev`).

1. **Tests**: `python -m pytest tests` passes without Ollama.
2. **Private conversations**: open the UI in a normal and a private window (two residents). Get a quote in
   the first; say "yes, book it" in the second. Expected: nothing is booked in the second.
3. **Restart**: get a quote, stop and restart `agent.py`, reload the page, say "yes". Expected: the
   conversation is shown again and the booking is confirmed.
4. **History**: click **New chat**, ask something, then pick the first conversation in the sidebar.
   Expected: both are listed, newest first; the first reopens with its messages and traces.
5. **Delete**: delete a conversation. Expected: it disappears; its bookings still show with
   "find my reservations".
6. **Other resident**: call `open` with another resident's id (see [contracts](contracts/invocations.md)).
   Expected: "Conversation not found."
