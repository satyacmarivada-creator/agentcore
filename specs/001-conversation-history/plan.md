# Implementation Plan: Conversation History and Short-Term Memory

**Branch**: `001-002-memory` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-conversation-history/spec.md`

## Summary

Replace the single shared in-process conversation with per-resident conversations stored in SQLite.
Each request builds a fresh Strands agent whose messages are loaded and saved by a Strands session
manager backed by a small SQLite session repository; on AWS the same agent takes AgentCore Memory's
session manager instead. Unconfirmed quotes and cancellations move from global variables into a
database table keyed by conversation, with a 30-minute expiry. The `/invocations` contract gains
`list`, `open` and `delete` actions, and the UI gains a conversation sidebar.

## Technical Context

**Language/Version**: Python 3.10 (agent); TypeScript, React 19, Vite 8 (UI, separate repository)

**Primary Dependencies**: `bedrock-agentcore` 1.30, `strands-agents` 1.69 (`RepositorySessionManager`,
`SessionRepository`, `SlidingWindowConversationManager`); no new dependencies

**Storage**: the existing SQLite file (`PARKS_DB`); new tables for conversations, displayed messages,
Strands session records and pending actions

**Testing**: pytest, no language model (Principle IV)

**Target Platform**: developer laptop (WSL2 / Linux); AgentCore Runtime later

**Project Type**: web service (agent) + web app (UI)

**Performance Goals**: opening a conversation of 100 messages in under 2 seconds (SC-005)

**Constraints**: works offline with Ollama; `/invocations` and `/ping` on 8080 unchanged (Principle VI)

**Scale/Scope**: one laptop, a handful of residents, a few hundred conversations each

## Constitution Check

| Principle | How this plan complies |
|---|---|
| I. Code owns every commitment | The two-step rule stays in code; pending actions are stored per conversation, carry the turn they were created in, and expire after 30 minutes. Business rules are re-checked on confirm. |
| II. Grounded details | The grounding check reads the current conversation's messages only. |
| III. Money and cards | Not affected. |
| IV. Tests without an LLM | New tests for isolation, restart, expiry, deletion, ownership and retention. |
| V. Traceable | The trace is stored with each answer and shown again when a conversation is reopened. |
| VI. Local-first, cloud-ready | SQLite locally; the session repository is swappable for AgentCore Memory. Retention and expiry are environment settings. |
| VII. Privacy | Residents see only their own conversations; delete and 30-day retention are built in. |

Result: PASS, no exceptions. Re-checked after design: PASS.

## Project Structure

### Documentation (this feature)

```text
specs/001-conversation-history/
├── plan.md, research.md, data-model.md, quickstart.md
├── contracts/invocations.md
└── tasks.md
```

### Source Code

```text
agent.py          # per-request agent, actions (chat, list, open, delete), pending actions via memory.py
memory.py         # NEW: conversation store, Strands SQLite session repository, pending actions, retention
db.py             # unchanged schema for bookings (resident column added by spec 002)
chat.py           # terminal client keeps a resident and conversation id
tests/test_memory.py           # NEW
tests/test_agent_tools.py      # updated for per-conversation state

agentcore-ui/src/App.tsx       # sidebar, resident id, open/delete
agentcore-ui/src/index.css
```

**Structure Decision**: keep the flat single-project layout; add one module, `memory.py`.

## Complexity Tracking

| Choice | Why needed | Simpler alternative rejected because |
|---|---|---|
| One lock around chat requests | Tools read the current conversation from a module-level context | Passing context through every tool call needs Strands tool-context plumbing and test rewrites; one local model serves one request at a time anyway, and AgentCore Runtime isolates each session in its own microVM |
