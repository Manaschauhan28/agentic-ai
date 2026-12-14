# 00 - Requirements and Assumptions

**Status:** draft · Foundation: [Agentic AI KB](../agentic-ai/README.md) · Governing principle: **"LLM proposes; deterministic code disposes."** ([KB 02](../agentic-ai/02-ai-workflow-vs-agentic-workflow.md), [KB 11](../agentic-ai/11-advanced-agentic-patterns.md))

Evidence tags: **[VERIFIED]** checked in code or by execution; **[ASSUMED]** our design assumption; **[UNVERIFIED]** not checked; **[UNRUN]** read but not executed.

## 1. Purpose

The Track Change Service (TCS) takes a Word file (`.doc` or `.docx`) containing tracked changes and the
corresponding editorial XML, applies the changes to the XML, and returns an updated XML file in which every
change is marked with the fixed markup below. Users are internal legal editors. A future **Vibe editor** lets
humans review and adjust results. TCS is the evolution of the existing `Quantum-Change-Updater` service
([01](01-existing-code-assessment.md)).

| Word change | XML markup (given, fixed) |
|---|---|
| Insertion | `atict:add` |
| Deletion | `atict:del` |
| Formatting-only change | `atict:chgm` |

## 2. Functional requirements

| ID | Requirement | Where designed |
|---|---|---|
| F1 | Accept `.doc`/`.docx` + XML, asynchronously; return job handle | [02](02-high-level-architecture.md), [08](08-reliability-and-failure-handling.md) |
| F2 | Convert `.doc` to `.docx` with verified fidelity or fail visibly | [03](03-pg-pipeline.md) section 6, [ADR-013](adr/ADR-013-doc-conversion-fidelity.md) |
| F3 | Extract every tracked change deterministically | [06](06-agent-and-workflow-design.md) |
| F4 | Anchor each change to an XML node without mapping data | [03](03-pg-pipeline.md), [ADR-005](adr/ADR-005-mapping-strategy.md) |
| F5 | Stream A (PG): 2 jurisdictions x 6 content types, DTD + XSD schemas | [03](03-pg-pipeline.md) |
| F6 | Stream B (Analytical): 280+ pubs, learned styles, free-text instructions | [04](04-analytical-pipeline.md), [05](05-style-engine.md) |
| F7 | Classify added content (paragraph, comment, list item, heading, ...) and generate matching markup | [04](04-analytical-pipeline.md) section 4 |
| F8 | Schema (DTD/XSD) is a hard gate on every applied change and on the final file | [ADR-012](adr/ADR-012-schema-as-hard-gate.md) |
| F9 | Partial completion: apply everything safe, flag the rest, say why | [ADR-009](adr/ADR-009-result-contract.md), [08](08-reliability-and-failure-handling.md) |
| F10 | Emit provenance for the Vibe editor | [13](13-vibe-editor-integration.md) |
| F11 | Handle documents of about 10 to 10,000 pages | [02](02-high-level-architecture.md) section 5, [ADR-006](adr/ADR-006-sharding-by-document-structure.md) |
| F12 | Learn pub styles from clean XMLs; human can edit a learned style | [05](05-style-engine.md) |
| F13 | Parse per-file and per-pub special instructions into checkable rules | [04](04-analytical-pipeline.md) section 5, [ADR-008](adr/ADR-008-instructions-as-structured-rules.md) |

## 3. Non-functional requirements

| ID | Requirement | Notes |
|---|---|---|
| N1 | Error rate below 5% | Defined precisely in [10](10-evaluation-and-quality.md): **silent** error rate per change, with a confidence bound per stratum. Flagged items are not silent errors |
| N2 | Latency not critical; cost, reliability, correctness are | Drives async, cheap deterministic-first design |
| N3 | Python 3.11+, Pydantic, async, type hints, structured logging, pytest | Matches the existing service |
| N4 | ECS compute; DynamoDB, S3, Secrets Manager; task roles preferred | [07](07-memory-and-data-design.md), [09](09-security-and-audit.md) |
| N5 | Claude Sonnet on Bedrock via LiteLLM and Google ADK; model name is configuration | [ADR-011](adr/ADR-011-llm-access-path.md), [06](06-agent-and-workflow-design.md) section 7 |
| N6 | ADK 2.x `Workflow` for orchestration; not the deprecated `SequentialAgent` / `ParallelAgent` / `LoopAgent` | [ADR-002](adr/ADR-002-adk-2x-workflow.md) |
| N7 | Documents and instructions are untrusted data | [09](09-security-and-audit.md) |
| N8 | An LLM never writes the final XML | [06](06-agent-and-workflow-design.md) gates |
| N9 | Public API contract of the current service stays compatible (additive changes only) | [ADR-001](adr/ADR-001-evolve-existing-service.md) |

