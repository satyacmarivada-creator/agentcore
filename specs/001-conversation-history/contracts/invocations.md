# Contract: POST /invocations

Every request carries `resident_id` (string). Without it the server uses `"guest"`, which is meant only for
quick tests with `curl` or `agentcore invoke`.

## Chat (default action)

Request: `{"resident_id": "...", "conversation_id": "...", "prompt": "..."}`. Without `conversation_id`, a
new conversation is started.

Response: `{"conversation_id": "...", "title": "...", "result": "...", "trace": ["..."]}`

## list

Request: `{"action": "list", "resident_id": "..."}`

Response: `{"conversations": [{"id": "...", "title": "...", "updated_at": "..."}]}`, newest first; empty
conversations are left out.

## open

Request: `{"action": "open", "resident_id": "...", "conversation_id": "..."}`

Response: `{"conversation_id": "...", "title": "...", "messages": [{"role": "user|assistant", "text": "...", "trace": []}]}`

## delete

Request: `{"action": "delete", "resident_id": "...", "conversation_id": "..."}`

Response: `{"deleted": true}`

## Errors

Unknown or someone else's conversation: `{"error": "Conversation not found."}` (the same answer for both).

## Compatibility

`{"reset": true}` still returns `{"result": "New conversation started."}` and changes nothing.
