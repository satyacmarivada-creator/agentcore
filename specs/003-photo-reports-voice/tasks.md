# Tasks: Photo Problem Reports and Voice Input

**Status**: Built and tested locally (2026-12-25)

**Input**: [plan.md](plan.md), [data-model.md](data-model.md), [contracts/invocations.md](contracts/invocations.md)

Tests come first in each story (Principle IV). `[P]` = can be done in parallel.

## Phase 1: Setup

- [x] T001 Add `faster-whisper` to `requirements.txt`; pull `qwen2.5vl:3b` in Ollama
- [x] T002 Settings in `media.py`: `VISION_MODEL`, `WHISPER_MODEL`, `MAX_PHOTO_MB`, `MAX_AUDIO_MB`

## Phase 2: Foundation

- [x] T003 Tables `photos`, `problem_reports`, column `chat_messages.photo_id` in `memory.py` (with migration for
  existing databases)
- [x] T004 `media.check_photo` (type from bytes, size) and `media.describe_photo` (vision call, errors as
  `MediaUnavailable`)
- [x] T005 Deletion rules: `_delete` removes a conversation's photos unless a report refers to them;
  `forget_resident` clears `problem_reports.resident_id`

## Phase 3: User Story 1 - Report a problem with a photo (P1)

- [x] T006 [P] Tests: bad photo refused and not stored; photo stored and description added to the message; trace
  step; vision unavailable still answers
- [x] T007 [P] Tests: report preview needs a typed facility (photo text does not count); problem must be grounded;
  confirm only in a later turn; filed once with photo and code; expiry; words-only report
- [x] T008 `chat()` accepts a photo: check, store, describe, add the marked block, record the trace step
- [x] T009 Tools `request_problem_report`, `confirm_problem_report`; `_typed_text` leaves out photo blocks;
  `_photo_text`
- [x] T010 System prompt rules for photos and reports

## Phase 4: User Story 2 - Speak instead of typing (P2)

- [x] T011 [P] Tests: transcribe action returns text from a stand-in; too large refused; unavailable error; nothing
  stored
- [x] T012 `media.transcribe` (faster-whisper, in memory, loaded once) and the `transcribe` action

## Phase 5: User Story 3 - The + menu (P3)

- [x] T013 Test: `open` returns the photo as a data URL, only for its own conversation
- [x] T014 UI: + menu (Add photo, Add video - coming later), photo shrink and preview with remove, mic button with
  timer and 60 s limit, photos in messages, error messages

## Phase 6: Polish

- [x] T015 End-to-end check with the real models (quickstart); note results here
  - 2026-12-25, test agent on port 8081 with its own database. Photo: "Broken Bench" by Rob Swystun, CC BY 2.0.
  - Photo + "This bench at Pavilion B is broken": described correctly, preview shown, photo attached; "Yes, please
    file it" filed `MR-9XRBPB`. Two earlier runs found three reply problems, fixed in code and prompt: the
    internal photo label was repeated, the photo was not described to the resident, and the reply claimed the
    status could be checked in the chat.
  - Vision: 9-14 s warm, about 3 min when the model has to be loaded; `VISION_KEEP_ALIVE=30m` added.
  - Voice (Windows text-to-speech, converted to WebM/Opus as browsers record): 2 s warm, 6 s cold. "tennis court
    one" fixed with facility names as Whisper hints; three test sentences then came out exactly.
  - UI in headless Chromium with a fake microphone: + menu, video disabled, photo shrunk to 1024x576, remove,
    recording and transcription into the input box. Emoji icons replaced by SVG (no emoji font in some browsers).
- [x] T016 README (agent and UI): features, settings, tools table, test count, findings
- [x] T017 Demo recording of the new flow (`docs/photo-reports-voice.mp4`, 1 min)
  - Three takes. Take 1: the recorder pressed Enter while focus was on the mic button, so the photo was never
    sent (fixed: the text box now gets focus after transcription). Take 2: the recorder's check missed the
    preview because the trace cut the tool result before "NOT FILED YET" (the status now comes first); its retry
    "Please report it" then filed the report, which the rules allow because it came in a later message. Take 3,
    used: no retries; the photo step took 54 s, confirming 21 s.
  - Left in: the vision model reads the caution tape as holding the bench in place.
  - Recorded while another agent on the machine was also using Ollama, which slowed takes 1 and 2.
