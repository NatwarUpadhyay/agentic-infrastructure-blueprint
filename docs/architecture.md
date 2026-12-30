# Architecture

## High-level design

This is the architecture of the code in this repo today. The policy, approval,
audit, plan, CLI, and report modules are pure local code with no cloud calls.
The LLM loop and Azure CLI execution in `agent/agent.py` are a learning
scaffold: the LLM call needs a user key, and the Azure CLI call is simulated.

```mermaid
flowchart LR
  subgraph UI[React control plane]
    Approval[HITL approval page]
  end
  subgraph Local[Pure local modules: no network calls]
    Classify[policy.py: validate, classify, risk, reasons, classify_many]
    Queue[approvals.py: single-use tokens with TTL]
    Audit[audit_log.py: append-only JSONL events, not tamper-proof]
    Plan[plan.py: safe JSON argument parser]
    Card[report.py: Markdown approval card]
    CLI[policy_cli.py: exit 0 allow, 2 approve, 3 reject, 4 invalid]
  end
  subgraph Agent[LLM agent scaffold: external calls]
    Loop[agent.py: LLM proposes az argument list]
    Exec[Azure CLI execution: simulated]
  end
  subgraph External[References: not run in CI]
    OR[OpenRouter LLM]
    Neo4j[(Neo4j state graph)]
    ITSM[Java ITSM webhook mock]
  end
  Loop -->|proposed args| Classify
  Classify -->|allow| Exec
  Classify -->|approve| Queue
  Queue --> Approval
  Approval -->|approve| Exec
  Plan --> Classify
  CLI --> Classify
  Classify --> Card
  Queue --> Audit
  Loop -. optional state query .-> Neo4j
  Loop --> OR
  Exec -. simulated failure alert .-> ITSM
```

## Modules

| Module | Purpose | External calls |
| --- | --- | --- |
| `agent/policy.py` | Argument validation, destructive verb and approval flag detection, risk label, batch summary. | None |
| `agent/approvals.py` | Process-local approval queue: token, TTL, single use, approve or reject, event callback. | None |
| `agent/audit_log.py` | Append JSONL events with `seq` and UTC timestamp; read and flag corrupt lines. Not tamper-proof. | None |
| `agent/plan.py` | Parse an LLM JSON array of arguments and classify it. Never executes. | None |
| `agent/policy_cli.py` | Command-line policy check with exit codes for allow, approve, reject, and invalid input. | None |
| `agent/report.py` | Markdown approval card for a policy decision. | None |
| `agent/agent.py` | Learning scaffold: LLM suggests a command, policy gates it, execution is simulated. | OpenRouter (needs key), Neo4j (not started) |

## Limits

- Approval queue state is in memory; a process restart loses pending tokens.
- The audit log is append-only by convention only. It is not tamper-evident.
- Policy checks are local regular rules. They do not prove a command is safe.
- CI runs only the local policy, approval, audit, plan, CLI, and report tests.
  It does not call OpenRouter, Azure, Neo4j, or the Java webhook service.
