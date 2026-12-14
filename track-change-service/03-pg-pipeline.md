# 03 - Stream A: PG Pipeline

**Status:** draft · Related: [02](02-high-level-architecture.md), [04](04-analytical-pipeline.md), [06](06-agent-and-workflow-design.md), [ADR-005](adr/ADR-005-mapping-strategy.md), [ADR-012](adr/ADR-012-schema-as-hard-gate.md), [ADR-013](adr/ADR-013-doc-conversion-fidelity.md)

## 1. What exists today for PG **[VERIFIED]**

- Request: `source_type=pg`, `content_type` (required, becomes the S3/EFS folder), both `manuscript_path` and `xml_path` required. **There is no `jurisdiction` field** in the Change Updater request; `jurisdiction` (US or CANADA) exists only on the upstream `html_to_xml_conversion` Lambda.
- `PgContentProcessor` (extends `AmContentProcessor`, `utils/content_processors.py`) overrides mapping (section-constrained retrieval, `pg_context.map_events`), patch preparation (`pg_references`, native note moves, `pg_boundaries`), list interpretation, structure templates and citation matching. Simulation policy is `pg-precedent-correspondence-7`.
- Vocabulary evidence in code and tests: `kh:` (KnowHow), `tr:secsub1`, `core:` elements, `lnci:cite`, a Precedent namespace, `kh:document-title`, `kh:body`, `core:listitem`, `core:sub1listitem`.
- Schemas in the repo (not wired to the service): `KnowHow.dtd`, `KnowHow_pre_harmony.dtd`, `lnb-practicalguidance.dtd`, `Precedent-Reference.xsd` (imports an absent `Precedent-atict.xsd`).
- No mapping data exists between Word and XML. QCU's mapping is entirely derived from the two documents.

## 2. Design: PG profile = (jurisdiction, content type)

Today the PG behaviour is chosen by code paths keyed on vocabulary. The design makes it **data-driven**:

```text
PgProfile {
  profile_id: "pg.us.article"            # jurisdiction.content_type
  jurisdiction: "us" | "ca" | ...        # new request field, default from upstream routing
  content_type: str                      # one of the 6 per jurisdiction
  schema_ref: {schema_id, version}       # DTD or XSD in the registry
  processor: "pg"                        # selects PgContentProcessor
  vocabulary: {                          # observed QNames, verified against fixtures
     root, section_containers[], title_tags[], paragraph_tag, list_tags{ordered,unordered,item,nested},
     note_tags, citation_tags, inline_emphasis{bold,italic,underline,sup,sub}, runin_rules }
  thresholds: {auto_patch_confidence, min_alignment_score, ...}   # defaults from MappingConfig
  unsupported_revisions: [...]           # forced to needs_review
  corpus_id: "pg.us.article.v1"          # fixtures and gold labels for CI
}
```

