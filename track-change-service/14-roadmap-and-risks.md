# 14 - Roadmap and Risks

**Status:** draft · Related: all documents; decisions in [adr/](adr/README.md)
Durations are **[ASSUMED]** for a team of 3-4 engineers plus part-time reviewers and are indicative only; sequencing and exit criteria matter more than dates.

## 1. Phased plan

```mermaid
flowchart LR
    P0[Phase 0\nBaseline and de-risk] --> P1[Phase 1 MVP\nPG US one content type]
    P1 --> P2[Phase 2\nScale to 10,000 pages]
    P1 --> P3[Phase 3\nAnalytical, style, instructions]
    P2 --> P4[Phase 4\nRollout and Vibe editor]
    P3 --> P4
    P4 --> P5[Phase 5\nOptimise]
```

| Phase | Goal | Main work | Exit criteria | Indicative |
|---|---|---|---|---|
| **0 Baseline and de-risk** | Replace guesses with measurements; settle blocking decisions | (1) Scale benchmark: synthetic 100/1,000/10,000-page documents through today's pipeline, time and peak RSS. (2) ADK 2.16.1 spike with the real gateway: dependency resolution, the five existing agents, a prototype unit `Workflow`, `parallel_worker` behaviour. (3) LLM path decision and gateway limits (Q9, Q12). (4) `.doc` fidelity: LibreOffice vs Word COM on a sample. (5) Schema inventory: PG profile table (Q2), Analytical DOCTYPE-to-DTD coverage across the 280+ pubs, locate GDS list, Q1 (marker schema). (6) Gold set v0 and evaluation harness; first SER on existing corpora. (7) Security quick wins: S2, S3, auth decision (Q7). (8) Collect volume data (Q10, Q11) | ADRs 001-014 marked Accepted or explicitly deferred; baseline numbers published; spike report | 3-4 weeks |
| **1 MVP: PG, US, one content type** | Prove the new contract, quality loop and queue backend on the narrowest slice | `PgProfile` + schema registry with local-validity checks; per-change status and derived outcome; `result.json` and `changes.jsonl`; SQS + ECS queue backend with one unit per job (no sharding); metrics and traces basics; cost per job; shadow mode; blind-audit pipeline | Blind audit: SER upper bound < 5% on at least 300 changes from 20+ documents in the stratum; zero output-integrity failures; review rate within the agreed ceiling; no regression in the existing 1,933-test suite | 8-10 weeks |
| **2 Scale** | 10 to 10,000 pages | Planner skeleton alignment and sharding; unit workers; global pass; merger with splice invariants; streaming extraction; ADK `Workflow` unit graph; fleet LLM throttling; poison handling | 10,000-page synthetic document and 3 real large documents complete in under 4 hours with all invariants; chaos tests pass | 8-12 weeks |
| **3 Analytical, styles, instructions** | Stream B on a pilot family | Pub registry; DOCTYPE schema resolution; GDS gate; Style Engine (statistics, families, profile, review, activation); added-content classifier; instruction parser and rule store; calibration for the Analytical strata | One family of 3 pilot pubs (for example pubs with existing corpora) meets the SER bound per change kind; style review flow used by real owners | 10-14 weeks (can overlap Phase 2) |
| **4 Rollout and Vibe editor** | All profiles, review loop | Remaining 11 PG profiles; remaining families; review decisions API and `apply-review`; drift monitor; dashboards and alerts complete | Every active profile has a passing audit; editors resolve review items in the UI; operational runbooks exercised | 12+ weeks, staged by profile |
| **5 Optimise** | Cost and simplicity | Remove EFS coordination code; learn Word-to-role detectors from editor decisions; prompt caching; tune thresholds and shard sizes | Cost per change and review rate targets met | Ongoing |

## 2. Why the MVP is PG / US / one content type

1. **A schema exists** (DTD or XSD), so the hard gate is real from day one; Analytical needs the Style Engine and instruction machinery before it can claim parity.
2. **Most existing code and tests already target PG** (`pg_*`, `precedent_*`, the PG corpus), so the MVP validates the *new* parts (contract, orchestration, evaluation) instead of re-doing mapping.
3. **Smallest new surface**: no styles, no instructions, no pub registry.
4. The slice still exercises every new platform piece: result contract, SQS/ECS, DynamoDB tables, metrics, evaluation loop.
**Recommended slice:** PG, US, content type `article` **[ASSUMED]**, chosen because the service's recorded fixes and corpora include PG articles; Phase 0 confirms against volume data (Q10) and picks the highest-volume type whose schema is known. **Alternative considered:** a single Analytical family (Pubs 01244/34/22680 have corpora); rejected for the MVP because it adds Style Engine and instruction risk to platform risk.

## 3. Risks and mitigations