## 4. Precedence rules

Given:

1. Schema (DTD/XSD) always wins. Instructions can never override it.
2. File-level instruction, then pub-level instruction, then learned pub style, then defaults.
3. If an instruction conflicts with the schema: apply the schema, flag the instruction, record it.

**One proposed amendment (needs a stakeholder decision, Q6).** Insert **document-local precedent**
(the sibling and neighbour conventions inside the *same* XML file being patched) between pub-level
instruction and learned pub style:

`schema > file instruction > pub instruction > document-local precedent > learned pub style > defaults`

*Argument.* A learned style is a pub-wide average. When the file itself shows a different convention
(for example an older edition that tags comments differently), the file is stronger evidence about what a human
editor would write *next to those very paragraphs*. QCU already works this way today (it copies sibling
templates, `patcher._style_template`), so the amendment documents existing behaviour. *Risk:* a file containing
an editor's earlier mistake propagates it; mitigated by the schema gate and by flagging when local precedent
contradicts the learned profile with high confidence. If rejected, local precedent becomes an input to the
classifier only, ranked under learned style. All other documents use the amended order and mark where it
matters.

## 5. Constraints taken from the existing system

- One shared ECS service and ALB path `/quantum_change_updater/*`; Lambda routers (PG and Analytical) POST with GUID, paths, `pub_info`, `release_num`, `content_type`, `master_guid` **[VERIFIED]**.
- The API currently has **no authentication** and no `jurisdiction` or instruction parameter **[VERIFIED]**.
- JOBS tables are owned by other services; TCS writes to them only through the existing handoff (`EDITOR_READY`, `TAG & MERGE`, ...).
- House rules in `CLAUDE.md`: no DevOps/Infrastructure/Docker changes from assistant sessions; no speculative code; functions under complexity 15. This design is documentation only; infrastructure proposals are for human implementation.

## 6. Assumptions (each has a recommended default)

| # | Assumption | Default if unanswered | Risk if wrong |
|---|---|---|---|
| A1 | The existing mapper, patcher and markup generator are good enough to build on | Evolve, do not rewrite | Medium: accuracy is unmeasured; Phase 0 measures it |
| A2 | "10,000 pages" means a single Word file; XML is proportionally large (tens of MB) | Design for 300 MB DOCX, 200 MB XML [ASSUMED] | High: whole-DOM memory; sizing in [02](02-high-level-architecture.md) |
| A3 | A job has roughly 1 change per 1-3 pages on average, with heavy skew | 3,000-10,000 changes at the top size [ASSUMED] | Drives unit count and cost |
| A4 | 6 PG content types per jurisdiction are distinct vocabularies, each with a DTD or XSD | One profile per (jurisdiction, content type) | Schemas may be shared across types |
| A5 | Analytical DTDs map many-to-one from pubs: the 20 DTDs in the repo cover the 280+ pubs via DOCTYPE | Resolve schema from the XML's DOCTYPE system ID basename | If a pub has no DTD, validation is `not_performed` and flagged |
| A6 | Clean (no-markup) XMLs per pub exist in sufficient quantity, at least 20 per (pub, content type) [ASSUMED] | Style Engine requires a minimum sample, else the family profile applies | Sparse pubs fall back to family or defaults |
| A7 | Bedrock quotas are not the binding constraint at normal load | Provision per-fleet token budget; throttle adaptively | Large jobs slow down; cost unaffected |
| A8 | The model is reached through the existing AI gateway, not directly | Keep the LiteLLM-over-gateway path; make the model string configuration | Gateway limits are unknown [UNVERIFIED] |
| A9 | Word COM is unavailable in Linux containers | LibreOffice is the only converter in production | Fidelity risk; see Q5 |
| A10 | Editors accept a flagged item that carries a one-click suggestion rather than an automatically applied low-confidence edit | Do not apply below threshold; carry the suggestion | Review load; tuned by the review-rate metric |

