# Quickstart: validate long-term memory

1. **Tests**: `python -m pytest tests` passes without Ollama.
2. **Permission**: book something. Expected: the assistant offers to remember your name and email. Say yes.
   The "Remembered" panel shows them.
3. **Reuse**: click **New chat** and book again without giving name or email. Expected: the quote shows the
   saved ones.
4. **My usual**: after two matching bookings, in a new chat say "book my usual on Saturday". Expected: the
   quote uses your usual facility, time and party size.
5. **Forget me**: press **Forget me** in the panel and confirm. Expected: the panel is empty; a new chat asks
   for your name and email; your bookings still exist.
