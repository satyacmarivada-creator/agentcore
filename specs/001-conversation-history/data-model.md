# Data Model: Conversation History and Short-Term Memory

All tables live in the existing SQLite database.

## conversations

| Field | Type | Rules |
|---|---|---|
| id | text, primary key | random, created by the server |
| resident_id | text | required; every action checks it |
| title | text | first question, cut to 60 characters at a word boundary |
| turn | integer | +1 for each resident message; used by the two-step rule |
| quotes | integer | +1 for each quote; quote ids are `Q<n>`, unique in the conversation |
| created_at, updated_at | text (UTC ISO) | `updated_at` changes with each message; retention uses it |

## chat_messages (what the resident sees)

| Field | Type | Rules |
|---|---|---|
| conversation_id | text | deleted with the conversation |
| seq | integer | order within the conversation |
| role | text | `user` or `assistant` |
| text | text | |
| trace | text (JSON list) | assistant messages only |
| created_at | text | |

## agent_sessions, agent_states, agent_messages (what the model sees)

Strands session records, stored as JSON, keyed by session id (= conversation id), agent id and message id.
Deleted with the conversation.

## pending_actions

| Field | Type | Rules |
|---|---|---|
| conversation_id, key | text, primary key together | key is `Q<n>`, `cancel:<code>` or `profile` (spec 002) |
| turn | integer | confirmation is accepted only in a later turn |
| details | text (JSON) | the exact values that will be committed |
| expires_at | text | 30 minutes after creation (`QUOTE_MINUTES`) |

State: created by step 1 → removed by a successful step 2, by expiry, or with the conversation.