## 7. Open questions (stakeholder input needed)

| # | Question | Recommended default |
|---|---|---|
| Q1 | **Which schema governs `atict:add/del/chgm`?** They are undeclared in every DTD/XSD we can see; `Precedent-atict.xsd` is imported but absent. Is a marker-aware schema available? | Validate accepted projection with the content schema; validate markers by code; record `markup: code_only` |
| Q2 | What exactly are the 6 PG content types per jurisdiction, and which schema file belongs to each (jurisdiction, type)? Repo evidence shows KnowHow, `lnb-practicalguidance`, Precedent vocabularies, and a UK-flavoured Precedent namespace | Registry table to be filled by PG owners (see [03](03-pg-pipeline.md) section 3) |
| Q3 | Is "<5%" per change or per file? With n changes per file at per-change silent error p, clean-file probability is (1-p)^n (n=50, p=1% gives 61%) | Per-change silent error rate with an upper confidence bound; per-file reported as secondary |
| Q4 | Who approves a learned style or a pub-level instruction, and what is the expected turnaround? | Named pub owner role; SLA 2 business days; unreviewed profiles stay `draft` and are not used |
| Q5 | Is fidelity of `.doc` -> `.docx` acceptable with LibreOffice, or must Word COM (Windows) be provisioned? | LibreOffice with a revision-count parity gate; fail to review on mismatch |
| Q6 | Approve the precedence amendment in section 4? | Yes |
| Q7 | Is the ALB internal-only? What authentication do Lambda callers and the future Vibe editor use? | Internal ALB plus OIDC bearer validation (the portals already use OIDC) |
| Q8 | Does the downstream pipeline tolerate an extra attribute on markers (for example a stable change reference)? Today markers carry only `user` and `time` | No: keep the sidecar `changes.jsonl` keyed by XPath + fingerprint |
| Q9 | What is the AI gateway's rate limit, model-access list and data-retention policy? | Treat as 10 concurrent calls per task (current default) until measured |
| Q10 | How many files per week, and the distribution of document size and change count? | Collect in Phase 0 from JOBS tables |
| Q11 | Are tester comments recorded anywhere machine-readable, and do testers have a view of the Word source next to the output? | Needed for the evaluation bootstrap ([10](10-evaluation-and-quality.md)) |
| Q12 | Is data residency or no-retention required for the model path? | Assume US-only, no training use; confirm with the gateway owner |
| Q13 | Retention for job artifacts and audit logs | 90 days artifacts, 7 years audit [ASSUMED]; confirm with legal |
| Q14 | How is the **content type of an Analytical file** determined? The request has no `content_type` for Analytical; the Style Engine needs `(pub, content type)` | Infer from DOCTYPE/root element, record `content_type_source=inferred`; add an optional request field |
| Q15 | Where is the **GDS unique-tag list**, who owns it, and is it versioned? It is not in the repository | Publish it into the schema registry as a versioned artifact |

## 8. Out of scope

LNI stamping (`/stamp_lni`) and Contenta download are neighbours, not part of this design. HTML-to-XML and
manuscript conversion services are upstream. The Vibe editor UI itself is out of scope; only its contract
is designed ([13](13-vibe-editor-integration.md)).

## 9. Success criteria

1. Silent error rate per change below 5% with a 95% upper confidence bound in every primary stratum ([10](10-evaluation-and-quality.md)).
2. No job fails wholesale because of one unresolvable change; the result states exactly what was applied, flagged and skipped.
3. A 10,000-page job completes within a bounded wall time (target under 4 hours [ASSUMED]) and a bounded cost envelope ([11](11-observability-and-cost.md)).
4. Onboarding a new pub or jurisdiction is a runbook, not a code change ([12](12-deployment-and-operations.md)).
