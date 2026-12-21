# Implementation Plan: Long-Term Memory

**Branch**: `001-002-memory` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-long-term-memory/spec.md`

## Summary

Remember a resident's name and email only with their agreement, and calculate their habits in code from
their own confirmed bookings. Both go into an "About this resident" block in the system prompt and count
as grounded details for quotes. Saving and erasing use the existing two-step rule and pending actions from
spec 001. No language model creates or changes memory.

## Technical Context

**Language/Version**: Python 3.10 (agent); TypeScript, React 19 (UI)

**Primary Dependencies**: as spec 001; no new dependencies

**Storage**: SQLite: new `resident_profiles` table; new nullable `resident_id` column on `reservations`

**Testing**: pytest, no language model

**Target Platform / Project Type / Constraints**: as spec 001

**Scale/Scope**: one profile per resident; habits calculated on request from at most a few hundred bookings

## Constitution Check

| Principle | How this plan complies |
|---|---|
| I. Code owns every commitment | Saving and erasing memory are two-step actions confirmed in a later message; habits are SQL over bookings. |
| II. Grounded details | Saved details come from a confirmed booking or the resident's own text; remembered details are added to the grounding text so "my usual" works, and nothing else is. |
| III. Money and cards | Not affected; no payment data is remembered. |
| IV. Tests without an LLM | Tests for permission, grounding, habits (threshold, ties, cancelled), forget and ownership. |
| V. Traceable | Memory tools appear in the trace like other tools. |
| VI. Local-first, cloud-ready | SQLite locally; maps onto AgentCore Memory long-term records later. |
| VII. Privacy | Residents can see and erase everything; only their browser id gives access. |

Result: PASS, no exceptions.

## Project Structure

```text
memory.py      # profiles, habits, "About this resident" text
db.py          # reservations.resident_id column; make_reservation(resident_id=...)
agent.py       # tools: request_save_details, confirm_save_details, what_do_you_remember,
               #        request_forget_me, confirm_forget_me; offer after booking; prompt block
tests/test_long_term_memory.py   # NEW
agentcore-ui/src/App.tsx         # "Remembered" panel with "Forget me"
```

**Structure Decision**: same flat layout; memory code lives with spec 001's in `memory.py`.
