# ADR-001: Evolve the existing service, do not rewrite

**Status:** Proposed · **Related:** [01](../01-existing-code-assessment.md), [14](../14-roadmap-and-risks.md)

## Problem
The brief reads like a new service, but the repository already contains `Quantum-Change-Updater` (about 58,500 lines, 166 test files, 1,933 passing tests per `CLAUDE.md` on 2026-12-11) that implements validate, convert, extract, map, verify, recover, patch, correctness, gate and publish for both streams. A rewrite would discard years of fixes for PG, Precedent, tables, footnotes and formatting.

## Decision
Treat TCS as the **next architecture of QCU**. Keep the extraction, mapping, patching, markup, preservation, correctness, registry, recovery and publication code. Add the missing capabilities as new components or thin refactors (schema registry, Style Engine, instruction rules, sharding, result contract, evaluation, queue backend). Keep the public routes, request fingerprint idempotency and JOBS handoff stable; add fields only. Introduce changes behind `PROCESSING_BACKEND` and per-profile flags.

## Alternatives rejected
- **Greenfield rewrite on ADK 2.x.** Highest risk: re-implementing thousands of measured behaviours; accuracy would regress before it improves; no evidence the existing mapper is the bottleneck.
- **Wrap QCU as a black box behind a new service.** Duplicates deployment and hides the seams (units, per-change status) we need to change.
- **Fork per stream.** Doubles maintenance; the pipeline is already shared.

## Trade-offs
Inherits a 4,192-line patcher and documentation drift ([01](../01-existing-code-assessment.md) section 6). Mitigated by "wrap, do not rewrite", frozen replay gates and house rules (complexity < 15 for new code).

## When it fails
If the Phase 0 baseline shows the mapper or patcher cannot reach the silent-error target even with calibration and flagging, specific components are replaced (named per module), not the service. If ADK 2.x migration proves unworkable, the current stage loop stays ([ADR-002](ADR-002-adk-2x-workflow.md)).

## How it is tested
Existing suite must stay green at every step; contract tests lock today's API fields; frozen replay compares per-change outcomes before and after each refactor.
