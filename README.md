# AgentCore Agent: local prototype

A working AI agent built on **Amazon Bedrock AgentCore**, running fully on a laptop against a local LLM.
The same code deploys to AWS AgentCore Runtime unchanged; only the model setting changes.

![Chat UI talking to the agent, with the tool-call trace expanded](docs/chat-ui.png)

*The chat UI ([agentcore-ui](https://github.com/satyacmarivada-creator/agentcore-ui)) talking to this agent.
For "What is 1250.75 + 349.25?" the model chose the `add` tool, the tool computed 1600.0, and the model
wrote the answer. For a general question it answered directly, with no tool call. Every step is traced.*

## What this shows

- **An agent that runs as an AgentCore service locally.** It exposes the same HTTP contract AWS uses
  (`POST /invocations`, `GET /ping`) on port 8080.
- **Tool use.** The model decides when to call Python functions (here an `add` tool) and uses their results.
- **Swappable LLM.** A local model through Ollama (no cloud cost, no data leaves the machine) or Amazon Bedrock,
  chosen with one environment variable.
- **Full execution trace.** Every model call and tool call is recorded and returned with each answer,
  so you can see *how* the agent reached its answer, not just the answer.
- **A browser chat UI** for trying it, in a separate repository.

## Architecture

```mermaid
flowchart LR
    U[User] --> UI["Chat UI<br/>React + Vite<br/>:5173"]
    UI -- "POST /invocations" --> APP
    subgraph AG["Agent (this repo) :8080"]
        APP["AgentCore app<br/>bedrock-agentcore SDK"] --> LOOP["Agent loop<br/>Strands Agents"]
        LOOP <--> TOOLS["Tools<br/>add()"]
        LOOP -. hooks .-> TR["Tracer<br/>model + tool steps"]
    end
    LOOP <--> LLM{{"LLM"}}
    LLM --- OL["Ollama, local<br/>qwen2.5:3b"]
    LLM --- BR["Amazon Bedrock<br/>Claude etc."]
```

| Layer | Used here | Notes |
|---|---|---|
| Hosting contract | `bedrock-agentcore` (`BedrockAgentCoreApp`) | Same server locally and in AWS |
| Agent loop and tools | `strands-agents` | Could be LangGraph, CrewAI or plain code |
| LLM | Ollama locally, or Bedrock | `LLM_PROVIDER=ollama` (default) or `bedrock` |
| Tracing | Strands hooks (`Tracer` in `agent.py`) | Returned in each response as `trace` |
| Deploy CLI | `bedrock-agentcore-starter-toolkit` (`agentcore`) | For AWS AgentCore Runtime |

## About AgentCore

Amazon Bedrock AgentCore is a set of AWS services for running agents in production:
**Runtime** (serverless hosting), **Memory**, **Gateway** (tools and MCP), **Identity**, **Observability**,
**Code Interpreter** and **Browser**.

AgentCore does not supply an LLM and does not require a particular agent framework. Its SDK wraps your code in
an HTTP server, and that server runs the same on a laptop as in AWS. So development needs no AWS account.

## Findings so far

Measured on a laptop CPU, with no GPU:

| Model | Tool question | Direct question | Tool-use reliability |
|---|---|---|---|
| `qwen2.5:3b` (local) | ~12 s | ~4 s | Good for matching tools; misuses tools when none fits |
| `mistral` 7B (local) | ~57 s | n/a | Sometimes writes a tool call as text instead of making it |

- **Small models over-use the tools they have.** Asked to divide, `qwen2.5:3b` called `add` three times,
  noticed the results were wrong, then did the division itself. The trace made this visible.
  The fixes are tools that match the task, precise tool descriptions, and a system prompt.
  Larger models choose tools far more reliably.
- **The trace is essential.** A correct final answer does not mean the tool was used. Only the trace shows that.

## Run locally (no AWS needed)

Requires Python 3.10+ and [Ollama](https://ollama.com).

```bash
ollama pull qwen2.5:3b

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python agent.py          # agent on http://localhost:8080
```

Then talk to it in one of these ways:
- **Browser:** run [agentcore-ui](https://github.com/satyacmarivada-creator/agentcore-ui) and open http://localhost:5173
- **Terminal:** `python3 chat.py`
- **curl:**
  ```bash
  curl -X POST localhost:8080/invocations -H 'Content-Type: application/json' \
       -d '{"prompt":"What is 21.5 + 20.5?"}'
  ```

Settings (environment variables):

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` or `bedrock` |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Any model pulled into Ollama |
| `OLLAMA_HOST` | `http://localhost:11434` | Where Ollama runs |
| `BEDROCK_MODEL_ID` | Claude Sonnet 4.5 (US) | Used when `LLM_PROVIDER=bedrock` |

On WSL with Ollama installed on Windows, set `networkingMode=mirrored` in `%USERPROFILE%\.wslconfig` so that
`localhost:11434` reaches it.

## Use Amazon Bedrock instead (needs AWS credentials and Bedrock model access)

```bash
LLM_PROVIDER=bedrock AWS_REGION=us-east-1 python agent.py
```

## Deploy to AgentCore Runtime

```bash
agentcore configure -e agent.py      # writes .bedrock_agentcore.yaml
agentcore launch                     # builds in AWS CodeBuild and deploys
agentcore invoke '{"prompt":"hi"}'
```

A deployed agent cannot reach a local Ollama, so use Bedrock or another hosted model endpoint there.

## Next steps

1. Better tools: a general `calculate` tool, precise descriptions and a system prompt.
2. Streaming responses, so answers appear as they are generated.
3. **AgentCore Memory**: conversation history that survives restarts.
4. **AgentCore Gateway**: expose existing APIs to the agent as tools.
5. Deploy to **AgentCore Runtime** with a Bedrock model, with traces in CloudWatch.

## Files

- `agent.py`: the agent (AgentCore app, Strands agent, `add` tool, model switch, tracer)
- `chat.py`: terminal chat client that prints the trace
- `requirements.txt`: Python dependencies
- `docs/chat-ui.png`: screenshot
