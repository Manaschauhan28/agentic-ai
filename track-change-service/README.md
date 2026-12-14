# Track Change Service: Architecture and System Design

Design for the production **Track Change Service (TCS)**: it applies the tracked changes of a Word document (`.doc`/`.docx`) to the corresponding editorial XML and emits `atict:add` (insertion), `atict:del` (deletion) and `atict:chgm` (formatting-only change). Governing principle: **"LLM proposes; deterministic code disposes."**

**Status:** draft for review, written 2026-12-12 · **Documentation only:** no application code, infrastructure or Docker file was changed. The foundation is the [Agentic AI knowledge base](../agentic-ai/README.md) (chapters 02, 03, 04, 06, 08, 09, 10, 11 and the verified examples).

> **Read this first.** The repository is **not greenfield**. The existing `Quantum-Change-Updater` already implements most of the pipeline for both streams. This design **evolves** it ([ADR-001](adr/ADR-001-evolve-existing-service.md)). Three findings shape everything: (1) the service runs ADK **1.38.0**, which has no `Workflow`; (2) the `atict:*` elements are **declared in no DTD/XSD** in the repository; (3) there is **no authentication** on any route. See [01](01-existing-code-assessment.md).

## Documents

| # | Document | Answers |
|---|---|---|
| 00 | [Requirements and assumptions](00-requirements-and-assumptions.md) | What must be built; every assumption; 15 open questions with defaults; the precedence amendment |
| 01 | [Existing code assessment](01-existing-code-assessment.md) | What exists, versions, reuse/refactor/replace table, gaps, schema finding, doc drift |
| 02 | [High-level architecture](02-high-level-architecture.md) | End-to-end, two streams, code-vs-LLM, scale to 10,000 pages, deployment topology, orchestration layers |
| 03 | [PG pipeline](03-pg-pipeline.md) | Profiles, mapping with no mapping data, schema gates, `.doc` handling, onboarding |
| 04 | [Analytical pipeline](04-analytical-pipeline.md) | Gate ladder, added-content classification, special instructions |
| 05 | [Style Engine](05-style-engine.md) | Learning, families, storage, versioning, review, retrieval, evaluation |
| 06 | [Agent and workflow design](06-agent-and-workflow-design.md) | ADK `Workflow` graph, agents, contracts, gates, context isolation, model path |
| 07 | [Memory and data design](07-memory-and-data-design.md) | Short/long-term memory, DynamoDB tables and access patterns, S3 layout, secrets, retention |
| 08 | [Reliability and failure handling](08-reliability-and-failure-handling.md) | State machine, per-change statuses, taxonomy, retries, resume, throttling, poison files |
| 09 | [Security and audit](09-security-and-audit.md) | Findings, roles, prompt injection, parsing safety, audit trail |
| 10 | [Evaluation and quality](10-evaluation-and-quality.md) | The "<5%" metric, evaluation bootstrap and bias, CI gates, monitoring |
| 11 | [Observability and cost](11-observability-and-cost.md) | Traces, metrics, token and cost tracking, dashboards, alerts |
| 12 | [Deployment and operations](12-deployment-and-operations.md) | ECS layout, scaling, CI/CD, rollout, runbooks |
| 13 | [Vibe editor integration](13-vibe-editor-integration.md) | Result and provenance contract, review decisions |
| 14 | [Roadmap and risks](14-roadmap-and-risks.md) | Phases, MVP slice, risks, decisions needing input |
| ADR | [Decision records](adr/README.md) | 14 records with alternatives, trade-offs, failure modes, tests |

## How the documents relate

```mermaid
flowchart TD
    R[README] --> D00[00 Requirements]
    D00 --> D01[01 Existing code]
    D01 --> D02[02 Architecture]
    D02 --> D03[03 PG pipeline]
    D02 --> D04[04 Analytical pipeline]
    D04 --> D05[05 Style Engine]
    D03 --> D06[06 Agents and workflow]
    D04 --> D06
    D02 --> D07[07 Data design]
    D05 --> D07
    D06 --> D08[08 Reliability]
    D07 --> D08
    D08 --> D13[13 Vibe editor contract]
    D06 --> D09[09 Security]
    D08 --> D10[10 Evaluation]
    D13 --> D10
    D10 --> D11[11 Observability and cost]
    D02 --> D12[12 Deployment]
    D11 --> D12
    D12 --> D14[14 Roadmap and risks]
    D10 --> D14
    D00 -.questions.-> D14
    ADR[ADRs 001-014] -.record decisions from.-> D02
    ADR -.-> D03
    ADR -.-> D05
    ADR -.-> D06
    ADR -.-> D07
    ADR -.-> D08
    ADR -.-> D10
```

