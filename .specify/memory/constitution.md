# Parks & Recreation Reservations Agent Constitution

## Core Principles

### I. Code Owns Every Commitment (NON-NEGOTIABLE)

The model proposes; code decides. Any action that changes data or commits the department
(booking, changing or cancelling a reservation, taking or refunding a payment, storing a memory
about a resident) MUST be validated and executed by deterministic code, never by model judgement.

- Every such action MUST take two steps: a read-only step that shows the resident exactly what
  will happen, and a commit step that code accepts only in a **later** user message than the first.
- All business rules (opening hours, capacity, overlaps, past dates, eligibility, refund policy)
  MUST be enforced in code on the commit step, even if they were checked earlier.

Rationale: in testing, a small model booked before confirmation, booked wrong times, and claimed
availability it never checked. Prompts reduce such errors; only code prevents them.

### II. Grounded Details (NON-NEGOTIABLE)

Every detail used in an action (name, email, party size, facility, date, times, payment amount)
MUST come from the resident's own messages, a verified profile or record, or the system's own data.
The model MUST NOT invent, guess or fill in placeholders. Code MUST refuse an action whose details are
not grounded and tell the model to ask the resident.

Rationale: the model invented "John Doe, johndoe@example.com", a party size of 20 and an unrequested
facility. The grounding check caught each of them.

### III. Money and Cards Never Touch the Model (NON-NEGOTIABLE)

- Prices, fees, discounts and refunds MUST be calculated in code from stored rules.
  The model may only display amounts that a tool returned.
- Card numbers and other payment credentials MUST only be entered on a payment provider's hosted
  page. They MUST NEVER appear in prompts, model context, tool arguments, logs, traces or our database.
- A booking that requires payment MUST become confirmed only after the provider confirms payment
  (for example by webhook), never because the model or the resident says it was paid.

Rationale: keeps residents' money safe and keeps the system out of most PCI DSS scope.

### IV. Rules Are Tested Without an LLM

- Every business rule and guardrail MUST have automated tests that run without a model
  (`python -m pytest tests`). All tests MUST pass before a change is merged.
- When a conversation reveals a defect, a regression test reproducing it MUST be added with the fix.
- New features SHOULD write the rule tests before the implementation.

Rationale: model behaviour varies between runs; the rules must not.

### V. Traceable by Default

- Every model call and tool call MUST be recorded in the trace returned with each answer and shown in
  the UI. Refused actions MUST appear in the trace with the reason.
- Behaviour claims in documents (README, demos, findings) MUST be backed by a reproducible test, trace
  or recording, and MUST say when results were cherry-picked or retried.

Rationale: the trace is how every defect in this project was found, and it is the evidence for demos.

### VI. Local-First, Cloud-Ready

- The full system MUST run on a developer laptop with no cloud account: local model through Ollama,
  SQLite, local UI.
- The agent MUST keep the AgentCore Runtime contract (`POST /invocations`, `GET /ping` on port 8080)
  so it deploys unchanged.
- The model provider, model, database location and other environment-specific values MUST be
  configuration (environment variables), not code changes.
- Secrets and credentials MUST NEVER be committed. The repository is public.

### VII. Privacy and Data Minimization

- Store only the personal data a feature needs, and define how long each kind is kept before the
  feature ships.
- Residents MUST be able to see and delete what is remembered about them (conversation history and
  long-term memory).
- Residents MUST only ever see their own conversations, bookings and memories.
- Sample and test data MUST be fictional.

## Technology and Constraints

- Agent: Python 3.10+, `bedrock-agentcore` (`BedrockAgentCoreApp`), Strands Agents.
- Models: Ollama locally (default `qwen2.5:3b`); Amazon Bedrock as the cloud option.
- Data: SQLite in development; SQL MUST stay portable to Postgres (Amazon RDS or Aurora).
- AWS services, when adopted: AgentCore Runtime, Memory, Identity, Gateway and Observability.
- UI: React + Vite in the separate `agentcore-ui` repository; the UI talks to the agent only through
  `POST /invocations` and `GET /ping`.
- New dependencies MUST be justified in the feature plan.

## Development Workflow

- Features follow Spec Kit: `/speckit-specify` → `/speckit-clarify` (recommended) → `/speckit-plan`
  → `/speckit-tasks` → `/speckit-analyze` (recommended) → `/speckit-implement` → `/speckit-converge`.
- Every plan MUST include a Constitution Check against Principles I–VII and justify any exception.
- Specs describe what and why for residents and staff; technology choices belong in the plan.
- Each feature lands with passing tests, an updated README where behaviour changes, and, when the
  user-visible flow changes, an updated demo recording.

## Governance

- This constitution takes precedence over other project practices and documents.
- Amendments are made through `/speckit-constitution`, recorded in git with the reason, and versioned:
  MAJOR for removing or redefining a principle, MINOR for adding a principle or section or materially
  expanding guidance, PATCH for clarifications.
- Principles marked NON-NEGOTIABLE may only change with the project owner's explicit approval.
- Every plan and code review checks compliance; `/speckit-analyze` reports conflicts with this
  constitution as critical.

**Version**: 1.0.0 | **Ratified**: 2026-12-14 | **Last Amended**: 2026-12-14
