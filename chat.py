"""Tiny terminal chat client for the local AgentCore agent (python agent.py must be running)."""
import json
import os
import urllib.request
import uuid

URL = os.getenv("AGENT_URL", "http://localhost:8080") + "/invocations"
RESIDENT = os.getenv("RESIDENT_ID", "terminal-" + uuid.uuid4().hex[:8])  # same id later = same memory
conversation_id = None  # set by the agent's first answer; 'new' starts another conversation

print(f"Chat with your agent as resident {RESIDENT}. 'new' starts a new conversation; Ctrl+C or 'exit' quits.")
while True:
    try:
        prompt = input("\nyou> ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if prompt in ("exit", "quit"):
        break
    if not prompt:
        continue
    if prompt == "new":
        conversation_id = None
        print("(new conversation)")
        continue
    payload = {"resident_id": RESIDENT, "conversation_id": conversation_id, "prompt": prompt}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = json.load(r)
        if "error" in body:
            print("error:", body["error"])
            continue
        conversation_id = body.get("conversation_id", conversation_id)
        for step in body.get("trace", []):
            print("   ·", step)
        print("agent>", body.get("result", "").strip())
    except Exception as e:
        print("error:", e)
