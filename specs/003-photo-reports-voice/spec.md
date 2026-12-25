# Feature Specification: Photo Problem Reports and Voice Input

**Feature Branch**: `003-photo-reports-voice`

**Created**: 2026-12-25

**Status**: Built

**Input**: User description: "Photo problem reports and voice input. Residents can attach a photo through a +
button in the chat box to report a maintenance problem at a park facility (broken bench, overflowing bin,
damaged court, graffiti). The agent looks at the photo, describes the problem, asks which facility if not said,
shows a preview of the report, and files it only after the resident confirms in a later message; the resident
gets a report code. Residents can also press a microphone button and speak; their speech is turned into text in
the input box for them to review and send, and the audio is not kept. Everything runs locally (no cloud speech
or vision services). Video upload appears in the + menu as coming later and is out of scope. Decisions already
made by the project owner: photo use = report a problem; speech-to-text = local Whisper; vision model =
qwen2.5vl:3b in Ollama; video later."

## Clarifications

### Session 2026-12-25 (decisions made by the project owner before the spec)

- Q: What is a photo for? → A: Reporting a maintenance problem at a facility. Not general image questions.
- Q: Where does speech become text? → A: On the resident's own computer setup (local), never a cloud service.
- Q: Video? → A: Shown as "coming later"; not built in this feature.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Report a problem with a photo (Priority: P1)

A resident sees a broken bench at Pavilion B, taps +, adds a photo and writes "this bench at Pavilion B is
broken". The assistant says what it sees in the photo, shows a preview of the report (facility, problem, photo
attached) and asks the resident to confirm. When the resident confirms in their next message, the report is filed
and the resident gets a report code.

**Why this priority**: it is the reason photos are being added: staff learn about problems sooner, with a
picture, and the resident gets proof that the report was received.

**Independent Test**: send a photo with a facility name, confirm in the next message, and see a report code; the
report is stored with the photo, the facility and the problem.

**Acceptance Scenarios**:

1. **Given** a resident attaches a photo and names the facility, **When** the assistant replies, **Then** it
   describes the problem it sees and shows a report preview with the facility and the problem, and nothing is
   filed yet.
2. **Given** a report preview, **When** the resident confirms in a later message, **Then** the report is filed
   once and the assistant gives the report code.
3. **Given** a resident attaches a photo without naming a facility, **When** the assistant replies, **Then** it
   asks which facility, and it does not guess one.
4. **Given** a report preview, **When** the resident confirms in the same message that asked for the report,
   or never confirms, **Then** nothing is filed.
5. **Given** a resident describes a problem in words only, with no photo, **When** they ask to report it,
   **Then** the same preview and confirmation apply and the report is filed without a photo.

---

### User Story 2 - Speak instead of typing (Priority: P2)

A resident presses the microphone button, says "Is Tennis Court 1 free tomorrow morning?", and presses it again
to stop. The words appear in the input box. The resident can correct them, then sends the message as usual.

**Why this priority**: easier for residents on phones or with typing difficulties; it does not change what the
assistant can do, so it comes after photo reports.

**Independent Test**: record a short spoken question; the input box shows the words; nothing is sent until the
resident presses Send; no recording is stored anywhere.

**Acceptance Scenarios**:

1. **Given** the microphone is allowed, **When** the resident records and stops, **Then** the spoken words
   appear in the input box within a few seconds and are not sent automatically.
2. **Given** the resident refuses microphone access, **When** they press the microphone button, **Then** they
   see a message saying how to allow it, and typing still works.
3. **Given** a recording with no speech, **When** it stops, **Then** the resident is told nothing was heard.
4. **Given** any recording, **When** the text has been returned, **Then** the audio is not kept by the system.

---

### User Story 3 - The + menu (Priority: P3)

The chat box gets a + button. Its menu has "Add photo" and "Add video (coming later)", which is shown but cannot
be chosen. An added photo shows as a small preview in the chat box, and the resident can remove it before
sending. Sent photos show in the conversation, also when it is reopened later.

**Why this priority**: it is how residents reach the photo feature and how the team signals that video is
planned.

