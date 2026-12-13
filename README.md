# AgentCore dev setup

## What AgentCore is
Amazon Bedrock AgentCore is a set of AWS services for hosting agents:
- **Runtime**: runs your agent container (serverless)
- **Memory**, **Gateway** (tools/MCP), **Identity**, **Observability**, **Code Interpreter**, **Browser**

AgentCore does **not** provide an LLM, and it does **not** need you to use a particular agent framework.
The `bedrock-agentcore` SDK wraps your code in an HTTP server:
- `GET /ping`: health check
- `POST /invocations`: calls your `@app.entrypoint`, on port 8080

That server runs on your laptop exactly the way it runs in AWS. Locally, you don't need AWS.

## Pieces
| Layer | Here |
|---|---|
| Hosting contract | `bedrock-agentcore` (BedrockAgentCoreApp) |
| Agent loop + tools | `strands-agents` (could be LangGraph, CrewAI, plain code...) |
| LLM | Ollama (local) or Bedrock (AWS) — `LLM_PROVIDER` env var |
| Deploy CLI | `bedrock-agentcore-starter-toolkit` (`agentcore` command) |

## Run locally (no AWS)
```bash
# one time: install Ollama + a small CPU-friendly model
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:3b

source .venv/bin/activate
python agent.py                      # terminal 1
curl -X POST localhost:8080/invocations -H 'Content-Type: application/json' \
     -d '{"prompt":"What is 21.5 + 20.5? Use the add tool."}'   # terminal 2
```

## Switch to Bedrock (needs AWS credentials and Bedrock model access)
```bash
LLM_PROVIDER=bedrock AWS_REGION=us-east-1 python agent.py
```

## Deploy to AgentCore Runtime (later)
```bash
agentcore configure -e agent.py      # writes .bedrock_agentcore.yaml
agentcore launch                      # builds in CodeBuild, deploys
agentcore invoke '{"prompt":"hi"}'
```
A deployed agent can't reach `localhost` Ollama, so use Bedrock or a hosted endpoint there.
