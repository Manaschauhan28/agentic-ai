# 01 - Existing Code Assessment

**Status:** draft for review · **Inspected:** 2026-12-12 · **Branch:** `feature/tc_bug_fixes_v2` (working tree has uncommitted edits to six `utils/table_*` / `workflow_artifacts` files)

Evidence tags used in every document: **[VERIFIED]** read in code or executed here; **[ASSUMED]** a design
assumption we chose; **[UNVERIFIED]** a claim we could not check; **[UNRUN]** checked by signature or
reading only, not executed.

## 1. Headline: this is a brownfield design, not a greenfield one

The repository already contains a production-shaped implementation of most of the pipeline
(`ECS-Services/Python/Quantum-Change-Updater`, "QCU", about 58,500 Python lines, 166 test files). It
serves both streams through one FastAPI service. The design in this folder is therefore an **evolution
of QCU**, not a rewrite (see [ADR-001](adr/ADR-001-evolve-existing-service.md)). Where this
assessment says "replace", it names a specific component, not the service.

What QCU already does **[VERIFIED]** (stage list from `agents/workflow.py` `STEPS`):

`validate inputs -> normalize Word (DOC->DOCX) -> extract tracked changes -> create mapping -> verify
mapping (simulated patch) -> recover mapping (bounded LLM) -> apply patches -> XML correctness (max 2
correction rounds) -> final verification -> completion gate -> publish (S3) + JOBS handoff`.

It already embodies "LLM proposes; deterministic code disposes": the completion gate decides the outcome
from hash-checked artifacts, and model output is never evidence.

## 2. Frameworks and versions in use

| Item | Pinned in `requirements.txt` | Notes |
|---|---|---|
| Python | 3.14 per README; **3.13.18** in `Docker/Dockerfile` | Mismatch between documented dev version and image **[VERIFIED]** |
| google-adk | **1.38.0** | Has `Agent/LlmAgent`, `Runner`, `InMemorySessionService`, `skills`. **No `Workflow`** (`from google.adk import Workflow` fails; **[VERIFIED]** by executing it) |
| litellm | 1.103.10 | ADK 2.16.1 extra allows `>=1.84,<1.106.3`, so compatible on paper |
| fastapi / starlette / uvicorn | 0.141.1 / 1.3.1 / 0.54.0 | gunicorn is installed unpinned in the Dockerfile |
| boto3 | 1.43.118 | Used for Secrets Manager, S3, DynamoDB only; **no Bedrock client** anywhere |
| lxml | 6.1.3 | DTD/XSD validation, XML parsing (`huge_tree=True` in the XML index) |
| python-docx / rapidfuzz | 1.2.0 / 3.14.6 | rapidfuzz drives alignment scoring |
| pydantic | 2.13.4 | State and tool models use `extra="forbid"` |
| opentelemetry-sdk | `<=1.41.1` | Present only as an ADK dependency; **no instrumentation code** |
| LibreOffice Writer | installed in the image (version not pinned) | DOC->DOCX backend on Linux; Word COM is a Windows-only alternative |

Other installed environments differ (`env311` has ADK 1.34.0, LiteLLM 1.85.0; a clean KB environment has
ADK 2.16.1). Engineers must not assume the KB's ADK 2.x examples run in the service's environment.

**ADK 2.x migration check.** The 2.16.1 wheel was downloaded and read (not installed) **[VERIFIED]**:
`Requires-Python >=3.11`, `pydantic>=2.12`, `opentelemetry-api>=1.39,<=1.45.2`, extra `litellm>=1.84,<1.106.3`,
`mcp>=1.24,<3`. Every pin in QCU's file sits inside those ranges. A full `pip --dry-run` resolution with
`google-adk==2.16.1` and the service's other pins was attempted but **did not complete** (package index
unreachable), so full resolution is **[UNVERIFIED]**; see [ADR-002](adr/ADR-002-adk-2x-workflow.md). The `Workflow` node API, `RetryConfig` and `max_concurrency` exist in the 2.16.1 source.
Runtime behaviour of the existing five `LlmAgent`s on 2.x is **[UNRUN]**.

