# Agentic Infrastructure Blueprint

[![CI](https://github.com/NatwarUpadhyay/agentic-infrastructure-blueprint/actions/workflows/ci.yml/badge.svg)](https://github.com/NatwarUpadhyay/agentic-infrastructure-blueprint/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](agent)

A learning-level AI agent scaffolding for Cloud DevOps. Features a React Human-in-the-Loop (HITL) dashboard, Neo4j infrastructure state mapping, and safe Azure CLI execution using Model Context Protocol (MCP)..

## 🧠 Architectural Mindmap

```mermaid
graph TD;
    User[👤 User Intent\nNatural Language] --> Orchestrator

    subgraph Agentic Reasoning Loop
        Orchestrator[🤖 LangChain / OpenRouter\nAgent Orchestrator] 
        Neo4j[(📊 skill: neo4j-graph-mapper\nKnowledge Graph State)]
        Exec[⚡ skill: azure-cli-executor\nSafe Execution Engine]
        Hooks[🔔 skill: enterprise-webhook\nITSM / Java Ticketing]
    end

    subgraph Control Plane
        HITL{🛑 HITL Shield\nIs command destructive?}
    end

    Orchestrator -->|Queries State| Neo4j
    Neo4j -->|Returns Topology| Orchestrator
    
    Orchestrator -->|Proposes 'az' command| HITL
    
    HITL -->|Yes: Requires Approval| UI[🖥️ React UI Dashboard]
    HITL -->|No: Safe| Exec
    
    UI -->|Human Approves| Exec
    Exec -->|If compliance fails| Hooks
```

## 🔄 Interaction Sequence Flow

Here is exactly how the data moves through the blueprint from a user requesting a change to the final execution:

```mermaid
sequenceDiagram
    actor User
    participant UI as Control Plane (React)
    participant Agent as Agent Orchestrator (Python)
    participant Graph as Neo4j (State)
    participant MCP as Azure CLI (Executor)
    participant ITSM as Mock Hook (Java)

    User->>UI: Submit DevOps Request (e.g. "Delete dev group")
    UI->>Agent: Forward Intent
    Agent->>Graph: Query Current Topology / Dependencies
    Graph-->>Agent: Return Infrastructure State
    Agent->>Agent: Evaluate Blast Radius & Draft 'az' commands
    alt is Destructive (Delete/Remove)
        Agent-->>UI: Pause & Request HITL Approval
        UI-->>User: Display command for review
        User->>UI: Approve Execution
        UI->>Agent: Proceed
    end
    Agent->>MCP: Execute Command
    MCP-->>Agent: JSON Execution Result
    alt Compliance Failed
        Agent->>ITSM: Fire Enterprise Webhook (Create Ticket)
    end
    Agent-->>UI: Return Final Status
```

## 🏗️ How It Works (For Copilot / Claude Users)

This repository is built natively for AI Code Assistants (like VS Code Copilot or Claude Code). It utilizes declarative `.md` files to route agent behavior recursively.

1. **`AGENTS.md`**: Registers the `cloud-devops-agent`.
2. **`.instructions.md`**: Restricts the agent to strict blast-radius controls.
3. **`skills/` Directory**: Teaches the agent *how* to use the knowledge graph or execute tools natively via RAG (Retrieval-Augmented Generation).

## 🚀 Getting Started

1. Copy `.env.example` to `.env` and fill in your OpenRouter API Key and Azure credentials.
2. Ensure Docker Desktop / Engine is running.
3. Run `docker-compose up --build -d` to spin up the platform.
4. Access the **Control Plane UI** at `http://localhost:3000`.
5. Access the **Graph Database Maps** at `http://localhost:7474`.

## Security & Guardrails

- **No Hardcoded Secrets:** Strict `.env` segregation.
- **Blast Radius Control:** `agent/policy.py` checks every proposed command before it
  can run. Destructive verbs (`delete`, `remove`, `purge`, `destroy`) return
  `HITL_APPROVAL_REQUIRED` so the React UI can ask a human first.
- **Sanitization:** Arguments with shell characters (`;`, `|`, `&`, `$`, backticks,
  `>`, `<`, newlines), empty arguments, or more than 64 arguments are rejected.
  This is a local rule check, not an LLM check.

## Local policy, approval, and audit modules

All of this code is pure and local. It makes no cloud call and does not execute
any command.

| Module | What it adds |
| --- | --- |
| `agent/policy.py` | Risk label (`low` or `high`), reason details, approval flags (`--yes`, `--force`, `--no-wait`), subshell character rejection, and `classify_many` with per-status counts. |
| `agent/approvals.py` | In-memory approval queue with single-use tokens, TTL expiry, approve/reject, and an event callback. |
| `agent/audit_log.py` | Append-only JSONL event log with `seq` and UTC timestamp. Not tamper-proof. |
| `agent/plan.py` | Parses an LLM JSON argument array, strips think blocks and fences, and classifies it without executing. |
| `agent/policy_cli.py` | `python agent/policy_cli.py '["group", "list"]'`: exit 0 allow, 2 approval required, 3 reject, 4 invalid input. |
| `agent/report.py` | Markdown approval card with status, risk, reason, and the command. |

The high-level design is in [`docs/architecture.md`](docs/architecture.md).

## Tests

```bash
cd agent
pip install pytest
pytest test_policy.py test_portfolio_features.py -q   # 30 tests
```

CI runs these tests and `ruff check` on the policy, approval, audit, plan, CLI,
report, and test files.

## Notes on versions

`agent/requirements.txt` pins the 2023-era `langchain==0.0.315` and
`openai==0.28.1` calls that `agent/agent.py` uses (`ChatOpenAI`, `HumanMessage`).
The policy tests do not import those packages. If you upgrade LangChain,
update the LLM calls in `agent/agent.py` and the prompt format together.
The Azure CLI call is still simulated; real `subprocess` execution is commented
out on purpose.