**Independent Test**: open the menu, add and remove a photo, send one, reload the page and reopen the
conversation; the photo is still shown in it.

**Acceptance Scenarios**:

1. **Given** the + menu is open, **When** the resident looks at it, **Then** "Add video" is visibly marked as
   coming later and does nothing.
2. **Given** a photo was added, **When** the resident removes it before sending, **Then** it is not sent.
3. **Given** a conversation with a photo, **When** it is reopened later, **Then** the photo is shown in place.

### Edge Cases

- A file that is not a photo, or a photo that is too large: refused before sending, with a clear message.
- A photo showing no problem (for example a clean playground): the assistant says it sees no problem and asks
  what the resident wants to report; it still lets the resident report in their own words.
- The photo names or shows a different facility from the one the resident typed: the facility the resident
  typed is used.
- The image model is not installed or not running: the photo is not described, the resident is told photos are
  not available right now, and they can still report in words.
- The speech model is not available: the microphone shows an error; typing works.
- A very long recording: recording stops at the limit and what was said up to then is used.
- Forget me: residents' link to their filed reports is removed, like for reservations; photos in their
  conversations are deleted with the conversations.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Residents MUST be able to attach one photo to a message (common photo formats, up to 5 MB).
  Other files MUST be refused with a message.
- **FR-002**: The system MUST describe what a photo shows that matters for maintenance (damage, hazard,
  mess, graffiti) or say that it sees no problem, and the assistant MUST use that description in its reply.
- **FR-003**: Filing a problem report MUST take two steps: a preview (facility, problem, whether a photo is
  attached) and a confirmation accepted only in a later message from the resident.
- **FR-004**: The facility in a report MUST be one the resident named and MUST exist; the problem MUST come from
  the resident's words or the photo description. Otherwise the system MUST refuse and the assistant MUST ask.
- **FR-005**: A filed report MUST get a unique report code and be stored with the resident, conversation,
  facility, problem, photo (if any), status "open" and time filed.
- **FR-006**: Residents MUST be able to record speech and get the text in the input box, to edit and send
  themselves. Recordings MUST stop after 60 seconds.
- **FR-007**: Recordings MUST NOT be stored after the text is returned, and MUST NOT appear in logs or traces.
- **FR-008**: Photo description and speech-to-text MUST run on the local machine; no photo or recording may
  be sent to an outside service.
- **FR-009**: The trace MUST show the photo description step and the report tools, including refusals.
- **FR-010**: Photos sent in a conversation MUST be shown when the conversation is reopened, only to the
  resident who sent them, and MUST be deleted when the conversation is deleted or expires (30 days).
- **FR-011**: The + menu MUST show "Add video" as coming later and not usable.
- **FR-012**: When photo description or speech-to-text is unavailable, the rest of the chat MUST keep working,
  and the resident MUST be told which feature is unavailable.

### Key Entities

- **Problem report**: report code, resident, conversation, facility, problem text, photo description, photo
  (optional), status (open), time filed.
- **Message photo**: a photo attached to a resident's message; belongs to the conversation and is deleted with
  it unless it is part of a filed report.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A resident can file a photo report in 3 messages or fewer (photo with facility, confirm).
- **SC-002**: No report is ever filed without a later confirmation or with a facility the resident did not name
  (verified by automated tests).
- **SC-003**: Spoken words appear in the input box within 10 seconds of stopping a recording of up to 15 seconds,
  on the development laptop.
- **SC-004**: No recording is found anywhere in storage, logs or traces after use (verified by tests).
- **SC-005**: With the image or speech model switched off, typed booking conversations still work.

## Assumptions

- One photo per message is enough for reporting a problem.
- Staff will read reports from the database for now; a staff screen is a later feature (roadmap item 7).
- Filed report photos are kept as long as the report (department record); their retention is decided with the
  staff tools feature. Photos in conversations that were not filed follow the 30-day conversation retention.
- Spoken input is English for now.
- Photos are made smaller in the browser before sending, to keep description time reasonable on a laptop CPU.
- Residents see their report code in the chat; checking report status later is out of scope.
