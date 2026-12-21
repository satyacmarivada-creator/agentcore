# Data Model: Long-Term Memory

## resident_profiles

| Field | Type | Rules |
|---|---|---|
| resident_id | text, primary key | the browser id from spec 001 |
| name | text | from a confirmed booking or the resident's own text |
| email | text | same |
| saved_at | text (UTC ISO) | |

## reservations (changed)

New nullable column `resident_id`, set by `confirm_reservation`. Cleared by "Forget me".

## Habits (calculated, not stored)

`bookings` (count), `usual_facility`, `usual_time`, `usual_party_size`, from confirmed bookings with this
`resident_id`; present only when there are at least two.

## Pending actions (from spec 001)

New keys: `profile` (details to save: name, email) and `forget` (no details). Same turn and expiry rules.
