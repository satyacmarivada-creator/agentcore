# Feature Specification: Conversation History and Short-Term Memory

**Feature Branch**: `001-conversation-history`

**Created**: 2026-12-14

**Status**: Clarified

**Input**: User description: "Conversation history and short-term memory: give each resident their own
conversations that survive restarts, let them see and reopen past conversations, and keep unconfirmed
quotes and cancellations tied to the conversation they belong to."

## Clarifications

### Session 2026-12-20

- Q: How is a resident identified before sign-in exists? → A: By browser. The browser keeps a random
  resident identifier; history stays on that device and is lost if the browser's data is cleared.
- Q: How long are conversations kept? → A: 30 days after the last message, then deleted automatically.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Private conversations (Priority: P1)

Two residents use the reservations assistant at the same time. Each one has their own conversation:
neither sees, nor is influenced by, what the other said, and neither can confirm a quote or
cancellation that was prepared in the other's conversation.

**Why this priority**: today every user shares one conversation and one set of unconfirmed quotes, so
one resident's "yes" could confirm a booking quoted for someone else. This is a correctness and privacy
defect and blocks any use by more than one person.

**Independent Test**: open two separate browser sessions, ask different questions in each, and quote
a booking in the first; saying "yes" in the second must not book anything, and each assistant must only
refer to its own conversation.

**Acceptance Scenarios**:

1. **Given** resident A has asked about Pavilion A and resident B about Tennis Court 1, **When** B asks
   "is it free on Saturday?", **Then** the assistant answers about Tennis Court 1, not Pavilion A.
2. **Given** resident A has an unconfirmed quote, **When** resident B says "yes, book it",
   **Then** nothing is booked from A's quote and B is asked what they would like to book.
3. **Given** resident A starts a new conversation, **When** they say "yes", **Then** no quote or
   cancellation from A's earlier conversation is confirmed.

---

### User Story 2 - Conversations survive restarts (Priority: P1)

A resident is part-way through a booking when the assistant restarts (an update, a crash, or a reload
of the page). When they continue, the conversation is still there and the assistant remembers what was
said.

**Why this priority**: losing a half-finished booking forces the resident to start again and repeat
personal details; it also blocks running more than one copy of the assistant.

**Independent Test**: get a quote, restart the assistant, reload the page and say "yes, book it";
the booking is confirmed from the earlier quote.

**Acceptance Scenarios**:

1. **Given** a conversation with three exchanges, **When** the assistant restarts and the resident
   reloads the page, **Then** all three exchanges are shown and the assistant answers follow-up
   questions using them.
2. **Given** an unconfirmed quote that has not expired, **When** the assistant restarts and the resident
   then confirms, **Then** the booking is made, subject to all booking rules being checked again.
3. **Given** an unconfirmed quote that has expired, **When** the resident confirms, **Then** nothing is
   booked and the assistant offers to prepare a fresh quote.

---

### User Story 3 - See and reopen past conversations (Priority: P2)

A resident sees a list of their past conversations, each with a short title and date, and can reopen
one to read it or continue it ("what was the confirmation code from last week?").

**Why this priority**: useful and expected, but residents can still book without it.

**Independent Test**: hold two conversations, start a third, open the list and reopen the first; its
messages are shown and the assistant continues from it.

**Acceptance Scenarios**:

1. **Given** a resident with two earlier conversations, **When** they open the conversation list,
   **Then** both appear, newest first, with a title and the date of the last message.
2. **Given** the list is open, **When** the resident selects a conversation, **Then** its full message
   history is shown and new messages continue that conversation.
3. **Given** the resident clicks **New chat**, **When** the list is next opened, **Then** the previous
   conversation is still listed (New chat no longer erases history).

---

### User Story 4 - Delete a conversation (Priority: P3)

A resident deletes a conversation they no longer want kept.

**Why this priority**: required by the privacy principle before real residents use the system, but not
needed for internal testing.

**Independent Test**: delete a conversation, reload, and confirm it is gone from the list and cannot be
reopened, while bookings made in it still exist.

**Acceptance Scenarios**:

1. **Given** a conversation in the list, **When** the resident deletes it and confirms, **Then** it no
   longer appears and its messages cannot be retrieved.
2. **Given** a booking was made in a deleted conversation, **When** the resident looks up their
   reservations, **Then** the booking is still there (deleting a conversation never cancels a booking).