## 3. Reuse table

Decision key: **Reuse** as is; **Refactor** keep the logic, change an interface or coupling; **Replace** write a new component.

| # | Component | Location (`Source/Python/`) | What it does | Quality evidence | Decision |
|---|---|---|---|---|---|
| 1 | HTTP API | `main.py`, `routers/track_changes.py` | `POST /quantum_change_updater/track_and_update` (primary), `/v1` agentic variant, status/result GETs, utility downloads | Idempotent by GUID + SHA-256 request fingerprint; stable response contract; **no authentication**; no `jurisdiction` or instructions parameters | **Refactor** (add auth, new optional params; contract stays additive) |
| 2 | Run repository / idempotency | `agents/run_repository.py` | Hash-indexed run dirs, claim-by-exclusive-create, OS-lock leases on EFS | 92% line coverage; tightly bound to EFS layout | **Refactor** behind a store interface; DynamoDB conditional writes replace file claims ([ADR-004](adr/ADR-004-state-in-dynamodb-and-s3.md)) |
| 3 | Durable job queue + supervisor | `agents/job_queue.py`, `agents/background_jobs.py` | JSON file queue on EFS, elected supervisor, five child consumers | Tested (518-line test module) but **never called by production code**: `enqueue` and `supervise_workers` have no callers outside tests **[VERIFIED by grep]**; the live route uses `asyncio.create_task` inside the API process. README describes the queue as live, so docs and code disagree | **Replace** with SQS + ECS workers ([ADR-003](adr/ADR-003-orchestration-layers.md)) |
| 4 | Global concurrency slots | `agents/workflow_slots.py` | 5 EFS file-lock slots shared by all processes | Works, but caps the whole fleet at 5 jobs and ties scaling to NFS locks | **Replace** with worker count x SQS visibility |
| 5 | DOC->DOCX | `utils/word_normalizer.py`, `tools/document_tools.py` | LibreOffice (`soffice --headless`) or Word COM, hash-keyed cache, atomic write, package validation | Structural checks only; **no check that tracked changes survive conversion**; subprocess has no timeout of its own; `auto` falls back by availability, not by failure | **Refactor** (fidelity gate, hard timeout, version pin) |
| 6 | Tracked-change extraction | `utils/docx_revisions.py` (1,363 lines) + satellites | `w:ins/del/moveFrom/moveTo/rPrChange/pPrChange/tblPrChange`, footnotes, tables, hyperlinks, images; emits `RevisionEvent`s and `word_nodes.json` | Mature; extensive tests. Whole-DOM (`etree.fromstring(zf.read(part))`), no streaming/partitioning. Moves and `pPrChange` end as review-only | **Reuse**; **Refactor** for streaming and for a skeleton-only pass |
| 7 | Mapper / aligner | `routers/xml_mapper.py`, `utils/aligner.py`, `mapping_*.py`, `hierarchy_mapping.py`, `table_*` | Deterministic text + context + structure alignment; statuses `MAPPED`, `REVIEW_*`, `TARGET_AMBIGUOUS`...; confidence `0.85*score/100 + 0.15*min(margin/25,1)`, auto-patch at >= 0.90 | Core asset. Confidence is a heuristic score, **not calibrated** | **Reuse**; add calibration ([10](10-evaluation-and-quality.md)) |
| 8 | PG content processor | `utils/content_processors.py`, `pg_*.py` (7 files, ~4.4k lines) | `PgContentProcessor` overrides mapping, structure templates, list handling, citations | Request-scoped via `ContextVar`. Vocabulary evidence is KnowHow (`kh:`) and Precedent; **no jurisdiction concept** | **Refactor** into profile-driven processors ([03](03-pg-pipeline.md)) |
| 9 | Precedent policies | `utils/precedent_*.py` (28 files, ~10.1k lines) | Layout, notes, tables, moves for Precedent content | Large; many tiny helper functions; tested | **Reuse**; do not rewrite; isolate behind the PG profile |
| 10 | XML patcher | `utils/xml_change_updater.py` (4,192 lines), `utils/patcher.py` (1,668) | Applies verified mappings to a clean copy; many specialised pre-passes | Powerful but a monolith; `PATCH_POLICY_VERSION` cache key (`...-38`) | **Reuse**; wrap, do not split in Phase 1 |
| 11 | Tracked-markup generator | `utils/xml_track_changes.py` (824 lines), `xml_revision_scope.py` | Diffs source tree vs accepted result and builds `atict:add/del/chgm`; validates accepted and rejected projections | Strong design: markup derived after patching; both views checked | **Reuse** (centrepiece) |
| 12 | Source-preserving writer | `utils/xml_document.py`, `xml_serialization.py` | Byte-faithful output for untouched ranges (encoding, DOCTYPE, CDATA, PIs) | Added 2026-12-09; tested | **Reuse** |
| 13 | XML correctness stage | `utils/xml_comparison.py`, `agents/xml_correctness_agent.py`, `xml_patcher_agent.py` | Typed comparison of output vs source; LLM may select only code-issued correction operation IDs; max 2 rounds | Good propose/dispose example; `XML_CORRECTNESS.md` quotes policy `-33` (stale vs `-38`) | **Reuse** |
| 14 | Schema validation | `tools/xml_validation_tools.py`, `_write_output` | `etree.XMLSchema` / `etree.DTD` on the accepted projection | `REQUIRE_SCHEMA_VALIDATION` defaults to **False**; without `XML_SCHEMA_PATH` / `XML_DTD_DIR` the result is `not_performed`; corpus DOCTYPE paths (`C:\Neptune\...`) do not exist on servers | **Refactor** into a schema registry ([ADR-012](adr/ADR-012-schema-as-hard-gate.md)) |
| 15 | Completion gate | `agents/completion_gate.py` (792 lines) | `reconcile()` per-change status from hash-checked artifacts; `evaluate()` all-pass over ~13 conditions | 94% coverage. Policy "one unresolved change fails the file" is hard-coded | **Refactor**: per-change status becomes the primary contract; file outcome is derived ([ADR-009](adr/ADR-009-result-contract.md)) |
| 16 | Stage orchestrator | `agents/orchestrator.py`, `workflow.py`, `state.py` | Custom ADK `BaseAgent` loop; next action derived from artifact hashes (`permitted_actions`); gate re-hashes outputs | Good idempotency idea; 40-transition cap; uses `InMemorySessionService` | **Refactor** onto ADK `Workflow` nodes in Phase 2; keep `permitted_actions` logic |
| 17 | LLM runtime | `agents/runtime.py`, `configs/model_config.py` | `ManagedLiteLlm`: process semaphore (10), 429 backoff, per-run call cap, usage recording, credential refresh | 97% coverage. Model path is an **AI gateway**, not direct Bedrock | **Reuse**; add per-agent model config and fleet-level rate control |
| 18 | Tool registry | `tools/registry.py` (233 lines) | Typed tools, per-agent permissions, per-stage allowlist, path confinement, timeouts, audit | 96% coverage; the most reusable piece | **Reuse** |
| 19 | Skills | `skills/*/SKILL.md` (16), `agents/skills.py` | ADK skills bound to agents; allowed-tools checked against the registry | Tested via agent tests; describes agent behaviour, not per-pub rules | **Reuse** for agent behaviour; pub style and instructions are **data**, not skills |
| 20 | Recovery agent | `agents/conversion_agent.py` (684 lines) | One `LlmAgent`, 9 tools, 40 calls, 3 attempts per change, deterministic re-validation | Guards in code; status never from the model | **Reuse** unchanged as the one tool-loop agent |
| 21 | Candidate fallback agent | `agents/llm_xml_mapping_agent.py` | LLM picks among bounded candidates; selections re-validated locally | Imported by recovery agent (private helper coupling) | **Reuse**; formalise as `CandidateResolver` |
| 22 | Persistence: DynamoDB | `aws_codes/dynamodb_manager.py`, `configs/dynamodb_config.py` | Run metadata, LLM usage tracker, JOBS handoff (`EDITOR_READY`, `TAG & MERGE`, ...) | Best-effort tracking with 60 s cooldown; per-stream tables | **Reuse** and extend ([07](07-memory-and-data-design.md)) |
| 23 | Persistence: S3 | `aws_codes/s3_manager.py`, publication in `track_and_update_agent.py` | `If-None-Match: *`, SHA-256 metadata, post-upload verify | Strong | **Reuse** |
| 24 | EFS | `aws_codes/efs_manager.py` | Run directories, locks, queue, 72 h retention | Required today for coordination | **Demote** to optional scratch ([ADR-004](adr/ADR-004-state-in-dynamodb-and-s3.md)) |
| 25 | Secrets / config | `configs/secret_provider.py`, `aws_configs.py` | `8059-Quantum-<env>-application-config`; dev falls back to `.env`, prod must read the secret | Redaction of gateway, Contenta and OIDC secrets | **Reuse** |
| 26 | Contenta downloader | `xml_fetcher/` | Fetches the Analytical checkpoint XML when `xml_path` is omitted | Retry and logging added | **Reuse** |
| 27 | Observability | `configs/request_logging.py`, `audit.jsonl` | Request-ID logging, per-run audit trail, `llm_usage_tracker_*` | No metrics, traces, or dashboards | **Extend** ([11](11-observability-and-cost.md)) |
| 28 | Test suite | `Tests/tests_deter` (143 files, 1,307 test functions), `tests_agentic` (24 files, 268) | Deterministic + stubbed-agent tests; 1,933 tests passed on 2026-12-11 per `CLAUDE.md` | Coverage 87-89%; **no checked-in .doc/.docx fixtures, no golden corpus, no accuracy evaluation** | **Reuse**; add eval harness ([10](10-evaluation-and-quality.md)) |
| 29 | Infra | `Infrastructure/*.template`, `DevOps/*.pipeline`, `Docker/` | One Fargate service, ALB path `/quantum_change_updater/*`, autoscaling 1-4 tasks, EFS, Jenkins pipelines | Task-role policy hard-codes a dev table ARN (portability gap) | Out of assistant scope per house rules; proposals in [12](12-deployment-and-operations.md) |
| 30 | Upstream routers | `PG/` and `Analytical/LambdaFunctions/ManuscriptProcessing` | SQS-triggered Lambdas POST to the API with GUID, paths, `pub_info`, `release_num`, `content_type` | They send an empty-body POST | **Reuse** unchanged ([ADR-001](adr/ADR-001-evolve-existing-service.md)) |
| 31 | Schema sources | `PG/LambdaFunctions/html_to_xml_conversion/Source/dtd`, `Analytical/LambdaFunctions/html_to_xml_analytical/Source/dtd` | PG: `KnowHow.dtd`, `lnb-practicalguidance.dtd`, `Precedent-Reference.xsd`; Analytical: **20 DTDs** | Not wired to QCU | **Promote** into a versioned schema registry |

