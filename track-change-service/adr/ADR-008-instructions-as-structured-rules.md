# ADR-008: Free-text instructions become closed-vocabulary structured rules

**Status:** Proposed · **Related:** [04](../04-analytical-pipeline.md) section 4, [09](../09-security-and-audit.md)

## Problem
Users type free-text special instructions per file and per pub. They must be checkable against the schema, reusable at pub level, auditable, and safe: instruction text is untrusted and can attempt injection.

## Decision
- A single-turn LLM parser converts text into `InstructionRule` objects drawn from a **closed action vocabulary** (`USE_ROLE`, `USE_ELEMENT`, `SET_ATTRIBUTE`, `PRESERVE_FORMATTING`, `SKIP_CHANGE`, `FORCE_REVIEW`, `NUMBERING_STYLE`, `INSERT_POSITION`) with typed selectors. Anything unrepresentable is returned as `unparsed_spans` and shown to the user.
- Code validates structure, regex safety and limits, then checks each rule against the schema (declared element, allowed child, declared attribute and value) or, with no schema, the GDS list. Conflicts are stored and the rule is **not applied** (schema wins).
- File-scope rules activate for that job and are shown to the submitter. Pub-scope rules require approval by a reviewer before use. Rules are versioned in `tcs_instructions`.
- Only structured rules, never raw text, reach later prompts. No action can relax a gate; `SKIP_CHANGE` and `FORCE_REVIEW` reduce automation only.
- Change records cite the rule IDs that applied or were rejected.

## Alternatives rejected
- **Pass instruction text into every prompt.** Unchecked, injection-prone, untestable, expensive.
- **A rich DSL for users.** Users want free text; training cost.
- **Fine-tuning per pub.** Slow, opaque, unreviewable.
- **Silently ignore what cannot be parsed.** Violates the audit requirement.

## Trade-offs
The vocabulary limits what instructions can express; new needs extend the vocabulary through code. Parser errors are possible, so the parsed rules are shown for confirmation.

## When it fails
Mis-parsed rule (user confirmation, conflict check, evaluation of instruction-driven changes); a pub-level rule that becomes stale (versioning, periodic review); two rules contradicting each other (flagged, neither applies).

## How it is tested
Corpus of instruction texts with expected rule sets; adversarial injection corpus; schema-conflict fixtures against DTD and XSD; property test that no rule action can alter a gate or a threshold.