Suggested reading orders: **executives** README, 00, 14; **architects** 01, 02, 06, 07, ADRs; **engineers** 03-06, 08, 13; **QA/audit** 10, 09, 13; **platform** 07, 11, 12.

## Evidence tags

**[VERIFIED]** read in code or documentation, or executed here · **[ASSUMED]** a design assumption we chose · **[UNVERIFIED]** not checked · **[UNRUN]** read but not executed.

What was executed for this design: importing `google.adk.Workflow` in the service's Python (fails on 1.38.0); reading the `google-adk 2.16.1` wheel (Workflow, `node()`, `RetryConfig`, `LlmAgent`, `LiteLlm` capabilities, session services); lxml DTD validation of a detached subtree (works) and of a non-global XSD element (fails); LiteLLM's local model map for Bedrock Claude entries; exact Clopper-Pearson sample sizes. What was **not** possible: calls to Bedrock or the gateway (no credentials), a full `pip` dependency resolution of ADK 2.16.1 with the service's pins (package index unreachable), running the service's test suite.

## Glossary

| Term | Meaning |
|---|---|
| TCS / QCU | Track Change Service (this design) / Quantum-Change-Updater (the existing code it evolves) |
| Change | One tracked revision extracted from Word (`RevisionEvent`, id `event_id`/`change_id`) |
| Mapping | The link from a change to an XML location (target) |
| Unit / shard | A section of XML plus its aligned Word range and changes, processed independently |
| Planner / merger | Workers for whole-document preparation / for splicing, markup, verification and publication |
| Global pass | Serial processing of changes that cannot be sharded (footnotes, TOC, moves, cross-section) |
| Profile | The resolved processing context: schema, content processor, style and rules |
| PG / Analytical | The two content streams |
| Pub | An Analytical publication (280+); `pub_info` in the request |
| Style profile | Learned, versioned description of how a pub tags content (Pydantic, stored in S3) |
| Style family | A base profile shared by similar pubs; pubs add sparse overrides |
| GDS list | The list of all unique tags across files (not pub-specific); not in the repository |
| Instruction rule | A structured, checkable rule parsed from free-text instructions |
| Gate | A deterministic check a proposal must pass before it is applied |
| Proposal | An output of a rule, LLM or agent that has not yet been applied |
| `plan_hash` | SHA-256 of the canonical applied edit; the idempotency key |
| Accepted / rejected view | The XML with all changes accepted / rejected; rejected must equal the source |
| SER | Silent Error Rate: wrong-or-omitted-without-a-flag changes over changes needing action |
| Needs review | A change with a proposal that was not applied; surfaced for an editor |
| Vibe editor | The future UI where editors review and adjust the service's output |
| ADK / LiteLLM / Bedrock | Google Agent Development Kit / the LLM access library / AWS model service |
| Gateway | The AI gateway through which QCU reaches Claude today |
| JOBS tables | DynamoDB tables owned by intake services that track file status; TCS hands off through existing code |
| KB | The Agentic AI Knowledge Base in `docs/agentic-ai/` |

## Key conclusions

1. **Evolve, do not rewrite.** The mapping, patching, marker-derivation and verification code is the asset; the gaps are around it ([01](01-existing-code-assessment.md)).
2. **The LLM never writes XML.** It picks from closed candidate sets or roles; code builds markup from templates and applies it behind schema, style, rule, confidence and invariant gates ([06](06-agent-and-workflow-design.md)).
3. **One tool-loop agent, no supervisor.** Everything else is code or a single-turn schema-constrained node ([ADR-014](adr/ADR-014-agents-vs-workflow-nodes.md)).
4. **Scale by sharding on aligned document structure**, with a serial global pass and strict merge invariants ([ADR-006](adr/ADR-006-sharding-by-document-structure.md)).
5. **Job orchestration on SQS + ECS + DynamoDB**, unit graphs on ADK 2.x `Workflow`, no Step Functions for now ([ADR-003](adr/ADR-003-orchestration-layers.md), [ADR-002](adr/ADR-002-adk-2x-workflow.md)).
6. **Per-change status is primary**, file outcome derived; partial completion is the normal case ([ADR-009](adr/ADR-009-result-contract.md)).
7. **The "<5%" target is a silent-error rate per change with a confidence bound**, measured by probability-sampled audits, not by files nobody commented on ([ADR-010](adr/ADR-010-error-metric-and-evaluation-set.md)).
8. **Styles are learned offline into structured, hashed, human-approved profiles organised in families**; instructions become closed-vocabulary rules ([05](05-style-engine.md), [ADR-008](adr/ADR-008-instructions-as-structured-rules.md)).