## 4. Gap analysis against the requirements

| Requirement | Present in QCU? | Gap |
|---|---|---|
| Two streams (PG, Analytical) | Yes (`source_type`, two processors) | PG has no `jurisdiction` concept |
| Word-to-XML mapping with no mapping data | Yes (text + context + structure + fuzzy) | Confidence uncalibrated; ambiguity measured per change only |
| `atict:add/del/chgm` output | Yes (plus PG-native `addm/delm/split*/join*`) | **Not declared in any DTD/XSD in the repo** (see section 5) |
| Schema as a hard gate | Partly (accepted projection only; default off) | Registry, default-on, marker-placement rules |
| 10-10,000 pages | No | Whole-DOM, one process, 3,600 s workflow timeout, 500 MB upload cap, 5-job fleet limit |
| Partial completion | Mostly (per-change patch outcomes; `PARTIAL_SUCCESS`) | File gate is all-or-nothing by design; the contract needs per-change primary status |
| Provenance for a review UI | Partly (`reconciliation.json`, `audit.jsonl`) | No confidence per change in a stable schema; no stable location IDs |
| Style learning (280+ pubs) | **No** (only in-document convention sniffing) | New Style Engine |
| Special instructions | **No** | New parser, rules store |
| Added-content classification | Partly (sibling templates, PG list rules) | No pub-style input, no structured decision record |
| Authentication | **None** on any route | Needs a decision ([09](09-security-and-audit.md)) |
| Metrics, tracing, cost per job | Usage rows only | Dashboards, alerts, cost roll-up |
| ADK 2.x `Workflow` | No (ADK 1.38.0) | Upgrade, then migrate stages |
| Evaluation set and accuracy KPI | No | New ([10](10-evaluation-and-quality.md)) |

