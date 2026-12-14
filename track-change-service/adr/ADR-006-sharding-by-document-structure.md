# ADR-006: Shard by aligned document structure; global pass for global effects

**Status:** Proposed · **Related:** [02](../02-high-level-architecture.md) section 5

## Problem
Today one process holds the whole Word DOM and XML tree, with a 3,600 s workflow timeout, 500 MB input cap and a 5-job fleet limit. Documents up to 10,000 pages need parallel processing, bounded memory per worker, resumability and a conflict-free merge. Some edits are inherently global (footnote numbering, TOCs, moves, deletions spanning sections).

## Decision
1. A planner builds a heading/numbering skeleton of each side, aligns them top-down, and cuts **units** at the shallowest aligned subtree with at most about 200 changes or 5 MB of XML **[ASSUMED, tuned by benchmark]**.
2. Each unit receives its XML subtree (plus ancestor stub), Word paragraph range, its changes and read-only neighbour context.
3. Units edit and mark up **their own slice** and write per-change results; they never touch other slices.
4. Changes whose Word range crosses shard roots, footnote and TOC changes, moves and renumbering are routed to a **serial global pass** after unit merge.
5. The merger splices slices and asserts: touched-node sets are disjoint; bytes outside slices are unchanged; the rejected view of the whole equals the source; the accepted view equals the splice of accepted slices.
6. Unaligned sections are flagged `needs_review(SECTION_UNALIGNED)`; they are never force-fitted.

## Alternatives rejected
- **Fixed-size page or byte chunks.** Cut sentences and structures; breaks context windows and schema scope.
- **Per-change parallelism.** Too fine; shared mutable XML; large overhead.
- **Whole-document processing with bigger machines.** Simple but hits memory, timeout and single-point-of-failure limits; reasonable fallback for small jobs (a job with one unit is the same code path).
- **Optimistic parallel patching with conflict detection afterwards.** Hard to reason about; disjoint ownership is simpler and verifiable.

## Trade-offs
Needs a trustworthy skeleton alignment; boundary cases promoted to the serial pass reduce parallelism; unit-local schema checks for XSD need stubs ([03](../03-pg-pipeline.md) section 4).

## When it fails
Poor heading structure (flat documents): one huge unit, slow but correct; wrong top-level alignment: flagged, not guessed; a global-effect misclassification: change handled in a unit and breaks numbering, caught by the merged-file checks and demoted.

## How it is tested
Property test: partition then merge equals single-unit processing on the same document (byte-identical output); crossing-range fixtures; large synthetic documents at 10, 100, 1,000 and 10,000 pages with wall-time and RSS recorded; merge invariant violation injection.
