# 10 - Evaluation and Quality

**Status:** draft · Related: [00](00-requirements-and-assumptions.md) (N1, Q3, Q11), [03](03-pg-pipeline.md) section 3.2 (calibration), [05](05-style-engine.md), [11](11-observability-and-cost.md), [ADR-010](adr/ADR-010-error-metric-and-evaluation-set.md)
KB: [10 Evaluation and testing](../agentic-ai/10-agent-evaluation-and-testing.md) (pyramid, regression, safety), [08](../agentic-ai/08-context-engineering-and-memory.md).

## 1. The "<5% error" metric, defined

"Error rate below 5%" is ambiguous in three ways: the denominator (change vs file), what counts as an error (flagged vs silent), and how certain we must be. We fix all three.

### 1.1 Outcome classes per change (against a gold label)

| Class | Definition | Counts as |
|---|---|---|
| **CA** correct and applied | Output contains the right edit with the right markup and location | Success |
| **CF** correctly flagged | Not applied (`needs_review`/`skipped`) and the service said so | Acceptable (cost: human time) |
| **UF** unnecessarily flagged | Flagged although the gold edit was the one the service proposed or could have applied safely | Automation loss, not an error |
| **SW** silently wrong | Applied but wrong: wrong location, wrong markup kind (`add`/`del`/`chgm`), wrong element role, altered content, collateral damage | **Silent error** (worst) |
| **SO** silently omitted | Change absent from the output and not flagged (counters or result record missing it) | **Silent error** |

### 1.2 The primary metric

> **Silent Error Rate (SER)** = (SW + SO) / N, where N is the number of Word changes that required action (excludes `not_applicable` revisions), measured **per change**.
>
> **Target: the one-sided 95% Clopper-Pearson upper bound of SER is below 5% overall and in every primary stratum with sufficient sample.**

Flagged changes (CF, UF) are *not* in SER; they are measured separately so a service cannot "win" by flagging everything:

| Companion metric | Definition | Guardrail |
|---|---|---|
| Review rate | (needs_review + skipped) / N | Ceiling set by stakeholders (Q3/A10); alarm on rise |
| Automation rate | applied / N | Report with SER; both must be reported together |
| Flag precision | CF / (CF + UF) | Detects over-flagging |
| File-level silent error rate | Files with at least one SW or SO / files | Secondary; see 1.3 |
| Confidence calibration | Observed SER per confidence band (ECE) | Thresholds are chosen from this ([03](03-pg-pipeline.md)) |
| Output integrity | Files where rejected view differs from source, or schema invalid after merge | Must be **0** (hard gate, deterministic) |

### 1.3 Why per change, and what per file implies (Q3)

If a file has *n* changes and the per-change silent error probability is *p*, the chance that the file is entirely clean is (1-p)^n:

| n changes | p = 0.1% | p = 0.5% | p = 1% | p = 2% |
|---|---|---|---|---|
| 10 | 99.0% | 95.1% | 90.4% | 81.7% |
| 50 | 95.1% | 77.8% | 60.5% | 36.4% |
| 200 | 81.9% | 36.7% | 13.4% | 1.8% |

A per-file 5% target (95% of files with zero silent errors) at 200 changes needs p of about 0.025%, an order of magnitude stricter. The stakeholder decision must be explicit. **Recommendation:** per-change SER < 5% as the contractual target, a tighter internal target for the *file-level* metric reported alongside it, and a rule that **silent errors in structural change kinds** (deletions of whole sections, table edits) are tracked separately because their impact is larger.

### 1.4 Strata and sample sizes

Primary strata (report each, with its own bound): **stream**; **PG jurisdiction x content type** (12); **Analytical style family** (not 280 pubs; pubs aggregate to families, with the 20 largest pubs also reported); **change kind** (insert, delete, replace, format, structural, table, footnote, move); **added-content class** (role); **source format** (`.doc` vs `.docx`); **document size bucket**; **decided_by** (`rule`, `llm`, `agent`).

Required sample for the exact upper bound **[computed, Clopper-Pearson, one-sided 95%]**:

| Observed rate | Smallest n for upper bound < 5% |
|---|---|
| 0 errors | 59 |
| 0.5% (0 errors) | 59 |
| 1% (1 error) | 93 |
| 2% (2 errors) | 124 |
| 3% (9 errors) | 311 |

Changes inside one document are correlated (the same style, the same converter, the same author), so effective sample size is smaller than the raw count. Compute bounds with a **cluster bootstrap by document** and plan for a design effect of 1.5-3 **[ASSUMED]**: roughly 200-400 changes per primary stratum drawn from at least 15-30 distinct documents. With 12 PG strata plus Analytical families plus change kinds this is a multi-thousand-change gold set; build it incrementally (section 2.4).

## 2. Evaluation data: the bootstrap plan and its bias risks

### 2.1 The stated plan and why it is biased

Plan: run the service, add files for which testers left **no comments** to the evaluation set. Problems:

| Bias | Mechanism | Effect |
|---|---|---|
| **Survivor / easy-case** | Easy files get fewer comments; hard files get comments or are skipped | Set is easier than production; measured SER too low |
| **Inspection bias** | No comment can mean "not looked at closely" | Silent errors are labelled correct |
| **Self-confirmation** | Testers see the service's output and anchor on it | Labels correlate with the service's own errors |
| **Selection by tester** | Testers may choose files by size, pub or familiarity | Strata imbalance |
| **Feedback loop** | Using accepted outputs to train or tune thresholds | Overfits the service to itself |

### 2.2 Design: do not use "no comment" as truth

1. **Treat no-comment files as weak, unlabelled candidates**, not gold. Record their stratum; they are useful to estimate the *prevalence of easy files*.
2. **Probability sampling for expert audit.** Each week draw a stratified random sample of completed jobs **independent of tester comments** (all strata, all outcomes, oversampling high-risk strata: `llm`/`agent`-decided, `.doc`, large, new pubs, low-margin-applied). Two trained labellers label every change in the sampled files against the Word source with a side-by-side view (Word context, accepted/rejected XML views). Sampling probabilities are recorded so estimates are **weighted** (Horvitz-Thompson style) to the production distribution.
3. **Measure the testers.** On a random subset of "no comment" files, do a full expert audit. The share of those with silent errors is the **false-clean rate**; use it to correct estimates derived from tester data and to decide whether tester approval is usable as a weak label at all.
4. **Seeded errors (canaries).** Insert known-wrong edits into a small fraction of outputs shown to testers (in a test environment). The fraction caught estimates tester sensitivity per change kind.
5. **Capture engagement** if the Vibe editor logs it (time on file, items opened, edits made). A "clean" file with no engagement is not evidence (Q11).
6. **Difficulty tags and a fixed adversarial slice.** Tag every gold item with difficulty (repeated text, tables, footnotes, formatting runs, `.doc`, long) and keep a *hard slice* assembled from known failure classes (the reason-code histogram) regardless of how often they occur, reporting hard-slice results separately.
7. **Reweight to production** by stratum and difficulty; report the **easy-case fraction** of the set against production's.
8. **Three sets with different rules.** *Dev* (free to inspect and tune), *frozen regression* (versioned, changes require review, used in CI), *blind audit* (weekly probability sample; labels hidden from developers until each audit closes; used to report the KPI).

### 2.3 Label-free and cheap oracles (use heavily)

These are deterministic and need no human:
- **Rejected-view equality**: rejecting all changes must reproduce the source XML (exists today).
- **Accepted-text equality**: for every `applied` text change, the accepted view of the target must equal the Word accepted text (content verification, exists today).
- **Schema validity** of the accepted projection ([ADR-012](adr/ADR-012-schema-as-hard-gate.md)).
- **No collateral change**: bytes outside the target subtrees unchanged (`compare_xml` typed report, exists today).
These catch location and content errors; **markup-kind and role correctness (a paragraph tagged as the wrong role)** needs human labels.

### 2.4 Labelling protocol and cold start

