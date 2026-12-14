# 08 - Context Engineering and Memory

**Prerequisites:** ch.01, 04. **Last verified:** 2026-12-11

**Learning objectives:** assemble context deliberately; isolate context between agents;
design memory with explicit write and retrieval policies.

## Context window mechanics

The model sees one bounded sequence per call. Everything competes for it: system
instructions, tool schemas, history, retrieved data, tool outputs. Costs and error rates
rise with length, and relevant facts can be missed in long contexts, so treat context as a
budget, not a bucket.

## Context assembly

Each turn, decide:

| Element | Policy |
|---------|--------|
| Instructions | Short, role-specific |
| Tools | Only those needed for this agent/step |
| History | Recent turns verbatim; older summarised; or none (`include_contents` on ADK `LlmAgent`) |
| Retrieved facts | Top-k, with sources |
| State | Inject specific keys, not the whole dict |
| Tool outputs | Truncate/summarise large payloads before they enter history |

## Compression, isolation, pollution

- **Compression:** summarise old turns; store large artifacts outside the window and pass references (ADK artifacts).
- **Isolation:** each specialist gets a scoped task, not the supervisor's full transcript.
- **Pollution:** irrelevant or contradictory content degrades decisions; typical sources are
  verbose tool output, stale history and instructions meant for another agent.

### Preventing unnecessary context between agents

1. Pass **structured task objects**, not transcripts.
2. Return **schema-validated results**, not narratives.
3. Store bulky data (documents, XML) in artifacts/DB; pass IDs.
4. Use `temp:` state for scratch values that must not persist.
5. Review actual LLM requests in traces to confirm what each agent saw.

```python
from pydantic import BaseModel, Field

class MappingTask(BaseModel):
    change_id: str
    change_text: str = Field(max_length=2000)
    candidate_xml_ids: list[str] = Field(max_length=20)   # not the whole document

class MappingResult(BaseModel):
    change_id: str
    xml_id: str | None
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(max_length=500)
```

## Memory architecture

```mermaid
flowchart TD
    U[User turn] --> A[Agent]
    A <--> WM[Working memory<br/>session events + state]
    A <--> LT[(Long-term memory<br/>search by similarity / key)]
    A --> W{Write policy}
    W -- worth keeping --> LT
    W -- ephemeral --> X[discard]
    DOCS[(Knowledge base)] -->|RAG retrieval| A
```

**Execution flow.** Working memory is the session. After or during a turn a *write policy*
decides what, if anything, is persisted to long-term memory. At the next turn, retrieval
pulls relevant memories or documents into context. RAG and memory both retrieve; RAG reads
a curated corpus, memory stores what the *agent learned* about users or tasks.

| Type | Holds | Example |
|------|-------|---------|
| Working | Current task context | Active plan |
| Episodic | Past interactions/events | "Last run failed on section 4" |
| Semantic | Facts | "Doc type X maps to schema Y" |
| Procedural | How to do things | Skills, playbooks |

## RAG vs memory

| | RAG | Memory |
|---|-----|--------|
| Source | Curated external corpus | Agent/user interactions |
| Writes | Offline ingestion | Online, policy-driven |
| Risk | Stale/irrelevant docs | Storing wrong or sensitive facts |

## Write policies

Write only on explicit signals (user states a preference, task outcome confirmed), tag with
source and time, never store secrets or unvalidated model claims as facts, support deletion.
In ADK, memory services available in the installed package: in-memory, SQLite,
Vertex AI Memory Bank and Vertex AI RAG; the tools `load_memory` and `preload_memory` exist.
Behaviour of each backend was not exercised here.

## How it fails; how to test

| Failure | Test |
|---------|------|
| Memory poisoning | Inject adversarial "facts"; assert write policy rejects |
| Context bloat | Assert request token counts under budget in integration tests |
| Cross-user leakage | Multi-tenant test: user A memory never retrieved for B |
