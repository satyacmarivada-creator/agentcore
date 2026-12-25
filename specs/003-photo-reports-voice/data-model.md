# Data Model: Photo Problem Reports and Voice Input

All tables live in the same SQLite file as bookings (`PARKS_DB`). SQL stays portable to Postgres.

## photos (new)

| Column | Type | Notes |
|---|---|---|
| id | TEXT PK | random id |
| conversation_id | TEXT NOT NULL | the conversation the photo was sent in |
| resident_id | TEXT NOT NULL | the sender; only they get it back |
| media_type | TEXT NOT NULL | image/jpeg, image/png or image/webp (checked from the bytes) |
| data | BLOB NOT NULL | at most 5 MB |
| description | TEXT NOT NULL DEFAULT '' | what the vision model said; '' if it was unavailable |
| created_at | TEXT NOT NULL | ISO time |

Deleted with its conversation (deleted by the resident, or expired after `RETENTION_DAYS`), **unless** a problem
report refers to it.

## chat_messages (changed)

New nullable column `photo_id TEXT`: the photo sent with this user message. `open` returns it as a data URL.

## problem_reports (new)

| Column | Type | Notes |
|---|---|---|
| code | TEXT PK | `MR-` + 6 letters/digits, unique |
| resident_id | TEXT NULL | set to NULL by Forget me |
| conversation_id | TEXT NOT NULL | where it was filed (kept as a reference after the conversation is deleted) |
| facility_id | INTEGER NOT NULL | references facilities(id) |
| problem | TEXT NOT NULL | the problem as shown in the preview |
| photo_id | TEXT NULL | references photos(id) |
| status | TEXT NOT NULL | `open` (staff states come with the staff tools feature) |
| created_at | TEXT NOT NULL | ISO time |

## pending_actions (existing)

New key `report`, details `{facility_id, facility, problem, photo_id}`; expires after `QUOTE_MINUTES`.

## Rules

- A report is filed only from a pending `report` action created in an earlier turn of the same conversation.
- Facility: resolved with `resolve_facility` and its name present in the resident's typed text.
- Problem: at least one word of 4+ letters in common with the resident's typed text or the photo descriptions in
  this conversation.
- Photo: the newest photo in the conversation, if any, sent in the last 30 minutes.
- Audio: never stored.
