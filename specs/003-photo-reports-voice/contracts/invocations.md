# Contract changes: POST /invocations

Extends [spec 001's contract](../../001-conversation-history/contracts/invocations.md). Everything there is unchanged.

## Chat with a photo

Request: `{"resident_id": "...", "conversation_id": "...", "prompt": "...", "photo": {"media_type": "image/jpeg", "data": "<base64>"}}`

- `photo` is optional. JPEG, PNG or WebP, at most 5 MB after decoding. `prompt` may be empty when a photo is sent.
- The response is the normal chat response. Its `trace` starts with `PHOTO described <- '...'`, or
  `PHOTO not described <- <reason>` when the vision model is unavailable.

Bad photo: `{"error": "Photos must be JPEG, PNG or WebP."}` or `{"error": "Photos must be 5 MB or smaller."}`,
and nothing is stored.

## open (changed)

Each user message that had a photo carries `"photo": "data:image/jpeg;base64,..."`.

## transcribe (new)

Request: `{"action": "transcribe", "resident_id": "...", "audio": {"media_type": "audio/webm", "data": "<base64>"}}`

Response: `{"text": "Is Tennis Court 1 free tomorrow morning?"}`; `{"text": ""}` when no speech was heard.

Errors: `{"error": "Recordings must be 3 MB or smaller."}`, `{"error": "Speech-to-text is not available right now."}`.

The audio is not stored, logged or traced. No conversation is changed.

## Report codes

Filed problem reports have codes like `MR-7KQ2XD` (reservations keep their own codes).
