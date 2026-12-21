# Tasks: Long-Term Memory

**Input**: [plan.md](plan.md), [data-model.md](data-model.md), [contracts/invocations.md](contracts/invocations.md)

**Depends on**: spec 001 tasks T001-T008.

## Phase 1: Foundation

- [x] T001 `resident_profiles` table in `memory.py`; `reservations.resident_id` column added in `db.init_db()`
      when missing; `db.make_reservation(..., resident_id=None)`
- [x] T002 `memory.py`: get, save and forget profile; `habits(resident_id)`; `about_resident(resident_id)` text

## Phase 2: User Story 1 - remember my details with permission (P1)

- [x] T003 [US1] `confirm_reservation` records the resident and, when no profile is saved, creates a
      `profile` pending action from the booking and returns `offer_to_remember`
- [x] T004 [US1] Tools `request_save_details(name, email)` (grounded in the resident's text) and
      `confirm_save_details()` (later turn only)
- [x] T005 [US1] "About this resident" block in the system prompt; remembered details count as grounded
- [x] T006 [P] [US1] Tests: offer after booking, same-turn refusal, later-turn save, invented details refused,
      saved details accepted by the grounding check

## Phase 3: User Story 3 - see and erase (P1)

- [x] T007 [US3] Tools `what_do_you_remember`, `request_forget_me`, `confirm_forget_me`; actions `memory`, `forget`
- [x] T008 [US3] UI "Remembered" panel with **Forget me**
- [x] T009 [P] [US3] Tests: forget erases profile and habits, keeps bookings, two-step in chat

## Phase 4: User Story 2 - "my usual" (P2)

- [x] T010 [US2] Habits in the prompt block; prompt rule for "my usual"
- [x] T011 [P] [US2] Tests: threshold of two, cancelled bookings ignored, ties to most recent, other
      residents' bookings ignored

## Phase 5: Polish

- [x] T012 README and roadmap status; run quickstart.md against the local model

## Results (2026-12-20)

- Tests cover permission, grounding, habits (threshold, ties, cancelled, other residents), forget, and
  ownership.
- Quickstart against `qwen2.5:3b`:
  - Steps 2 and 3: passed, but needed retries. The details were saved only after agreement in a later
    message, and a new conversation produced a quote without asking for name or email.
  - Step 5: passed in a headless browser.
  - Step 4 ("my usual"): covered by tests only, not yet tried with the model.
- Found and fixed while testing:
  - When the resident agreed to the offer, the model called `request_save_details` instead of
    `confirm_save_details`, which made it ask again. Agreeing now saves.
- Known limitation: the 3B model sometimes says details were saved before they are. The panel and
  `what_do_you_remember` always show the truth.
