# ADR-004: Durable state in DynamoDB and S3; EFS demoted to scratch

**Status:** Proposed · **Related:** [07](../07-memory-and-data-design.md), [12](../12-deployment-and-operations.md)

## Problem
QCU keeps run state, locks, idempotency indexes and the queue on a shared EFS mount (`FileRunRepository`, `lease.json` OS locks, five slot locks, `.track_and_update_queue/`). That makes correctness depend on NFSv4 locking, atomic rename and hard links, limits fleet concurrency to 5, and is hard to observe. The brief names DynamoDB and S3 as the stores and prefers task roles.

## Decision
- **DynamoDB** holds control state (jobs, units, per-change summary rows, styles, instructions, decisions) with conditional writes.
- **S3** holds artifacts, results and profiles, each referenced by SHA-256 (the existing `ArtifactRef` pattern).
- **EFS** becomes optional per-task scratch and a transitional mount; workers hydrate a local working directory from S3 and write results back. No lock semantics are relied on.
- Migration is staged: Phase 1 keeps today's run-directory code running on EFS for the single-unit path while new state is written to DynamoDB; Phase 2+ moves the repository abstraction to S3/DynamoDB and removes file locks.

## Alternatives rejected
- **Keep EFS as the coordination layer.** Works, but caps scale and blocks fan-out beyond a handful of workers.
- **A relational database (Aurora/RDS).** Not in the platform list; DynamoDB's access patterns here are keyed lookups.
- **Everything in DynamoDB.** Item limit of 400 KB; artifacts and profiles are large and hashed objects.
- **Everything in S3.** Cannot do conditional state transitions or queries by status.

## Trade-offs
Run directories are filesystem-shaped across QCU (many modules read paths); hydration adds copy time and an abstraction to build (`RunRepository` interface). Eventual-consistency concerns are minimal (S3 and DynamoDB offer strong read-after-write for these operations).

## When it fails
Lost update on a job row (optimistic `version`), duplicate unit writes (attempt-conditional puts), partial artifact upload (hash verification before use), item growth (the existing usage item with an embedded call list, see [07](../07-memory-and-data-design.md) section 2.8).

## How it is tested
Concurrent-writer and replay tests against DynamoDB Local (the repo has an opt-in live DynamoDB harness); artifact-hash tamper test; a migration test that runs the same job on the EFS repository and the S3/DynamoDB repository and compares results byte for byte.
