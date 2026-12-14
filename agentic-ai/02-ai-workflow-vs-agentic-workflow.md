# 02 - AI Workflow vs Agentic Workflow

**Prerequisites:** ch.01. **Last verified:** 2026-12-11

**Learning objectives:** choose per step between code and LLM; design hybrid pipelines;
justify not giving the LLM control of everything.

## Four kinds of workflow

| Kind | Control flow | Example |
|------|-------------|---------|
| Traditional automation | Fixed code/graph | ETL job |
| LLM-powered workflow | Fixed graph, LLM at nodes | Summarise then email |
| Agentic workflow | LLM chooses next step | Research assistant |
| Hybrid | Code owns the graph; agents own bounded sub-decisions | Our document pipeline |

## Detailed comparison

| Dimension | Workflow (code-controlled) | Agentic (LLM-controlled) |
|-----------|---------------------------|--------------------------|
| Transitions | Programmatic | Model-chosen |
| Branching | `if`/routes on validated values | Model picks tools/agents |
| Retry/recovery | Explicit policy per node | Model may or may not retry sensibly |
| Parallelism | Declared fan-out | Depends on model emitting parallel calls |
| Sequential steps | Guaranteed order | Not guaranteed |
| Human approval | A node that always pauses | Needs a confirmation tool/callback |
| Long-running | Checkpoint per node | Must persist whole loop state |
| Auditability | High: path is the graph | Lower: path is emergent |
| Cost | Predictable | Variable |
| Handles unknown unknowns | Poorly | Better |

## Engineering rule

Use the **least autonomy that solves the problem**. Add LLM control only where the next step
genuinely cannot be written as code in advance.

## Worked example: document in, XML updated

Pipeline: input -> extraction -> classification -> validation -> update -> final verification.

| Step | Implementation | Why |
|------|----------------|-----|
| Validate file type / size | Deterministic | Rules are exact |
| Convert DOC to DOCX | Deterministic tool | Binary format conversion |
| Extract OOXML tracked changes | Deterministic | `w:ins`/`w:del` parsing is exact |
| Classify change (typo vs substantive vs structural) | Rules first, **LLM** for ambiguous | Semantics |
| Map change to XML target | Exact-id match in code; **LLM** only on ambiguity | Ambiguity is the LLM's job |
| Produce update plan | **LLM** proposes structured plan | Needs interpretation |
| Validate plan against schema and mapping | Deterministic | Safety gate |
| Apply patch to XML | Deterministic | Must be exact and reversible |
| Verify result (schema valid, diff matches plan) | Deterministic | Independent check |
| Escalate low-confidence items | Human review | Accountability |

```mermaid
flowchart TD
    A[Upload] --> B[Validate + convert]
    B --> C[Extract tracked changes]
    C --> D{Rule-resolvable?}
    D -- yes --> F[Plan from rules]
    D -- no --> E[LLM: classify + propose mapping]
    E --> G{Confidence >= threshold<br/>and schema-valid?}
    G -- no --> H[Human review]
    G -- yes --> F
    H --> F
    F --> I[Deterministic validation]
    I --> J[Apply XML patch]
    J --> K[Verify + audit log]
```

**Execution flow.** Code does everything it can. Only changes the rules cannot resolve go to
the LLM, whose output must pass schema and confidence gates, otherwise a human decides. Every
accepted plan is validated again before a deterministic patcher applies it, and a verifier
independently checks the result.

## Why full LLM control is usually a poor decision

1. **Error compounding:** per-step reliability multiplies; ten 95% steps are about 60% overall.
2. **Irreversibility:** a model that can write XML directly can corrupt it.
3. **Unbounded cost and latency.**
4. **Unauditable paths** and harder compliance.
5. **Needless:** deterministic steps get slower, costlier and *less* reliable when delegated.

## When agentic control *is* right

The path depends on intermediate findings you cannot enumerate (debugging, open research,
exploring unfamiliar systems), errors are recoverable, and bounded budgets exist.

## How it fails and how to test

| Failure | Test |
|---------|------|
| LLM chosen where rule works | Review: could this node be an `if`? |
| Missing gate between LLM and writer | Property test: no write tool reachable without validated plan |
| Branch never taken | Route-coverage tests (ch.10) |