3. **Given** a conversation with an unconfirmed quote is deleted, **When** the resident says "yes" in
   another conversation, **Then** nothing is booked.

---

### Edge Cases

- The same resident has the same conversation open in two tabs and sends messages in both: messages
  are kept in the order received and neither is lost.
- A conversation grows longer than the model can read at once: the full history is still stored and
  shown, and the assistant uses the most recent part, without dropping its rules.
- The resident confirms after the assistant restarted but the slot was booked by someone else in the
  meantime: the booking is refused with the reason, as today.
- The history store is unavailable: the assistant says it cannot continue right now instead of
  answering without the conversation's context.
- A resident tries to open a conversation that is not theirs (for example by guessing its identifier):
  access is refused.
- An empty conversation (opened, nothing sent) does not clutter the list.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST keep a separate conversation for each resident session, and MUST only use that
  conversation's messages when the assistant answers.
- **FR-002**: System MUST tie every unconfirmed quote and cancellation request to the conversation it was
  created in, and MUST refuse to confirm it from any other conversation.
- **FR-003**: System MUST keep the rule that a confirmation is only accepted in a later message than the
  quote or cancellation request, within the same conversation.
- **FR-004**: System MUST store every message of a conversation so that it survives restarts of the
  assistant and of the user's browser.
- **FR-005**: Unconfirmed quotes MUST expire after a fixed time (assumed 30 minutes); expired quotes MUST
  NOT be confirmable.
- **FR-006**: System MUST re-check all booking rules when a quote is confirmed, including after a restart.
- **FR-007**: Residents MUST be able to list their own conversations, newest first, each with a title and
  the time of its last message.
- **FR-008**: Residents MUST be able to reopen one of their conversations, see its full history, and
  continue it.
- **FR-009**: **New chat** MUST start a new conversation and keep the previous one in the list.
- **FR-010**: Residents MUST be able to delete one of their conversations; deletion MUST remove its
  messages and any unconfirmed quotes or cancellations in it, and MUST NOT affect bookings.
- **FR-011**: Residents MUST only be able to list, open, continue or delete their own conversations.
- **FR-012**: Residents MUST be identified by a random identifier kept in their browser. Conversations
  belong to that identifier; another browser or device starts with no history.
- **FR-013**: Conversations MUST be deleted automatically 30 days after their last message.
- **FR-014**: When a conversation is longer than the model can read at once, the assistant MUST still
  follow all its rules and use the most recent messages; the full history MUST remain stored and shown.
- **FR-015**: The trace shown under each answer MUST continue to work for new and reopened conversations.
- **FR-016**: The whole feature MUST work on a single laptop with no cloud account, and MUST be able to
  use a managed cloud history store later without changing how residents use it.

### Key Entities

- **Resident**: the person using the assistant. Identified by a random identifier kept in their browser (FR-012); owns conversations.
- **Conversation**: one chat between a resident and the assistant. Has an owner, a title (derived from
  its first question), a creation time and a last-message time.
- **Message**: one entry in a conversation: who sent it (resident or assistant), the text, the time, and
  for assistant messages the trace of model and tool steps.
- **Pending action**: an unconfirmed quote or cancellation request. Belongs to exactly one conversation;
  has the message turn it was created in and an expiry time.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a test with two residents chatting at the same time, 0 of 20 attempts confirm a quote or
  cancellation from the other resident's conversation.
- **SC-002**: After a restart of the assistant, 100% of conversations reload with all messages, and an
  unexpired quote can be confirmed.
- **SC-003**: A resident can find and reopen a conversation from the previous week in under 15 seconds.
- **SC-004**: After deletion, a conversation's messages cannot be retrieved through any screen or request.
- **SC-005**: Opening a conversation with up to 100 messages takes under 2 seconds on a laptop.
- **SC-006**: All existing booking rules and guardrail tests still pass, and new tests cover FR-001 to
  FR-011 without needing a language model.

## Assumptions

- Sign-in for residents is a separate, later feature (identity). Until then, residents are identified by
  browser (FR-012); clearing the browser's data loses access to the history.
- Long-term memory (preferences, remembered profile details) is a separate feature and out of scope.
- Unconfirmed quotes expire after 30 minutes, matching the planned payment hold time.
- Conversation titles are generated from the first question, without using the language model.
- One resident has at most a few hundred conversations; search within conversations is out of scope.
- Staff access to residents' conversations is out of scope.
