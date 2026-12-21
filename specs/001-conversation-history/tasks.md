# Tasks: Conversation History and Short-Term Memory

**Input**: [plan.md](plan.md), [data-model.md](data-model.md), [contracts/invocations.md](contracts/invocations.md)

Format: `[ID] [P?] [Story] Description`. [P] = can run in parallel (different files).

## Phase 1: Foundation

- [x] T001 Create `memory.py` with the schema from data-model.md and `init_memory()` called at start-up
- [x] T002 Implement `SQLiteSessionRepository` (Strands `SessionRepository`) in `memory.py`
- [x] T003 Implement conversation functions in `memory.py`: start, get (with ownership check), next turn,
      next quote number, add and list displayed messages, list, delete, purge older than `RETENTION_DAYS`
- [x] T004 Implement pending actions in `memory.py`: add, get (turn and expiry), remove
- [x] T005 [P] Tests for the repository round trip and restore into a new agent in `tests/test_memory.py`

## Phase 2: User Stories 1 and 2 - private conversations that survive restarts (P1)

- [x] T006 [US1] In `agent.py`, replace the global agent, `TURN` and `PENDING` with a per-request agent using
      `RepositorySessionManager`, a request context, and pending actions from `memory.py`
- [x] T007 [US1] Grounding check reads the current conversation only
- [x] T008 [US1] Chat action returns `conversation_id` and `title`; stores displayed messages with the trace
- [x] T009 [US2] Expired quotes are refused with an offer to quote again
- [x] T010 [P] [US1] Update `tests/test_agent_tools.py` to the per-conversation context; add isolation tests
- [x] T011 [P] [US2] Tests: pending action survives "restart" (new context, same conversation), expiry

## Phase 3: User Story 3 - see and reopen past conversations (P2)

- [x] T012 [US3] `list` and `open` actions in `agent.py`
- [x] T013 [US3] UI: resident id in `localStorage`, conversation sidebar, reopen, **New chat** keeps history,
      last conversation reopened after reload (`agentcore-ui/src/App.tsx`, `index.css`)
- [x] T014 [P] [US3] Tests for list order, empty conversations hidden, ownership

## Phase 4: User Story 4 - delete a conversation (P3)

- [x] T015 [US4] `delete` action; removes messages, Strands records and pending actions, keeps bookings
- [x] T016 [US4] UI delete button with confirmation
- [x] T017 [P] [US4] Tests for delete and 30-day retention

## Phase 5: Polish

- [x] T018 Update `chat.py` to keep a resident and conversation id
- [x] T019 Update README (contract, storage, settings `RETENTION_DAYS`, `QUOTE_MINUTES`) and roadmap status
- [x] T020 Run quickstart.md against the local model and record the result

## Results (2026-12-20)

- 96 tests pass without a language model (`python -m pytest tests`), including a full `chat()` run through a
  scripted stand-in model.
- Quickstart against `qwen2.5:3b`, on a separate port and database:
  - Step 2 (private conversations): passed; another resident's "yes, book it" booked nothing.
  - Step 3 (restart): passed; the quote was confirmed after the agent restarted.
  - Steps 4 to 6 (history, delete, other resident): passed, in a headless browser and through the API.
- Found and fixed while testing:
  - Facility names in the tools' own format, such as "Pavilion B (Riverside Park)", were not recognised.
  - The model sometimes returns an empty answer; a fallback reply is now shown.
