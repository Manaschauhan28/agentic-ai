# 11 - Advanced Agentic AI Patterns

**Prerequisites:** ch.01-10. **Last verified:** 2026-12-11

Evidence note: pattern descriptions here are engineering synthesis. Claims about *relative effectiveness* (especially debate and reflection) vary by task and model; measure on your own eval set (ch.10) before adopting.

## Pattern index

| Pattern | Problem |
|---|---|
| Planner-executor | Long tasks fail when the model improvises each step. |
| Reflection / self-critique | First drafts contain checkable errors. |
| Generator-critic | Separate roles reduce self-confirmation. |
| Multi-agent debate | Explore competing answers. |
| Dynamic routing | Different inputs need different handlers. |
| Hierarchical planning | Goals too big for one plan. |
| Dynamic tool / skill loading | Too many tools degrade selection and bloat context. |
| Handoffs / delegation | Specialist should own part of the task. |
| Human approval | Irreversible or low-confidence actions. |
| Checkpointing / resumable execution | Long runs must survive crashes and waits. |
| Event-driven / long-running agents | Work triggered by external events over days. |
| Multi-agent memory | Agents need shared knowledge without sharing everything. |
| Agentic RAG | Single-shot retrieval misses needed context. |
| Hybrid AI + deterministic | Need AI flexibility with guaranteed safety. |

## Planner-executor

- **Problem:** Long tasks fail when the model improvises each step.
- **Architecture:** Planner emits a structured plan; executor (code or agent) runs steps; replanner on failure.
- **Execution sequence:** Plan -> validate -> execute step -> observe -> (replan | next).
- **Advantages:** Auditable, reviewable plans; cheap executors.
- **Limitations:** Plans go stale; planner can omit steps.
- **Failure scenarios:** Executor hits a missing precondition; plan loops on replan.
- **When not to use:** Tasks of 1-3 obvious steps.

## Reflection / self-critique

- **Problem:** First drafts contain checkable errors.
- **Architecture:** Same or second model critiques output against criteria, then revises.
- **Execution sequence:** Generate -> critique -> revise (bounded rounds).
- **Advantages:** Improves checkable quality.
- **Limitations:** Extra cost; critic can approve wrong answers or oscillate.
- **Failure scenarios:** Endless revise loops; critic shares generator's bias.
- **When not to use:** Subjective tasks without criteria; where a deterministic check exists (use that).

## Generator-critic

- **Problem:** Separate roles reduce self-confirmation.
- **Architecture:** Two agents with different instructions (ideally different models); critic returns structured verdict.
- **Execution sequence:** Generate -> critic verdict -> accept | revise.
- **Advantages:** Clear roles; testable critic.
- **Limitations:** Doubles cost.
- **Failure scenarios:** Rubber-stamping critic.
- **When not to use:** When a schema/validator can decide.

## Multi-agent debate

- **Problem:** Explore competing answers.
- **Architecture:** Several agents argue; a judge decides.
- **Execution sequence:** Round-robin argue -> judge.
- **Advantages:** Surfaces alternatives.
- **Limitations:** Expensive; agents converge on confident errors; evidence for gains is mixed on many tasks.
- **Failure scenarios:** Groupthink; judge bias.
- **When not to use:** Anything with a verifiable answer; cost-sensitive paths.

## Dynamic routing

- **Problem:** Different inputs need different handlers.
- **Architecture:** Cheap classifier routes to a specialist/workflow branch.
- **Execution sequence:** Classify -> route -> handler.
- **Advantages:** Cost control; focus.
- **Limitations:** Router errors cascade.
- **Failure scenarios:** Misroute; ambiguous fallthrough.
- **When not to use:** Single homogeneous task.

## Hierarchical planning

- **Problem:** Goals too big for one plan.
- **Architecture:** High-level planner -> sub-planners -> executors.
- **Execution sequence:** Decompose recursively with depth limit.
- **Advantages:** Scales scope.
- **Limitations:** Latency; error propagation.
- **Failure scenarios:** Depth blow-up.
- **When not to use:** Shallow tasks.

## Dynamic tool / skill loading

- **Problem:** Too many tools degrade selection and bloat context.
- **Architecture:** Registry + on-demand loading (ADK skills, toolset filtering).
- **Execution sequence:** Pick skill -> load instructions/tools -> act.
- **Advantages:** Smaller context; modular.
- **Limitations:** Wrong skill selected; load latency.
- **Failure scenarios:** Skill not found; stale registry.
- **When not to use:** Few static tools.

## Handoffs / delegation

- **Problem:** Specialist should own part of the task.
- **Architecture:** `sub_agents` transfer or `AgentTool` call.
- **Execution sequence:** Supervisor -> specialist -> structured result.
- **Advantages:** Specialisation; least privilege.
- **Limitations:** Lost context; overhead.
- **Failure scenarios:** Ping-pong between agents (bound hops).
- **When not to use:** Single-domain work.

## Human approval

- **Problem:** Irreversible or low-confidence actions.
- **Architecture:** Workflow pauses at a review node; resumes on decision.
- **Execution sequence:** Propose -> pause -> approve/reject/edit -> continue.
- **Advantages:** Accountability.
- **Limitations:** Latency; reviewer fatigue.
- **Failure scenarios:** Approval queue stalls; rubber-stamping.
- **When not to use:** Cheap reversible actions.

## Checkpointing / resumable execution