| # | Risk | Likelihood / impact | Mitigation | Owner phase |
|---|---|---|---|---|
| R1 | **Accuracy is unmeasured today**; the existing pipeline may already be above or far above the 5% silent-error target | High / High | Phase 0 baseline from labelled corpora; calibrate; flag-by-default when uncertain; do not claim <5% before the blind audit | 0, 1 |
| R2 | **`atict` markers undeclared in all schemas**; marker validity rests on our code | High / Medium | Q1 escalation; `markup_schema: code_only` is reported honestly; keep the accepted/rejected projection invariants | 0 |
| R3 | **ADK 1.38 to 2.x migration**: API churn, `Workflow` limitations, features in `labs`, unverified runtime behaviour | Medium / High | Spike first; version pin; deprecation-as-error in CI; keep stages as plain functions so ADK touches are thin; fall back to the current `BaseAgent` stage loop behind the same interface | 0, 2 |
| R4 | **`.doc` conversion loses tracked changes silently** (LibreOffice import) | Medium / High | Fidelity checks, Word COM audit sample, `.doc` stratum in evaluation, fail rather than guess; push upstream to require `.docx` | 0, 1 |
| R5 | **Gateway rate limits, model access, data terms unknown** | Medium / High | Q9/Q12 early; per-task caps; AIMD; degrade to deterministic + flagged | 0 |
| R6 | **Scale assumptions wrong** (whole-DOM memory, quadratic stages) | Medium / High | Benchmark first; streaming extraction; unit size caps; planner memory headroom | 0, 2 |
| R7 | **Evaluation set biased toward easy cases** | High / High | Probability-sampled blind audit, false-clean estimation, canaries, difficulty tags ([10](10-evaluation-and-quality.md)) | 0 onward |
| R8 | **Style learning with sparse or contaminated data** | Medium / Medium | Eligibility filter and provenance, family inheritance, min sample, human approval, shadow mode | 3 |
| R9 | **PG content-type to schema mapping unknown** (6 types x 2 jurisdictions) | High / Medium | Q2; registry table owned by PG leads; onboarding runbook | 0, 4 |
| R10 | **Recovery agent cost loops or low yield** | Medium / Medium | Existing bounds (40 calls, 3 attempts); budget per job; wasted-spend metric | 1 onward |
| R11 | **Reviewer overload** if review rate is high | Medium / High | Review-rate ceiling and metric; calibrated thresholds; suggestions with one-click accept; prioritise review queues by risk | 1, 4 |
| R12 | **Regression risk when touching the 4,192-line `xml_change_updater.py`** | Medium / High | Wrap, do not rewrite; frozen replay gate; per-PR golden diffs; complexity < 15 for new code (house rule) | all |
| R13 | **Documentation drift** (README claims a live queue that is unwired) | Medium / Low | Treat code as truth; update docs with the migration; add doc-vs-code checks to review | 1 |
| R14 | **No authentication** | High if the ALB is reachable / High | Q7; interim network restrictions; Phase 0 quick wins | 0 |
| R15 | **Fan-in or merge bugs create silent omissions** | Low / High | Counter and set-equality invariants; chaos tests; merge refuses to publish on mismatch | 2 |
| R16 | **Uncalibrated confidence misleads** | High / Medium | Report as uncalibrated until fitted; thresholds from audit data | 1 |
| R17 | **Team capacity and knowledge concentration** in the existing codebase | Medium / Medium | Pairing; docs; module ownership list from [01](01-existing-code-assessment.md) | all |

## 4. Decisions that need stakeholder input

| # | Decision | Blocks | Recommended default | Source |
|---|---|---|---|---|
| D1 | Authoritative schema that governs `atict:add/del/chgm` (or confirm code-only validation is acceptable) | Phase 1 sign-off | Accept code-only for now; request the schema | Q1 |
| D2 | PG content types and schema per (jurisdiction, type) | Phase 1 slice | Registry filled by PG owners | Q2 |
| D3 | Error metric: per change vs per file, and acceptable review rate | KPI | Per-change SER with upper bound; file-level secondary | Q3 |
| D4 | Approval roles and SLA for styles and pub instructions | Phase 3 | Named pub owners; 2 business days | Q4 |
| D5 | `.doc` policy: LibreOffice with gates, or provision Word COM, or require `.docx` upstream | Phase 1 | LibreOffice + gates; propose `.docx` upstream | Q5 |
| D6 | Precedence amendment (document-local precedent above learned style) | Phase 3 | Approve | Q6 |
| D7 | Authentication model and ALB exposure | Phase 0 | Internal ALB + OIDC bearer | Q7 |
| D8 | Whether extra marker attributes are allowed | Vibe editor | No; sidecar IDs | Q8 |
| D9 | LLM path: keep the gateway or add direct Bedrock; limits and data terms | Phase 0 | Keep the gateway; evaluate direct via task role | Q9, Q12, ADR-011 |
| D10 | Volume and size distribution of files and changes | Sizing | Pull from JOBS tables | Q10 |
| D11 | Tester process and access to engagement logs | Evaluation | Probability-sampled audits regardless | Q11 |
| D12 | Retention periods | Storage | 90 days artifacts, 7 years audit [ASSUMED] | Q13 |
| D13 | How Analytical content type is determined (not in the request) | Phase 3 | Infer from DOCTYPE/root; add optional request field | Q14 |
| D14 | Location and ownership of the GDS unique-tag list | Phase 3 | Publish into the schema registry | Q15 |
| D15 | Orchestration: SQS+ECS (recommended) vs Step Functions Distributed Map | Phase 1 | SQS+ECS ([ADR-003](adr/ADR-003-orchestration-layers.md)) | n/a |
| D16 | Review-queue ownership and tooling before the Vibe editor exists | Phase 1-3 | Interim spreadsheet export of `changes.jsonl` | n/a |