- Labels are *per change*, one of CA / SW / SO plus a gold target (the expected XPath or "new node of role R at position P") and the correct markup kind. Two independent labellers; disagreements adjudicated by a senior editor; report Cohen's kappa; retire labellers or guidelines below 0.8.
- **Cold start.** There are no historical pairs. Phase 0 builds the first gold set from the existing corpora (Pub 01244, Pub 34, Pub 22680 and the PG articles used in service tests **[VERIFIED to exist outside the repo suite: `Source/outputs/*`, 51 documents / 1,871 events measured on 2026-11-03]**) by expert labelling of a stratified subset, giving a *development* baseline before any production claim. The production KPI starts with the blind audit only after launch.
- Store gold sets in `tcs/eval/{set_id}/` with a manifest and hash; version with the code.

## 3. CI regression gates

| Gate | Runs | Blocks merge when |
|---|---|---|
| Deterministic suite (existing: 1,933 tests passed on 2026-12-11 **[per CLAUDE.md]**, coverage >= 80% gate) | Every PR | Any failure |
| Splice and merge invariants (new) | Every PR | Any invariant breaks |
| Workflow routing/gates with stub models | Every PR | Wrong route, ungated write path |
| Frozen regression replay (deterministic, no model) | Every PR touching mapping/patching | Any change's status or output hash differs unexpectedly (diff reviewed) |
| Model-in-the-loop evaluation on the frozen set (sampled, multiple runs per case, compare distributions) | Prompt, model, tool-description, threshold, or style-profile change; nightly | SER upper bound worse than baseline by more than the margin in any primary stratum (non-inferiority), or review rate up more than the margin |
| Safety set (injection, poisoning, over-privilege) | Every change to prompts or tools | Any bypass |
| Cost and latency budget | Nightly | Median tokens or cost per change above budget |
| Calibration check | Weekly | ECE or per-band SER outside tolerance: thresholds re-fit |

ADK's evaluation package (trajectory, rubric, hallucination, safety evaluators, `adk eval`) is present in 2.16.1 **[VERIFIED in KB 10; not exercised here]**; our pass criteria are deterministic outcomes against gold, not LLM judges, wherever a deterministic oracle exists. Where an LLM judge is used (for rationale quality, never for correctness) it is **calibrated against human labels** and reported with its agreement rate.

## 4. Human-review calibration

- **Reviewer agreement**: measure inter-reviewer agreement on a shared sample monthly; low agreement points to ambiguous guidelines or genuinely ambiguous changes (which should be `needs_review`, not applied).
- **Review-load model**: at review rate *r*, editors handle r x N items per job; track median time per item. If load exceeds capacity, raise thresholds only after seeing SER-by-band impact, never by feel.
- **Editor feedback**: every Vibe-editor decision (`accept_proposal`, `edit`, `reject`, `mark_wrong`) is stored ([07](07-memory-and-data-design.md)); edits to **applied** changes are *the best production error signal* (a real silent error caught by a human) and feed the blind-audit pool and the failure taxonomy.
- **Do not auto-train** on editor decisions without the eligibility review used for style learning ([05](05-style-engine.md)).

## 5. Monitoring in production

| Signal | How | Action |
|---|---|---|
| SER (audited) | Weekly blind audit with weights and bounds | Dashboard; trigger incident if an upper bound exceeds 5% |
| Edits to applied changes by editors | Vibe-editor logs | Rate per stratum; alarm on step changes |
| Confidence-band drift | Distribution of bands and empirical SER | Re-calibrate |
| Review rate and reason-code histogram | Result records | New dominant code = new failure class |
| Output integrity failures | Merger invariants | Page on any non-zero |
| Share of model-decided changes, cost per change | Usage tables | Budget alarms |
| Canary jobs | A fixed set of known documents replayed daily | Detect regressions from infrastructure, model, or dependency changes (the gateway's model can change under us) |

## 6. How the evaluation itself can fail

| Failure | Mitigation |
|---|---|
| Gold labels leak into the prompt/tuning loop | Blind audit set is write-protected from developers until closed |
| Labellers anchor on service output | Show the Word source and require the labeller to state the expected result before revealing output (for a sampled subset) |
| Too few samples in a stratum | Report "insufficient data" instead of a bound; merge strata only with a documented rule |
| Metric gamed by flagging | Companion metrics (review rate, automation rate, flag precision) are always published together |
| Distribution shift (new pub, new style) | New pubs start in shadow mode with 100% audit until they meet the sample requirement |
