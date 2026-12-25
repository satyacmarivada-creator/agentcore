# Research: Photo Problem Reports and Voice Input

## R1. How the agent uses a photo

- **Decision**: describe the photo in a separate call to the vision model (`qwen2.5vl:3b`), then give the
  description to the existing text model as a marked text block in the resident's message.
- **Rationale**: the small text model already handles the tools and guardrails; small vision models are weaker at
  tool calling. A separate step also makes the description a clear trace entry and lets code know exactly which
  words came from the photo (for grounding, they count for the problem but not for the facility).
- **Alternatives considered**: switching the whole conversation to the vision model when a photo is attached
  (tool calls get less reliable, two models to tune); sending the image to the text model (it cannot read images).

## R2. Speech-to-text, locally

- **Decision**: `faster-whisper` with the `base.en` model, int8 on CPU, loaded once on first use, inside the
  agent process. Audio is decoded from memory (`BytesIO`), never written to disk.
- **Rationale**: checked on the laptop (2026-12-25): installs with pip, decodes WebM/Opus as recorded by browsers,
  the model downloads once (~150 MB) and transcribes short clips in well under a second after loading.
  `vad_filter` drops silence, so a silent recording returns empty text.
- **Alternatives considered**: the browser's Web Speech API (sends audio to Google in Chrome; rejected by the
  project owner); `openai-whisper` (needs PyTorch, much larger and slower on CPU); `whisper.cpp` server
  (another process to run and keep in sync); Ollama (does not serve speech models).

## R3. Where photos are stored

- **Decision**: in SQLite as BLOBs in a `photos` table, at most 5 MB each (in practice ~100-200 KB after the
  browser shrinks them).
- **Rationale**: deleting a conversation, expiry and Forget me stay single transactions; no files to clean up;
  the column type exists in Postgres (`bytea`). For AWS, the table keeps an S3 key instead.
- **Alternatives considered**: files under `data/uploads/` (cleanup can drift from the database).

## R4. Sending photos and audio through the AgentCore contract

- **Decision**: base64 inside the `/invocations` JSON (`photo: {media_type, data}`, `audio: {media_type, data}`).
- **Rationale**: keeps the contract (`POST /invocations`, `GET /ping`) unchanged; payloads stay small after
  shrinking (photo) and with Opus compression (60 s ≈ 0.5 MB).

## R5. Checking a photo

- **Decision**: accept JPEG, PNG and WebP, checked by the file's first bytes, not just the declared type; at most
  5 MB after base64 decoding; one per message.
- **Rationale**: cheap and testable; stops non-images reaching the model.

## R6. Vision prompt

- **Decision**: ask for 1-3 sentences on damage, hazards, mess, graffiti or other maintenance problems, or
  "No problem visible", and tell the model not to guess the park or facility name.
- **Rationale**: the facility must come from the resident (Principle II); a short answer keeps CPU time down.
