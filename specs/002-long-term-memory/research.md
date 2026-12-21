# Research: Long-Term Memory

## How memory is created

- **Decision**: in code. Habits are SQL over the resident's own confirmed bookings; name and email are
  saved from a confirmed booking or the resident's own text, after agreement in a later message.
- **Rationale**: the local model invented names, emails and party sizes during testing; letting it write
  memory would make those inventions permanent. The constitution (Principles I and II) forbids it.
- **Alternatives**: AgentCore Memory long-term strategies (user preferences, semantic facts, summaries),
  where a model extracts memory records from conversations. Good with a strong model; revisit with
  Claude on Bedrock (roadmap item 1) in its own spec.

## Which bookings belong to a resident

- **Decision**: a new `resident_id` column on `reservations`, set when a booking is confirmed.
- **Rationale**: keying habits on email would let anyone who types someone else's email see that person's
  habits. Bookings made before this change have no resident and do not count.

## Habit rules

- **Decision**: at least two confirmed, not-cancelled bookings; most frequent facility, time range and party
  size; ties go to the most recent booking.

## Using memory in the conversation

- **Decision**: an "About this resident" block in the system prompt, rebuilt at each request; the same text
  is added to the grounding check.
- **Rationale**: small, always correct, nothing for the model to look up. A `what_do_you_remember` tool
  returns the stored values exactly, so the model does not paraphrase from memory.

## Forget me

- **Decision**: delete the profile and clear `resident_id` from the resident's bookings. Bookings stay.
