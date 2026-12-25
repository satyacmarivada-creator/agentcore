# Quickstart: Photo Problem Reports and Voice Input

## Prerequisites

```bash
ollama pull qwen2.5vl:3b                 # vision model, ~3 GB, used only for photos
source .venv/bin/activate && pip install -r requirements.txt   # adds faster-whisper
```

The Whisper model (`base.en`, ~150 MB) downloads on the first recording.

## Automated checks (no models)

```bash
python -m pytest -q tests
```

Expected: all pass, including `tests/test_photo_reports_voice.py`.

## End to end

1. Start the agent (`python agent.py`) and the UI (`npm run dev` in `agentcore-ui`).
2. **Photo report**: + → Add photo → choose a photo of a broken bench; type "This bench at Pavilion B is broken".
   Expect: the trace starts with `PHOTO described`; the reply describes the problem and shows a preview; nothing
   is filed. Reply "yes". Expect a report code `MR-...`.
3. **No facility**: send a photo with no text. Expect the assistant to ask which facility.
4. **Voice**: press the mic, say "Is Tennis Court 1 free tomorrow morning?", press again. Expect the words in
   the input box within ~10 s; nothing is sent until you press Send.
5. **Reopen**: reload the page and reopen the conversation; the photo is shown in its message.
6. **Unavailable**: stop Ollama's vision model (or set `VISION_MODEL=missing`); sending a photo answers that
   photos are unavailable, and typed booking still works.

Check the database for no audio: `sqlite3 data/parks.db ".tables"` shows no audio table; `problem_reports` has the report.