Facts that differ per profile are **configuration**, not `if jurisdiction == "ca"` branches. Behaviour that cannot be
expressed as configuration (for example Precedent's layout tables) stays in a named policy module (`precedent_*.py`)
selected by the profile's `processor_policies` list. The 28 `precedent_*` modules are kept; they are attached to the
profiles that need them, not generalised.

### 2.1 Profile registry (to be completed by PG owners, Q2)

| Jurisdiction | Content type | Schema | Status |
|---|---|---|---|
| US | 6 types | **Unknown mapping.** Candidate schemas in repo: `KnowHow.dtd`, `lnb-practicalguidance.dtd`, `Precedent-Reference.xsd` | Needs owner input |
| Canada | 6 types | Unknown | Needs owner input |

Content-type names seen in repo evidence (**[UNVERIFIED]** as the full list): `article`, `Checklist`, Precedent, KnowHow-style notes. A UK-flavoured Precedent namespace appears in the processor
notes although the stated jurisdictions are US and Canada; the registry must say which schema each (jurisdiction, type) really uses.

**Resolution order.** (1) Explicit `jurisdiction` + `content_type` request fields; (2) the XML's DOCTYPE/namespace if the pair is absent (logged as inferred, never silently); (3) fail the request with `PROFILE_UNRESOLVED` (HTTP 400). Never guess a profile from content.

## 3. Mapping with no mapping data (the core problem)

Goal: anchor each Word change to exactly one XML location, or say it cannot. Deterministic first, LLM only on a closed
candidate set, every result checked after simulated application.

| Tier | Method | Evidence used | Outcome | Code or LLM |
|---|---|---|---|---|
| T0 | **Skeleton alignment** | Word heading tree (`heading_path`, numbering) vs XML title/section tree; text hashes of headings | Section scope for every change; unaligned sections flagged | Code |
| T1 | **Exact text in scope** | Normalised equality of the old text inside the scoped container (whitespace, entities, `{reference}` placeholder vs `lnci:cite`) | Unique match = mapped | Code |
| T2 | **Context windows** | 180-char left/right windows, 50-char anchors, both checked in the container text | Disambiguates repeated text | Code |
| T3 | **Fuzzy alignment** | `rapidfuzz`: `0.40*ratio + 0.12*token_set + 0.08*partial (<=700 chars) + 0.25*context + 0.15*length`, shortlist 90 lexical then 12 scored | Ranked candidates with a margin | Code |
| T4 | **Structural position (insertions)** | Neighbour paragraphs (`placement_left/right`), list adjacency, observed parent conventions | Insertion parent and position | Code |
| T5 | **Candidate choice** | At most 20 candidates, bounded excerpts | One candidate ID or `none` | **LLM, single turn** |
| T6 | **Recovery** | Existing `ConversionAgent`, 9 tools, 40 calls | New mapping version, re-verified | **Agent**, bounded |
| T7 | **Human** | Vibe editor | Decision recorded | Human |

Thresholds today **[VERIFIED]**: min alignment score 58, min margin 2.0, min context score 55 and margin 4, auto-patch confidence 0.90 (0.85 in the synchronous route), shortlist 12.

### 3.1 Resolving ambiguity (same text in several places)

1. Section scope removes most duplicates (T0 + `mapping_scope.py`, which pins QName, attributes, heading and ancestor IDs and fails closed with `CONTEXT_SCOPE_UNRESOLVED` / `CONTEXT_SCOPE_MISMATCH`).
2. Inside the scope, unique left/right anchors decide.
3. If two candidates stay within the margin, the status is `TARGET_AMBIGUOUS` and the change goes to T5 with only those candidates.
4. The LLM's choice must be one of the offered candidate IDs ([KB 08](../agentic-ai/08-context-engineering-and-memory.md) closed-set pattern). It is then **re-verified**: the simulated patch must reproduce the Word accepted text for the target paragraph.
5. Document order is **never** used as a tie-breaker (sections can be reordered; QCU documents this).
6. If still ambiguous: `needs_review` with up to 3 ranked candidates as proposals.

### 3.2 Confidence

Today: `0.85*score/100 + 0.15*min(margin/25, 1)`, a heuristic **[VERIFIED]**. It is not a probability, so "0.9" does not mean "90% correct". Proposal:

- Compute a feature vector per change: alignment score, margin, scope uniqueness, anchor agreement (0-2), tier reached, `llm_involved`, change kind, container type.
- **Post-apply verification dominates.** After the simulated patch, check that the target's accepted-view text equals the Word accepted text and that the rejected view equals the source. A pass raises the band; a fail rejects regardless of score (this is what `VERIFY_MAPPING` already does).
- If a model chose the target, the confidence is capped at `medium` until the verification passes.
- **Calibrate** with isotonic or logistic regression on labelled outcomes per `(stream, change kind)` ([10](10-evaluation-and-quality.md)); pick the auto-apply threshold to hit the silent-error target, not by hand. Until the first calibration, keep 0.90 and report the empirical error per band.

## 4. Schema-driven validation (hard gate)

1. **Schema registry** ([ADR-012](adr/ADR-012-schema-as-hard-gate.md)): each profile points at a pinned DTD or XSD with a SHA-256. Defaults change: `REQUIRE_SCHEMA_VALIDATION` becomes true; `not_performed` is allowed only for profiles flagged `schema_available=false`, and the result says so.
2. **Per-change local validity.** After each simulated edit, validate the *modified parent element's subtree*.
   - **DTD:** `etree.DTD.validate(ElementTree(subtree))` works on a detached subtree of any declared element **[VERIFIED with lxml 6.1.3: an out-of-order `sec` was rejected with `DTD_CONTENT_MODEL`, a valid one passed]**.
   - **XSD:** `etree.XMLSchema.validate` of a non-global element fails (**[VERIFIED]**: "No matching global declaration available for the validation root"). For `Precedent-Reference.xsd` use an *ancestor-chain stub* (the real ancestors with siblings removed) where the schema allows it, otherwise rely on the whole-document check and bisection by unit.
3. **Whole-document validation at merge** of the accepted projection. If it fails, bisect by unit to find the offending unit(s) and demote their changes to `needs_review` with `reason=SCHEMA_INVALID`; the rest is kept. This keeps the gate hard without making one bad unit fail the file.
4. **Markers.** `atict:add/del/chgm` are undeclared in all schemas found ([01](01-existing-code-assessment.md) section 5). We validate placement by code (accepted/rejected projections, marker ownership) and report `markup_schema=code_only`. We do not extend any DTD or XSD.
5. lxml `DTD`/`XMLSchema` objects: thread-safety for concurrent validation is **[UNVERIFIED]**; load one validator per worker process and serialise use per thread until a test proves otherwise.

## 5. PG-specific behaviours kept, and where they sit

| Behaviour (all **[VERIFIED]** in `CLAUDE.md`/code) | Design placement |
|---|---|
| Section-scoped retrieval and relocation | T0/T1 via `mapping_scope.py` |
| List insertion between cited neighbours, run-in rules, list-label verification | `PgContentProcessor` hooks via profile `list_tags` |
| Footnote insert/delete with a reserved numbering range | Global pass (not sharded) |
| Native formatting markers `addm/delm/split*/join*` | Marker policy of the PG profile; still validated by code |
| Presentation policy: unrepresented font/size/colour become notes; only introduced presentation needs review | Unchanged |
| Paragraph property changes and moves are review-only | Status `needs_review`, `reason=STRUCTURE_REVIEW` |
| Drafting-note and layout-table precedents | `precedent_*` policy modules, attached per profile |

## 6. `.doc` inputs (both streams)

**Where conversion happens.** In the planner, step 1 of `prepare`, via the `convert_doc_to_docx` tool (LibreOffice
`soffice --headless --convert-to docx`; Word COM exists only on Windows hosts, **[ASSUMED]** unavailable in the Linux image). `.docx` input is copied unchanged.

**What can go wrong.** The `.doc` import filter may drop or alter tracked changes, comments, footnote links or table structure. QCU checks only package validity today (ZIP, content types, size) and **does not compare revisions before and after** **[VERIFIED]**; the converter docstring merely asserts that revisions survive.

**Fidelity checks (cheap to expensive):**

1. Package validity and plausibility: revision elements exist if the file name or metadata says "tracked"; each `w:del` has deleted text; author/date present; accepted-view paragraph count within tolerance of the rejected-view count.
2. **Cross-converter agreement** where Word COM is available (offline audit host): extract both and compare ordered logical events. QCU once did this for one document and got 74 identical ordered events from both converters **[VERIFIED, `CLAUDE.md` 2026-11-25]**. Phase 0 runs it on a sample corpus to *measure* the divergence rate.
3. Round-trip invariants in the output: rejected view equals the source XML; accepted text equals the Word accepted text for every applied change. These catch conversion damage that reaches an applied change.
4. Evaluation always stratifies on `source_format = doc | docx` ([10](10-evaluation-and-quality.md)).

**Limit of the checks.** A LibreOffice import loss cannot be detected by LibreOffice itself; only an independent reader (Word) or the downstream invariants can. This is accepted risk R4 in [14](14-roadmap-and-risks.md).

**On failure.** Timeout (add a hard kill, default 300 s) or invalid package: retry once, then job `failed` with `DOC_CONVERSION_FAILED`. Plausibility or parity failure: job `failed` with `DOC_CONVERSION_FIDELITY` and a message asking the editor to re-save as `.docx` from Word; **we do not apply changes from a suspect extraction**, because the result would be silently wrong. Long-term recommendation: have upstream intake require `.docx`.

## 7. Onboarding a new jurisdiction or content type

1. Obtain the DTD/XSD and publish it to the registry (`tcs/schemas/...`, `markup_aware` recorded).
2. Create the `PgProfile` (vocabulary from at least 20 real XMLs; verify every QName against fixtures, as the existing CLAUDE.md rule demands: "observed QName/parent evidence").
3. Build a corpus: 30 or more (Word, XML) pairs with tracked changes, spread over change kinds; label a gold subset ([10](10-evaluation-and-quality.md)).
4. Run the evaluation; calibrate thresholds; review `reason_code` histogram for new systematic failures.
5. Shadow mode: process live files, return the old behaviour to users, compare.
6. Enable by flipping the profile `status` to `active`.

Runbook with owners: [12](12-deployment-and-operations.md).

## 8. How it fails and how it is tested

| Failure | Test |
|---|---|
| Wrong profile chosen | Table test of the resolver, including conflicts between request fields and DOCTYPE |
| Repeated text anchored to the wrong occurrence | Fixture with 3 identical paragraphs and distinct contexts; assert the right one, then assert `needs_review` when contexts are equal |
| Schema invalid after edit | Inject a content-model violation; assert the change is demoted and the others survive |
| LLM picks an ID outside the candidates | Stub model returns an unknown ID; assert rejection without applying |
| Conversion drops revisions | Synthetic `.doc` pair through the parity checks; Phase 0 cross-converter run |
| Calibration drift | Weekly report of empirical error per confidence band ([11](11-observability-and-cost.md)) |