## 5. Schema finding: the `atict` elements are not declared anywhere we can see

**[VERIFIED by search of the whole repository]**

- `atict:add`, `atict:del` and `atict:chgm` are **not declared in any DTD or XSD** in the repository. The 20 Analytical DTDs contain no `atict` text at all.
- `KnowHow.dtd` only allows legacy `atict:info*` / `atict:user*` as empty metadata elements inside `kh:document` (and fixes the namespace URI).
- `Precedent-Reference.xsd` imports `schemas/Precedent-atict.xsd`, **which is not in the repository**, so we cannot say what that file allows.
- QCU copes by validating the **accepted-view projection** (markers removed, additions kept, deletions dropped) against the DTD, and by validating the markers with its own code (placement, accepted/rejected projections must reproduce the expected trees).

**Consequence.** Schema validation proves the *content* is valid once the changes are accepted. It does not prove the
`atict` wrappers are valid in the contexts where we put them (for example `atict:add` around a whole
`core:para`, or `atict:chgm` containing an `atict:del` and an `atict:add`). We report this as a finding and do
**not** invent a schema extension. Stakeholders must supply the authoritative schema that governs the markers
(see open question Q1 in [00](00-requirements-and-assumptions.md)). Until then marker placement is validated by
code, and the result contract records `schema_check.markup = "code_only"` ([13](13-vibe-editor-integration.md)).

