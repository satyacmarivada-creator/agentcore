# Implementation Plan: Photo Problem Reports and Voice Input

**Branch**: `main` (no feature branch, as for 001 and 002) | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-photo-reports-voice/spec.md`

## Summary

A photo sent with a message is checked and stored by code, then described by a local vision model
(`qwen2.5vl:3b` in Ollama) in a separate step before the agent runs. The description is added to the
resident's message as a marked block, so the existing text model (`qwen2.5:3b`) keeps doing all tool calls.
Two new tools file a problem report in two steps, like bookings: `request_problem_report` (preview, grounded
facility and problem) and `confirm_problem_report` (accepted only in a later message). Voice input is a new
`transcribe` action: the UI records audio, the agent turns it into text with local Whisper (`faster-whisper`)
in memory, and returns the text for the resident to edit and send. Video is shown as "coming later" in the UI.

## Technical Context

**Language/Version**: Python 3.10 (agent); TypeScript, React 19 (UI)

**Primary Dependencies**:
- `faster-whisper` 1.2 (new): local speech-to-text on CPU; brings `ctranslate2`, `av` (decodes the browser's
  WebM/Opus audio from memory) and `onnxruntime` (silence filter). Justification: the only local speech-to-text
  option that runs at usable speed on a CPU laptop without a GPU or a separate server. See research R2.
- `ollama` Python client (already installed with `strands-agents[ollama]`): one direct call to the vision model.
- Browser: `MediaRecorder` and `getUserMedia` for recording, canvas for shrinking photos. No new UI packages.

**Storage**: SQLite: new `photos` and `problem_reports` tables; new nullable `photo_id` column on `chat_messages`.
Photos are stored in the database (BLOB) so that deleting a conversation deletes its photos in the same
transaction. On AWS this becomes S3 with a key in the table.

**Testing**: pytest without any model: photo validation, storage and deletion, report two-step and grounding,
transcription action with a stand-in transcriber, vision step with a stand-in describer. Then a manual end-to-end
check with the real models, recorded.

**Target Platform**: developer laptop (WSL, Windows Ollama, 12 CPU threads, 15 GB RAM, no GPU)

**Performance Goals**: transcription of 15 s of speech in under 10 s (SC-003); photo description is expected to
take about a minute on CPU and is shown as a step in the trace.

**Constraints**: everything local (FR-008); audio never written to disk, logs or traces (FR-007); photos at most
5 MB, shrunk in the browser to at most 1024 px before sending.

**Scale/Scope**: one photo per message; recordings up to 60 s; English speech.

## Constitution Check

| Principle | How this plan complies |
|---|---|
| I. Code owns every commitment | Filing a report is a commitment to staff: preview tool, then confirm tool accepted only in a later turn, through the existing pending-actions table (key `report`). |
| II. Grounded details | The facility must be named in text the resident typed (not in the photo description, not in the agent's own words). The problem must share words with the resident's text or the photo description, which code produced. Otherwise the tool refuses and tells the model to ask. |
| III. Money and cards | Not affected. |
| IV. Tests without an LLM | All rules above, validation, deletion and the transcribe action are tested with stand-ins for the models. |
| V. Traceable | The trace gets a `PHOTO described <- ...` step (or the failure), and the report tools appear as usual. Transcription happens before a message is sent, so it has no trace; the UI shows only the text. |
| VI. Local-first | Vision through the same local Ollama; Whisper runs in the agent process. Model names are settings (`VISION_MODEL`, `WHISPER_MODEL`). The AgentCore contract is unchanged: photos and audio travel in the `/invocations` JSON. |
| VII. Privacy | Audio is processed in memory and dropped. Photos follow the conversation: deleted with it or after 30 days, unless part of a filed report. Forget me removes the resident from their reports (like reservations). Residents only get their own photos back. |

Result: passes. No exceptions.

## Project Structure

### Documentation (this feature)

```text
specs/003-photo-reports-voice/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/invocations.md
└── checklists/requirements.md
```

### Source Code

```text
agentcore/
├── media.py            # new: photo validation, vision description, speech-to-text
├── memory.py           # photos, problem reports, deletion rules
├── agent.py            # photo step in chat(), report tools, transcribe action, prompt rules
├── requirements.txt    # + faster-whisper
└── tests/test_photo_reports_voice.py   # new

agentcore-ui/
├── src/App.tsx         # + menu, photo preview, mic button, photos in messages
└── src/index.css
```

**Structure Decision**: one new module (`media.py`) keeps the model calls for photos and audio apart from the
agent's tools, so tests can replace them.

## Complexity Tracking

No constitution violations to justify.
