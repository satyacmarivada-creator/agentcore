# Research: Conversation History and Short-Term Memory

## Storing the model's conversation

- **Decision**: Strands `RepositorySessionManager` with our own `SQLiteSessionRepository`.
- **Rationale**: Strands saves each message as it is added and restores the conversation, including the
  sliding window's position, when an agent is created with the same session id. Implementing the
  repository interface (sessions, agents, messages) is about 60 lines. On AWS, `AgentCoreMemorySessionManager`
  (from `bedrock-agentcore`) plugs into the same place, so the agent code does not change.
- **Alternatives**: Strands `FileSessionManager` (works, but one folder of JSON files per conversation makes
  listing, ownership, retention and deletion harder); saving `agent.messages` ourselves after each request
  (loses messages if a request fails midway and does not map onto AgentCore Memory).

## What the resident sees vs what the model sees

- **Decision**: a separate `chat_messages` table with the resident's text, the answer and its trace.
- **Rationale**: the model's messages include tool calls and results that are not meant for display, and
  the trace is not part of them.

## Long conversations

- **Decision**: Strands' default `SlidingWindowConversationManager` (40 messages); the full history stays in
  the repository and in `chat_messages`.
- **Rationale**: keeps the system prompt and recent turns within the 16k-token context of the local model.
  Details that slide out of the window are no longer "grounded", which fails safe: the agent asks again.

## Pending quotes and cancellations

- **Decision**: a `pending_actions` table keyed by conversation and action, with the turn and an expiry
  time; per-conversation turn and quote counters in `conversations`.
- **Rationale**: survives restarts, cannot be confirmed from another conversation, expires.

## Identity, ownership and retention

- **Decision**: the UI creates a random resident id (`crypto.randomUUID()`) stored in `localStorage`. The
  server checks it on every action and answers "not found" for other residents' conversations.
  Conversations not updated for `RETENTION_DAYS` (default 30) are deleted at start-up and when listing.
- **Note**: the resident id works like a password kept in the browser. Real sign-in comes with AgentCore
  Identity (roadmap item 7).

## Concurrency

- **Decision**: one lock around chat requests.
- **Rationale**: see the plan's Complexity Tracking. On AgentCore Runtime each session runs in its own
  microVM, so the lock never contends there.