- **Problem:** Long runs must survive crashes and waits.
- **Architecture:** Persist state after each node; resume from last checkpoint (ADK Workflow reconstructs from session events).
- **Execution sequence:** Run node -> persist -> next; on restart replay.
- **Advantages:** Durability.
- **Limitations:** Needs idempotent nodes and persistent storage.
- **Failure scenarios:** Replayed side effects.
- **When not to use:** Short stateless calls.

## Event-driven / long-running agents

- **Problem:** Work triggered by external events over days.
- **Architecture:** Queue/webhook triggers agent runs keyed by session.
- **Execution sequence:** Event -> load session -> run -> persist.
- **Advantages:** Decoupled, scalable.
- **Limitations:** Ordering and duplicate delivery.
- **Failure scenarios:** Duplicate events cause double actions (idempotency keys).
- **When not to use:** Interactive chat.

## Multi-agent memory

- **Problem:** Agents need shared knowledge without sharing everything.
- **Architecture:** Namespaced shared store with read/write permissions per agent.
- **Execution sequence:** Agent writes through policy -> store -> scoped retrieval.
- **Advantages:** Continuity.
- **Limitations:** Contamination, leakage.
- **Failure scenarios:** One agent poisons shared facts.
- **When not to use:** Isolated tasks.

## Agentic RAG

- **Problem:** Single-shot retrieval misses needed context.
- **Architecture:** Agent decides what/when to retrieve, reformulates queries, checks sufficiency.
- **Execution sequence:** Query -> retrieve -> judge -> (re-query | answer).
- **Advantages:** Better recall on hard questions.
- **Limitations:** Cost; loops.
- **Failure scenarios:** Retrieval churn.
- **When not to use:** Simple lookups: fixed RAG is cheaper.

## Hybrid AI + deterministic

- **Problem:** Need AI flexibility with guaranteed safety.
- **Architecture:** Code owns graph/validation/writes; LLM only proposes (see below).
- **Execution sequence:** Propose -> validate -> gate -> apply -> verify.
- **Advantages:** Safety, auditability.
- **Limitations:** More engineering.
- **Failure scenarios:** Validator too lenient.
- **When not to use:** Pure exploration tasks.


## Reference implementation: LLM proposes, deterministic code disposes [RUN: 5 passed]

This is the hybrid pattern for the document-to-XML system. The proposer is any agent returning
a dict; the guard validates schema, known ids and confidence; only then does deterministic
code apply the plan, idempotently. Low-confidence or invalid proposals go to human review and
**never touch the XML** (tests assert this).

```python
"""LLM proposes; deterministic code disposes. The proposer is a stub here; swap in an agent."""
from __future__ import annotations
import hashlib, json
from typing import Literal, Protocol
from pydantic import BaseModel, Field, ValidationError

class Operation(BaseModel):
    op: Literal["replace_text", "insert_after", "delete"]
    xml_id: str = Field(pattern=r"^sec-\d+$")
    text: str | None = Field(default=None, max_length=2000)

class Plan(BaseModel):
    change_id: str
    operations: list[Operation] = Field(min_length=1, max_length=20)
    confidence: float = Field(ge=0, le=1)

class Proposer(Protocol):
    async def propose(self, change_text: str) -> dict: ...

CONFIDENCE_THRESHOLD = 0.8
KNOWN_IDS = {"sec-1", "sec-2", "sec-12"}

def plan_hash(plan: Plan) -> str:
    return hashlib.sha256(json.dumps(plan.model_dump(), sort_keys=True).encode()).hexdigest()

def validate(raw: dict) -> tuple[Plan | None, str]:
    try:
        plan = Plan.model_validate(raw)
    except ValidationError as e:
        return None, f"schema: {e.error_count()} error(s)"
    unknown = [o.xml_id for o in plan.operations if o.xml_id not in KNOWN_IDS]
    if unknown:
        return None, f"unknown ids: {unknown}"
    if plan.confidence < CONFIDENCE_THRESHOLD:
        return None, "low confidence -> human review"
    return plan, "ok"

APPLIED: set[str] = set()   # idempotency ledger (use a DB in production)

def apply_plan(plan: Plan, xml: dict[str, str]) -> dict[str, str]:
    key = plan_hash(plan)
    if key in APPLIED:
        return xml                       # idempotent no-op
    out = dict(xml)
    for o in plan.operations:
        if o.op == "replace_text":
            out[o.xml_id] = o.text or ""
        elif o.op == "delete":
            out.pop(o.xml_id, None)
    APPLIED.add(key)
    return out

async def handle(proposer: Proposer, change_text: str, xml: dict[str, str]):
    raw = await proposer.propose(change_text)
    plan, why = validate(raw)
    if plan is None:
        return {"status": "needs_review", "reason": why}, xml
    return {"status": "applied", "plan_hash": plan_hash(plan)}, apply_plan(plan, xml)
```

```mermaid
flowchart LR
    P[Agent proposes plan] --> S{Schema valid?}
    S -- no --> H[Human review]
    S -- yes --> I{Ids exist?}
    I -- no --> H
    I -- yes --> C{Confidence >= 0.8?}
    C -- no --> H
    C -- yes --> A[Deterministic apply<br/>idempotent]
    A --> V[Verify + audit]
```

**Execution flow.** Every gate has a single exit to human review. Only a plan passing all three
gates reaches the applier, which uses a hash of the plan as an idempotency key so replays after a
crash do nothing. Production additions: persist the ledger, run an independent verifier after
apply, log the plan hash with the approver identity, and add a real-model proposer behind the `Proposer` protocol.
