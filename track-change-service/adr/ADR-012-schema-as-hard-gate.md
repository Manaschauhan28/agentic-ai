# ADR-012: Schema registry; local and global validity gates; markers validated by code

**Status:** Proposed · **Related:** [03](../03-pg-pipeline.md) section 4, [01](../01-existing-code-assessment.md) section 5

## Problem
Schema validity must be a hard gate on every applied change and on the final file. Today validation is optional (`REQUIRE_SCHEMA_VALIDATION` defaults false; without `XML_SCHEMA_PATH` or `XML_DTD_DIR` the result is `not_performed`), corpus DOCTYPE paths (`C:\Neptune\...`) do not exist on servers, and the schemas live in unrelated Lambda repos. The `atict:add/del/chgm` markers are **declared in no DTD/XSD in the repository**; `Precedent-Reference.xsd` imports an absent `Precedent-atict.xsd`.

## Decision
1. **Schema registry** (`tcs_schemas` + S3 `tcs/schemas/...`): versioned, hashed DTD/XSD files promoted from the Lambda repos (PG: `KnowHow.dtd`, `lnb-practicalguidance.dtd`, `Precedent-Reference.xsd`; Analytical: the 20 DTDs). PG profiles reference a schema directly; Analytical resolves by the DOCTYPE system-ID basename.
2. **Per-change local validity**: validate the modified parent's subtree. DTD: `etree.DTD.validate` on a detached subtree **[VERIFIED with lxml 6.1.3]**. XSD: non-global roots cannot be validated **[VERIFIED]**, so use an ancestor-chain stub where legal, otherwise rely on the whole-document check and bisect by unit.
3. **Global validity at merge** of the accepted projection; on failure bisect by unit and demote the offending unit's changes to `needs_review(SCHEMA_INVALID)`.
4. **Defaults**: validation required; `not_performed` allowed only for profiles explicitly flagged `schema_available=false`, and then the result says so.
5. **Markers**: validated by code (accepted and rejected projections, marker ownership); the result reports `markup_schema: code_only`. **We report this as a finding and do not extend or invent schema declarations.** Request the authoritative marker-aware schema (Q1).
6. Instructions that conflict with the schema are not applied and are recorded.

## Alternatives rejected
- **Validate only at the end.** One bad edit demotes the whole file or ships invalid XML.
- **Declare `atict` in our own copy of the DTD.** An invented workaround that could diverge from downstream; explicitly out of bounds.
- **Disable validation where no schema resolves.** Silent weakening; replaced by a visible `schema_available=false` flag, GDS membership gate and lower automation.
- **Whole-file validation per change.** Quadratic cost.

## Trade-offs
XSD local checks are weaker than DTD ones; marker placement rests on our own tests until the schema exists; validator thread-safety is **[UNVERIFIED]** (one validator per process, serialised per thread until tested).

## When it fails
Schema version mismatch between the generating pipeline and the registry (pin by hash, record in the job); a DTD that allows what editors consider wrong (outside our authority; flagged by audit); unresolvable DOCTYPE (default profile, flagged).

## How it is tested
Content-model violation fixtures for DTD and XSD; bisection test with an injected invalid unit; registry hash tests; a test that every parser instance disables entity and network access; marker placement fixtures.
