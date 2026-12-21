# Feature Specification: Long-Term Memory

**Feature Branch**: `002-long-term-memory`

**Created**: 2026-12-20

**Status**: Clarified

**Input**: User description: "Long-term memory: remember a resident's details and habits across
conversations, so they are not asked again and can say things like 'book my usual pavilion'. Memory is
created by code from real bookings, plus a profile saved only with the resident's permission."

## Clarifications

### Session 2026-12-20

- Q: How is long-term memory created? → A: By code, never by the language model: habits are calculated
  from the resident's own confirmed bookings, and name and email are saved only after the resident agrees
  in a later message.
- Q: Who is "the resident"? → A: The browser identifier from spec 001 (FR-012).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Remember my details, with my permission (Priority: P1)

After a booking, the assistant offers to remember the resident's name and email. If the resident agrees,
later conversations no longer ask for them.

**Why this priority**: asking for the same details every time is the most common friction, and it is
safe because the details come from a confirmed booking and the resident's own agreement.

**Independent Test**: book once and agree to be remembered; start a new conversation and book again
without typing the name or email; the quote shows the remembered ones.

**Acceptance Scenarios**:

1. **Given** a booking was just confirmed and nothing is remembered yet, **When** the assistant replies,
   **Then** it asks whether to remember the name and email used.
2. **Given** that offer, **When** the resident says yes in their next message, **Then** the name and email
   are saved, and the assistant says so.
3. **Given** that offer, **When** the resident says no or ignores it, **Then** nothing is saved.
4. **Given** saved details, **When** the resident books in a new conversation, **Then** the assistant does
   not ask for the name or email and the quote shows the saved ones.
5. **Given** the resident types "remember my email is x@example.org", **When** they confirm in a later
   message, **Then** the details are saved; details the resident never typed are refused.

---

### User Story 2 - "My usual" (Priority: P2)

A resident who has booked several times can say "book my usual for Saturday". The assistant knows their
usual facility, time and party size from their own past bookings.

**Why this priority**: the clearest everyday benefit of memory, but needs a booking history first.

**Independent Test**: make two confirmed bookings of the same facility, time and party size; in a new
conversation say "book my usual on Saturday"; the quote uses those values.

**Acceptance Scenarios**:

1. **Given** two or more confirmed bookings from this resident, **When** a new conversation starts,
   **Then** the assistant knows the most frequent facility, time range and party size.
2. **Given** fewer than two confirmed bookings, **When** the resident says "my usual", **Then** the
   assistant says it does not know their usual booking yet and asks for the details.
3. **Given** cancelled bookings, **When** habits are calculated, **Then** cancelled bookings do not count.

---

### User Story 3 - See and erase what is remembered (Priority: P1)

A resident asks "what do you remember about me?" or opens a "Remembered" panel and sees exactly what is
stored. "Forget me" erases it.

**Why this priority**: required by the privacy principle before anything is remembered.

**Independent Test**: save details, view them in the panel, press "Forget me", and confirm a new
conversation asks for the name and email again and knows no habits.

**Acceptance Scenarios**:

1. **Given** saved details and habits, **When** the resident asks what is remembered, **Then** the
   assistant lists them exactly as stored.
2. **Given** saved details, **When** the resident asks to be forgotten and confirms in a later message
   (or confirms in the panel), **Then** the details and habits are erased.
3. **Given** the resident was forgotten, **When** they look up their reservations by email, **Then** their
   bookings still exist (forgetting never cancels bookings).

---

### Edge Cases

- The resident books for someone else ("for my neighbour Sam"): the offer to remember uses the booking's
  details, so the resident can decline it.
- Two habits are equally frequent: the most recent booking wins.
- A remembered email differs from the one the resident types now: the one typed now is used.
- Deleting a conversation does not erase remembered details; "Forget me" does.
- The assistant must never claim to remember something that is not stored.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST store a resident's name and email only after the resident agrees in a message
  later than the one in which the details were offered or given.
- **FR-002**: After a confirmed booking, when no details are saved yet, the System MUST offer to remember
  the booking's name and email.
- **FR-003**: Remembered details MUST only come from a confirmed booking or from text the resident typed;
  the language model MUST NOT create or change remembered details.
- **FR-004**: System MUST calculate the resident's habits (usual facility, usual time range, usual party
  size, number of bookings) from that resident's own confirmed, not-cancelled bookings, and only when
  there are at least two.
- **FR-005**: Remembered details and habits MUST be available to the assistant at the start of every
  conversation of that resident, and MUST count as details the resident gave when a quote is checked.
- **FR-006**: The assistant MUST still show every remembered detail in the quote before booking.
- **FR-007**: Residents MUST be able to see everything remembered about them, by asking or in a panel.
- **FR-008**: Residents MUST be able to erase everything remembered about them; erasing MUST NOT cancel or
  change bookings, and habits MUST no longer be calculated from bookings made before the erasure.
- **FR-009**: Only the resident's own browser identifier MUST give access to what is remembered.
- **FR-010**: All rules MUST be tested without a language model.

### Key Entities

- **Resident profile**: the resident's saved name and email, and when they were saved. At most one per
  resident.
- **Habits**: calculated on request from the resident's confirmed bookings; not stored separately.
- **Pending save**: an offer to remember details, waiting for the resident's agreement. Belongs to one
  conversation and expires like a quote.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A returning resident who agreed to be remembered completes a booking without retyping their
  name or email.
- **SC-002**: In tests, 0 details are saved without agreement in a later message, and 0 saved details
  differ from what the booking or the resident provided.
- **SC-003**: After "Forget me", 0 remembered details or habits are shown or used.
- **SC-004**: "Book my usual" produces a quote with the right facility, time and party size for a resident
  with two matching past bookings.

## Assumptions

- Depends on spec 001: residents, conversations and pending actions.
- Bookings made before this feature have no resident and do not count toward habits.
- Preferred days of the week, recurring bookings and summaries of past conversations are out of scope.
- Using a language model to extract facts from conversations is out of scope until a stronger model is in
  use; it would need its own spec and constitution review.
