"""Minimal AgentCore agent.

LLM_PROVIDER=ollama (default) -> local model via Ollama, no AWS needed
LLM_PROVIDER=bedrock          -> Amazon Bedrock, needs AWS credentials
"""
import os

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent, tool
from strands.hooks import (
    AfterModelCallEvent, AfterToolCallEvent, BeforeModelCallEvent, BeforeToolCallEvent, HookProvider,
)

app = BedrockAgentCoreApp()


@tool
def add(a: float, b: float) -> float:
    """Add two numbers."""
    return a + b


def build_model():
    if os.getenv("LLM_PROVIDER", "ollama") == "bedrock":
        from strands.models import BedrockModel
        return BedrockModel(model_id=os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-5-20250929-v1:0"))
    from strands.models.ollama import OllamaModel
    return OllamaModel(
        host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        model_id=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
    )


class Tracer(HookProvider):
    """Records each step of the agent loop: model calls and tool calls."""

    def __init__(self):
        self.steps = []

    def log(self, line):
        self.steps.append(line)
        print("[trace]", line, flush=True)

    def register_hooks(self, registry, **kwargs):
        registry.add_callback(BeforeModelCallEvent, lambda e: self.log("LLM call ->"))
        registry.add_callback(AfterModelCallEvent, self.after_model)
        registry.add_callback(BeforeToolCallEvent, self.before_tool)
        registry.add_callback(AfterToolCallEvent, self.after_tool)

    def after_model(self, e):
        if e.stop_response:
            text = " ".join(c["text"] for c in e.stop_response.message["content"] if "text" in c)
            self.log(f"LLM done  <- stop_reason={e.stop_response.stop_reason} text={text[:80]!r}")
        else:
            self.log(f"LLM error <- {e.exception}")

    def before_tool(self, e):
        found = "" if e.selected_tool else "  (UNKNOWN TOOL)"
        self.log(f"TOOL call -> {e.tool_use['name']}({e.tool_use['input']}){found}")

    def after_tool(self, e):
        out = " ".join(c.get("text", "") for c in e.result.get("content", []))
        self.log(f"TOOL done <- {e.tool_use['name']} status={e.result.get('status')} result={out!r}")


tracer = Tracer()
agent = Agent(model=build_model(), tools=[add], hooks=[tracer])


@app.entrypoint
def invoke(payload):
    tracer.steps = []
    result = agent(payload.get("prompt", "Hello"))
    return {"result": str(result), "trace": tracer.steps}


if __name__ == "__main__":
    app.run()  # serves POST /invocations and GET /ping on :8080
