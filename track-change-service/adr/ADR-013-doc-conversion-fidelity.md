# ADR-013: `.doc` conversion with fidelity gates; fail rather than guess

**Status:** Proposed · **Related:** [03](../03-pg-pipeline.md) section 6

## Problem
Tracked changes must be read from OOXML. `.doc` is converted by LibreOffice (`soffice --headless`) or, on Windows, Word COM. QCU validates only the package (ZIP, content types, size) and **does not check that revisions survive conversion** **[VERIFIED]**. The conversion subprocess has no timeout of its own, and `auto` chooses by availability, not by failure. A lossy import produces *silently wrong* output, the worst class.

## Decision
- Conversion happens in `prepare` through the `convert_doc_to_docx` tool, with a **hard timeout (300 s) and process kill**, a throwaway profile directory (existing), limited per-task concurrency, hash-keyed caching (existing).
- Fidelity gates: package validity (existing); plausibility checks on revisions (author/date present, deleted runs have text, accepted and rejected views consistent); output invariants downstream (rejected view equals source; accepted text equals Word text for applied changes).
- **Measurement, not trust**: Phase 0 compares LibreOffice and Word COM on a sample corpus to estimate the divergence rate; the offline audit host (Windows with Word) repeats the comparison on audit samples. QCU has one prior data point of identical output on one document **[VERIFIED in `CLAUDE.md`]**.
- On timeout or invalid package: retry once, then `FAILED(DOC_CONVERSION_FAILED)`. On plausibility failure: `FAILED(DOC_CONVERSION_FIDELITY)` with a request to re-save as `.docx`. We do not apply changes from a suspect extraction.
- Evaluation always stratifies by `source_format`. Long-term, ask upstream intake to require `.docx`.

## Alternatives rejected
- **Trust the converter.** The risk is silent.
- **Always require Word COM.** Needs Windows hosts and licences; not in the Linux container design (assumption A9).
- **Send the `.doc` to an LLM or OCR.** Not exact, expensive, unverifiable.
- **Convert twice with two engines in production.** Only one Linux-capable engine exists; the audit host is the independent check.

## Trade-offs
Some `.doc` files will fail instead of producing partial output; editors must re-save as `.docx`. Accepted because wrongly extracted changes are the costliest error.

## When it fails
LibreOffice import loss that preserves plausibility (undetectable by LibreOffice itself; only the independent comparison and downstream invariants catch it; R4 in [14](../14-roadmap-and-risks.md)); a converter crash on unusual files (kill and fail); a profile-lock contention (throwaway profile avoids).

## How it is tested
Synthetic `.doc`/`.docx` pairs through the plausibility checks; kill-and-timeout test with a hung stub converter; corpus comparison run in Phase 0 (LibreOffice vs Word COM) with a published divergence report.
