# Architecture Decision Records

Format for every record: **Status**, **Problem**, **Decision (how it works)**, **Alternatives rejected**, **Trade-offs**, **When it fails**, **How it is tested**. Statuses: `Proposed` (this design), `Accepted` (stakeholder-approved), `Deferred`, `Superseded`. All records are `Proposed` until Phase 0 closes ([14](../14-roadmap-and-risks.md)).

| ADR | Decision | Main documents |
|---|---|---|
| [001](ADR-001-evolve-existing-service.md) | Evolve the existing Quantum-Change-Updater, do not rewrite | [01](../01-existing-code-assessment.md) |
| [002](ADR-002-adk-2x-workflow.md) | ADK 2.x `Workflow` for the per-unit graph; upgrade from 1.38 | [06](../06-agent-and-workflow-design.md) |
| [003](ADR-003-orchestration-layers.md) | Job-level orchestration with SQS + ECS workers + DynamoDB; no Step Functions | [02](../02-high-level-architecture.md), [08](../08-reliability-and-failure-handling.md) |
| [004](ADR-004-state-in-dynamodb-and-s3.md) | Durable state in DynamoDB and S3; EFS demoted to scratch | [07](../07-memory-and-data-design.md) |
| [005](ADR-005-mapping-strategy.md) | Tiered deterministic-first mapping with LLM tie-break and calibrated confidence | [03](../03-pg-pipeline.md) |
| [006](ADR-006-sharding-by-document-structure.md) | Shard by aligned document structure; global pass for global effects | [02](../02-high-level-architecture.md) |
| [007](ADR-007-style-families-and-s3-profiles.md) | Style families with base + override; profiles in S3, pointers in DynamoDB | [05](../05-style-engine.md) |
| [008](ADR-008-instructions-as-structured-rules.md) | Free-text instructions become closed-vocabulary structured rules | [04](../04-analytical-pipeline.md) |
| [009](ADR-009-result-contract.md) | Per-change status is primary; file outcome is derived | [08](../08-reliability-and-failure-handling.md), [13](../13-vibe-editor-integration.md) |
| [010](ADR-010-error-metric-and-evaluation-set.md) | Silent error rate per change with a confidence bound; probability-sampled audit | [10](../10-evaluation-and-quality.md) |
| [011](ADR-011-llm-access-path.md) | LiteLLM through ADK; model per role in config; keep the gateway, evaluate direct Bedrock | [06](../06-agent-and-workflow-design.md) |
| [012](ADR-012-schema-as-hard-gate.md) | Schema registry; local and global validity gates; markers validated by code | [03](../03-pg-pipeline.md) |
| [013](ADR-013-doc-conversion-fidelity.md) | `.doc` conversion with fidelity gates; fail rather than guess | [03](../03-pg-pipeline.md) |
| [014](ADR-014-agents-vs-workflow-nodes.md) | One tool-loop agent; everything else code or single-turn LLM nodes | [06](../06-agent-and-workflow-design.md) |
