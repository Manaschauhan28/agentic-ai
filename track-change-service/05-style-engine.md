# 05 - Style Engine

**Status:** draft · Related: [04](04-analytical-pipeline.md), [07](07-memory-and-data-design.md), [10](10-evaluation-and-quality.md), [ADR-007](adr/ADR-007-style-families-and-s3-profiles.md)
KB: [08 Context engineering](../agentic-ai/08-context-engineering-and-memory.md) (retrieval, budgets), [10 Evaluation](../agentic-ai/10-agent-evaluation-and-testing.md).

## 1. Problem and scope

Analytical has 280+ pubs, some sharing a style. No per-pub schema or style guide exists. When a change adds content, the service must decide
what that content *is* and write matching markup. The Style Engine learns, per `(pub, content type)`, how human editors tagged content, from
**clean XMLs** (no tracked changes), and serves a small, structured slice of that knowledge at run time. Styles change rarely, so learning is
**offline and human-approved**, never online.

Non-goals: it does not enforce the schema (the registry does), does not interpret instructions (the rule store does), and does not learn from its own output without human verification.

## 2. Pipeline

```mermaid
flowchart TD
    A[Clean XML corpus per pub and content type\nprovenance = human authored] --> B[Eligibility filter:\nno atict markup, parses, DOCTYPE known, min sample]
    B --> C[Deterministic extraction\nstatistics and role signatures]
    C --> D[Family clustering\nacross pubs]
    D --> E[Base profile per family\n+ override per pub]
    E --> F[LLM summary: names roles, writes descriptions\nschema-constrained single turn]
    F --> G[Code verifies every claim against statistics]
    G --> H[StyleProfile Pydantic object draft]
    H --> I[Offline evaluation:\nrole reconstruction and shadow replay]
    I --> J{Gates pass?}
    J -- no --> K[Report to Style owner, stay draft]
    J -- yes --> L[Human review: rule diff, examples, metrics]
    L --> M[Approve, activate transactionally]
    M --> N[Runtime retrieval, pinned per job]
```

**Execution flow.** Stage 1 is pure code and produces statistics that are facts. Stage 2 uses a model only to turn those facts into readable roles; code then
re-derives every claim from the statistics and discards any claim it cannot prove. A draft profile is evaluated before a human sees it, so reviewers spend time on
profiles that already meet the numbers. Activation is a single DynamoDB transaction. This follows "LLM proposes; deterministic code disposes" at design time as well as run time.

## 3. Stage 1: deterministic extraction

Input: all eligible clean XMLs for the `(pub, content type)`. Eligibility: parses; contains no `atict:add/del/chgm`; provenance `human_authored` or
`editor_verified` (**files produced by TCS and not verified are excluded**, to avoid a self-training loop); DOCTYPE/DTD family recorded. Minimum sample **[ASSUMED]**: 20 files and 1,000 instances per candidate role; below that the pub inherits its family.

Features (all counts with identity-stripped paths, so `/core:section[3]/core:para[7]` becomes `/core:section/core:para`):

| Feature | Use |
|---|---|
| Element frequency; attribute names and value distributions (cardinality-capped, enumerations kept) | Role definitions; allowed attribute values |
| Parent to child transition counts; path n-grams up to depth 6 | Allowed parents; hierarchy rules |
| Ordered child-sequence patterns per parent (regular-expression-like, with counts) | Ordering and "title first" rules |
| Text-shape features: enumerator formats (`(a)`, `1.`, `Section 2.`), leading labels ("Practice Pointer:"), length buckets | Role signatures; label formats |
| Inline patterns: mapping of emphasis markup to usage, run-in conditions | Format-change mapping (`chgm`) |
| Role signature: (path template, attribute subset, text shape, position class) | Candidate roles |
| Stability: split-half agreement of every statistic | Drop unstable rules |

Output: `stats.json` (immutable, hashed), `sample_manifest.json` (file SHA-256 list). Complexity is linear in corpus size; run as an ECS task.

## 4. Style families: base plus override

**Detection.** Represent each `(pub, content type)` as a probability vector over identity-stripped path n-grams; distance = Jensen-Shannon divergence; agglomerative clustering with a cut threshold tuned on held-out pubs; **hard constraint**: pubs in one family share a DTD family (from DOCTYPE). Pubs without enough data are assigned to the nearest family by the same distance, tagged `inferred`.

**Model.** `family` profile = base rules; `pub` profile = a **sparse override** (rules added, replaced or removed by `role` key) over a family base. Effective profile = `merge(base, override)`, a pure, unit-tested function.

**For the family model**
- Review effort: reviewers approve a handful of bases and small diffs, not 280 documents. With, say, 20-40 families [ASSUMED] the load is manageable.
- Sparse pubs borrow evidence instead of guessing.
- A style change shared across a family is made once.
- Overrides document *what is different*, which is itself useful knowledge.

**Against**
- A family can hide a real pub-specific difference; a wrong inheritance is a silent error source.
- Family drift propagates to many pubs at once (blast radius).
- Explaining "why did the service tag it this way" needs two layers.

**Verdict.** Use families **as the default inheritance**, with controls: a pub may inherit without an override only if the family base reproduces that pub's held-out XMLs at or above a role-reconstruction accuracy threshold (section 7); otherwise it gets an override or its own profile. A family-base change is evaluated on **every member pub's** held-out set before activation, which bounds the blast radius. If the evaluation finds fewer than the expected savings (for example, most pubs need large overrides), the system degrades gracefully to per-pub profiles with no design change.

## 5. Stage 2: the structured profile

Specification (Pydantic; not yet code in the repo):