## 6. Documentation and configuration drift found while inspecting

| Item | Detail |
|---|---|
| Queue described but unwired | `README.md` describes a live EFS queue with five supervised consumers; no production code path enqueues |
| `schema.md` stale | `Source/Python/docs/schema.md` describes a lowercase `guid` key and "no table in template"; the template and code use `GUID` / `MASTER_GUID`+`GUID` |
| Policy version in docs | `XML_CORRECTNESS.md` cites patch policy `-33`; code is `revision-evidence-hierarchy-envelopes-38` |
| Python version | README says 3.14; image is 3.13.18; local envs are 3.11 and 3.14 |
| Hard-coded dev ARN | Task-role policy references a dev DynamoDB ARN (account 961394077744); prod may lack permission for `jobs_analytical_document_track` |
| Personal data in config | `configs/contenta_config.py` has a hard-coded user email default and a DB server IP; confirm and remove |
| Typos in live names | `llm_usage_tracker_anaytical`, `/quatum_manuscript_convert/convert` are real identifiers; keep, do not "fix" without a migration |

## 7. What is reused, what is new

- **Reused almost entirely:** extraction, mapping, patching, markup generation, preservation writer, correctness stage, tool registry, recovery agent, S3 publication, DynamoDB tracking.
- **New components:** Schema Registry, Style Engine, Instruction Parser and Rules Store, Added-Content Classifier, Document Planner/Sharder, Merge stage, Result Contract writer, Evaluation harness, SQS/ECS job orchestration, metrics.
- **Replaced:** file queue + supervisor, EFS slot locks as the coordination mechanism.

## 8. Method

Facts come from three read-only code inspections (agents/ADK/LiteLLM; extraction/mapping/patching/schemas;
API/AWS/infra), the service `CLAUDE.md` and README, direct execution of `from google.adk import Workflow`
in the service's Python, reading the ADK 2.16.1 wheel, and a repository-wide search for DTD/XSD files and `atict`.
Test pass/fail status was **not** re-run for this document; figures are quoted from `CLAUDE.md` (2026-12-11).
