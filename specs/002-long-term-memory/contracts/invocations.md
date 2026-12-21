# Contract additions: POST /invocations

## memory

Request: `{"action": "memory", "resident_id": "..."}`

Response: `{"profile": {"name": "...", "email": "...", "saved_at": "..."} | null, "habits": {...} | null}`

## forget

Request: `{"action": "forget", "resident_id": "..."}` (the UI asks the resident to confirm first)

Response: `{"forgotten": true}`

## New agent tools

`request_save_details(name, email)`, `confirm_save_details()`, `what_do_you_remember()`,
`request_forget_me()`, `confirm_forget_me()`. `confirm_reservation` returns
`"offer_to_remember": true` when it has prepared an offer to save the booking's name and email.