```text
StyleProfile {
  profile_id, version, kind: "family" | "pub", parent_id: str | None, content_type
  schema_ref: {schema_id, version} | None
  roles: list[RoleRule]
  sequences: list[ChildOrderRule]       # parent QName -> ordered child-role pattern with support
  inline_rules: list[InlineRule]        # Word emphasis -> XML emphasis markup, run-in rules
  numbering_rules: list[LabelRule]      # list type -> label regex and nesting
  defaults: {fallback_role, fallback_attributes}
  overrides: dict[role_name, RuleOp] | None   # only for kind="pub"
  provenance: {stats_sha256, sample_manifest_sha256, generator_code_version, summary_model, summary_prompt_hash}
}
RoleRule {
  role: str                     # for example "body_paragraph", "comment", "list_item", "heading_l2"
  description: str (<= 200 chars)
  element: QName; attributes: dict[str, AllowedValues]
  allowed_parents: list[QName]
  template_ref: str             # points to a canonical snippet id in stats (not model-authored XML)
  detectors: {text_regex: str | None, label_format: str | None, position: str | None}
  evidence: {support_count, share_of_parent_children, example_node_ids[<=3]}
}
```

**The model's job is limited to names and descriptions.** It cannot invent a role: each `RoleRule` is created from a statistic row, and the verifier rejects a role whose
`support_count` is below minimum, whose attribute values are not a subset of the observed values, whose `allowed_parents` were not observed, or whose `template_ref` does not exist. Templates are **observed XML**, never model-written.

**Important limitation.** Clean XMLs contain **no Word side**. A profile can learn role to markup (and order, labels, inline conventions) but cannot learn "Word style X means role Y" for a pub from XML alone.
Word to role detection therefore comes from (a) universal priors that do not depend on the pub (numbered paragraph is a list item, a heading style is a heading), (b) **document-local alignment**: in the file being processed, unchanged Word paragraphs are aligned to their XML paragraphs, giving free Word-signal to role pairs from the same publication, and (c) later, **editor decisions** stored in `tcs_review_decisions`, which provide real Word-to-role pairs for detector learning (Phase 3). This is a design insight, not an implemented feature; (b) is **[ASSUMED]** feasible because the mapper already aligns paragraphs ([03](03-pg-pipeline.md)).

## 6. Storage

Profiles and statistics live in S3 as immutable, hashed objects; DynamoDB holds a pointer, status and metrics ([07](07-memory-and-data-design.md) section 6). DynamoDB's 400 KB item limit leaves no safe margin for a profile with exemplars; S3 also gives free versioning and diffability.

## 7. Versioning, review, rollback, evaluation before live

| Concern | Design |
|---|---|
| Versions | Immutable `v000001...`; status `draft`, `in_review`, `approved`, `active`, `retired`, `rolled_back`. Jobs pin `style_ref {key, version, sha256}`; in-flight jobs never see a new version |
| Review | A reviewer role (pub/style owner) sees: rule diff against the active version, support and examples per rule, evaluation metrics, affected pubs. Edits create a new draft version (a human can fix a learned rule; the edit is recorded as `edited_by` and re-evaluated) |
| Evaluation before live | (1) **Role reconstruction**: mask 10% of nodes in held-out clean XMLs, predict role and markup from neighbours using the profile, report accuracy per role and overall. (2) **Shadow replay**: re-run the frozen evaluation set of tracked-change jobs with the candidate profile and compare per-change outcomes to the active profile. (3) **Non-inferiority**: silent-error upper bound not worse than the active profile; review rate not up by more than a set margin. (4) **Family fan-out**: for a family base, run (1)-(3) on every member pub |
| Activation | One DynamoDB transaction: set the candidate `approved -> active`, move the `ACTIVE` pointer, retire the previous. Writes `approved_by`, `approved_at` |
| Rollback | Move the `ACTIVE` pointer back to the previous version (one transaction). Past jobs stay reproducible through pinned `style_ref` |
| Staleness | "Styles rarely change": no scheduled relearn. A **drift monitor** compares role distributions in recently editor-verified outputs against the active profile and proposes a new draft when divergence exceeds a threshold; a human decides |

## 8. Runtime retrieval and context budget (KB ch.08)

1. At `prepare`, resolve once: GetItem `ACTIVE` for `(pub, content type)`; else `MEMBERSHIP` then the family's `ACTIVE`; else the default profile (flagged `style=default`). Download the profile from S3, **verify SHA-256**, merge base and override, cache by `(profile_id, version, sha256)` in process memory.
2. Write `style_ref` into the job; units read the cached profile.
3. For an LLM call, **never send the profile**. Send a slice: the roles whose `allowed_parents` include the insertion parent (intersected with schema-allowed children), each rendered as role, one-line description, element, key attributes (about 60 tokens each, at most 12 roles); the ordering rule for that parent; up to 3 local exemplar snippets. Budget about 2,000 tokens; the call record logs the slice hash so the exact slice is reproducible.
4. A deterministic rule can answer without a model: if exactly one allowed role matches the label format and position, the prior is final unless it conflicts with the schema.

## 9. How it fails and how it is tested

| Failure | Mitigation and test |
|---|---|
| Learning from contaminated XML (tracked markup, service output) | Eligibility filter test with `atict` fixtures; provenance field mandatory |
| Summary model invents a role | Verifier test: adversarial summary containing an unsupported role is rejected |
| Tiny pub with unstable statistics | Split-half stability test; the pub inherits a family |
| Family base worsens one pub | Fan-out evaluation gate test with a synthetic outlier pub |
| Corrupt or swapped profile object | Hash mismatch test; reader falls back to family/default and flags |
| Activation race (two reviewers) | Transaction test with concurrent activations; exactly one wins |
| Profile too long for a prompt | Slice builder test: token count at most budget for the largest profile |
| Pure merge function bug | Property tests: `merge(base, {}) == base`; removal then re-addition is idempotent |
