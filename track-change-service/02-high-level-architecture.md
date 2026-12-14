# 02 - High-Level Architecture

**Status:** draft · Related: [00](00-requirements-and-assumptions.md), [01](01-existing-code-assessment.md), [06](06-agent-and-workflow-design.md), [07](07-memory-and-data-design.md), [08](08-reliability-and-failure-handling.md)
KB chapters relied on: [02](../agentic-ai/02-ai-workflow-vs-agentic-workflow.md), [03](../agentic-ai/03-single-agent-vs-multi-agent.md), [09](../agentic-ai/09-production-agentic-ai.md), [11](../agentic-ai/11-advanced-agentic-patterns.md).

## 1. Design in one paragraph

A job is a durable record in DynamoDB with artifacts in S3. An **API** accepts it and enqueues a *prepare* message.
A **planner** worker converts and parses the Word file, builds a structural skeleton of both documents, and splits the
work into **units** (a section of XML plus the Word paragraphs and changes aligned to it). **Unit workers** process units
in parallel, each running a small ADK `Workflow` in which code does everything it can and an LLM node is called only
for ambiguity and for classifying added content. Each LLM answer is a structured *proposal* that passes schema, style,
instruction and confidence gates before deterministic code applies it. A **merger** splices unit outputs, derives the
`atict` markup, runs correctness and schema checks, and the **completion gate** assigns per-change statuses and a
file outcome. The result is a package a review UI can consume. Nothing in this path asks an LLM to write XML.

## 2. End-to-end system

```mermaid
flowchart LR
    subgraph Upstream
      L1[PG Lambda router]
      L2[Analytical Lambda router]
      UI[Vibe editor future]
    end
    subgraph TCS[Track Change Service on ECS]
      API[API service\nauth, validate, enqueue, status, result]
      PL[Planner workers\nconvert, extract, skeleton, shard plan]
      UW[Unit workers\nADK Workflow per unit]
      MG[Merger workers\nsplice, markup, correctness, schema, gate]
      SE[Style Engine workers\noffline learning]
    end
    subgraph AWS
      Q[(SQS queues\nprepare, unit, merge + DLQs)]
      DDB[(DynamoDB\njobs, units, change results,\nstyles, instructions)]
      S3[(S3\ninputs, plans, unit artifacts,\nresults, styles, schemas)]
      SM[(Secrets Manager)]
      BR[AI gateway to Bedrock\nClaude Sonnet]
    end
    JOBS[(JOBS tables\nEDITOR_READY)]
    L1 --> API
    L2 --> API
    UI --> API
    API --> DDB
    API --> Q
    Q --> PL
    Q --> UW
    Q --> MG
    PL --> S3
    UW --> S3
    MG --> S3
    PL --> DDB
    UW --> DDB
    MG --> DDB
    UW --> BR
    SE --> BR
    SE --> S3
    SE --> DDB
    MG --> JOBS
    TCS --> SM
```

**Execution flow.**
1. A Lambda router (or the future UI) POSTs to the API. The API authenticates the caller, validates parameters, binds the GUID to a request fingerprint (same idempotency contract as today), snapshots the effective instructions, writes the job, and enqueues `prepare`. It returns `202` with a `Location` header, exactly as the current route does.
2. A planner worker pulls the message, fetches inputs from S3 (or Contenta for Analytical), converts `.doc`, extracts changes, builds both skeletons, aligns them, plans units and writes `plan.json`. It creates one unit row per unit and enqueues unit messages.
3. Unit workers process messages in parallel. Each unit is idempotent and writes a result artifact plus per-change rows. The last unit to finish (atomic counter) enqueues `merge`.
4. The merger splices, builds markup, runs verification and the gate, publishes to S3, and hands off to JOBS using the current handoff code.
5. Status and results are readable at any time from DynamoDB and S3. Review decisions (later phase) re-enter at the merger.

## 3. The two streams share one pipeline

```mermaid
flowchart TD
    REQ[Request: source_type] --> P{Profile resolver}
    P -- pg --> PGP[PG profile\njurisdiction x content type]
    P -- analytical --> AMP[Analytical profile\npub x content type]
    PGP --> SCH1[Schema registry\nDTD or XSD per profile]
    AMP --> SCH2[Schema registry\nDTD resolved from DOCTYPE]
    AMP --> STY[Style Engine\nfamily base + pub override]
    AMP --> INS[Instruction rules\nfile + pub]
    PGP --> PGPROC[PgContentProcessor\nsection-scoped mapping,\nlist and note policies]
    AMP --> AMPROC[AmContentProcessor\ncontainer mapping,\nstyle-driven insertion]
    SCH1 --> COMMON
    SCH2 --> COMMON
    STY --> COMMON
    INS --> COMMON
    PGPROC --> COMMON
    AMPROC --> COMMON
    COMMON[Common pipeline\nextract, shard, map, gate, patch,\nmarkup, correctness, merge]
```

**Execution flow.** One resolver turns the request into a *profile*: the schema to enforce, the content processor, and
(Analytical only) the style profile and instruction rules. Everything after that point is shared code. The two streams differ
in *inputs to the gates*, not in the pipeline. PG relies mainly on schema and section structure; Analytical relies on learned
style and instructions because no per-pub schema exists. This keeps one deterministic spine and one result contract.
Details: [03](03-pg-pipeline.md), [04](04-analytical-pipeline.md).

## 4. Deterministic vs LLM responsibilities per stage

```mermaid
flowchart LR
    A[Validate and convert] --> B[Extract changes] --> C[Skeleton align and shard]
    C --> D[Map change to node]
    D --> E{Unique and confident?}
    E -- yes --> G[Gate]
    E -- no --> F[LLM: choose among candidates]
    F --> G
    D --> H{Added content?}
    H -- yes --> I[Deterministic prior role]
    I --> J[LLM: classify role if prior is ambiguous]
    J --> G
    G --> K[Apply on slice] --> L[Merge and markup] --> M[Verify and gate] --> N[Publish]
    style F fill:#fde9c9,stroke:#b36b00
    style J fill:#fde9c9,stroke:#b36b00
```

| Stage | Code / LLM / agent | Why (KB ch.02 test: "could this node be an `if`?") |
|---|---|---|
| Validate input, size, type, zip safety | Code | Exact rules |
| `.doc` -> `.docx`, fidelity gate | Code (tool) | Binary conversion; parity check is arithmetic |
| Extract `w:ins/del/rPrChange...` | Code | OOXML is exact |
| Skeleton alignment, sharding | Code | Headings, numbering, text hashes |
| Map change to node: exact, contextual, fuzzy | Code | Scores and margins; auditable |
| Pick one of up to 20 candidates when ambiguous | **LLM (single-turn, schema output, no tools)** | Semantic tie-break; closed candidate set |
| Classify added content | Code prior, then **LLM single-turn** only if the prior is ambiguous | Needs reading the paragraph and neighbours |
| Parse free-text instructions | **LLM single-turn at submission**, then code validates | Natural language to closed vocabulary |
| Summarise style statistics | **LLM single-turn offline**, then code re-checks every claim against statistics | Compression of evidence |
| Recover failed mappings | **Agent with tools (existing `ConversionAgent`)**, bounded | Path depends on findings; the only genuinely agentic step |
| Apply edit, derive markup, splice | Code | Must be exact and reversible |
| Correctness comparison, schema, gate | Code | Independent verification |
| Choose correction operation after a failed check | LLM selects code-issued operation IDs (existing `xml_patcher`) | Already built; cannot author XML |

Every LLM step returns a Pydantic object. The guard function, not the model, decides whether it is used ([06](06-agent-and-workflow-design.md) section 5).

## 5. Scale: 10 to 10,000 pages

The hard problem is that today's pipeline is **one process, whole-DOM, 3,600 s timeout, five jobs fleet-wide** [VERIFIED, [01](01-existing-code-assessment.md)].

**Sizing assumptions [ASSUMED, validate in Phase 0].** 10,000 pages is about 5 million words. `document.xml` is 15-40 KB/page, so up to
about 300 MB uncompressed; the publication XML is tens of MB. lxml needs roughly 5-10x the file size in memory, so a planner for
the largest job needs 16-32 GB (Fargate supports this) until extraction streams. Change density is skewed: 3,000-10,000 changes at the top size.

**Measured baseline [VERIFIED, `CLAUDE.md`].** 1,871 events in 51 documents in 1,278 s total, or about 0.7 s per event end to end, with no document regressing. Superlinear costs were fixed once (167 s to 45 s on an 8-event chapter). The largest observed document is not recorded; no per-megabyte benchmark exists. Phase 0 must produce one.

### 5.1 Partitioning by document structure

1. **Skeleton pass (planner, whole document, cheap).** Build a heading tree and paragraph index for Word (`word_nodes.json` already holds `heading_path` and `parent_xpath`) and a container index for XML (`xml_index`). Align the two trees top-down: match section headings and numbering first, then descend. Each matched pair is a candidate *shard root*.
2. **Shard rule.** Walk the aligned tree and cut at the shallowest level where a subtree has at most **200 changes or 5 MB of XML** [ASSUMED defaults, tuned by benchmark]. A section with more changes is split at its children. A leaf that is still too big stays one unit; it is slow, not wrong.
3. **Unit = shard root XML subtree + Word paragraph range + its changes + overlap context.** Overlap: the previous and next sibling headings and two neighbour paragraphs on each side, read-only, so insertions at a boundary can see neighbours.
4. **Global-effect changes are not sharded.** Footnote insert/delete (global numbering and the reserved footnote range), TOC entries, tracked moves, deletions that span sections, and style-number renumbering go to a serial **global pass** after unit merge. QCU already treats footnotes and TOCs as special cases (`footnote_mapping.py`, TOC handling) **[VERIFIED]**; this makes the boundary explicit.
5. **Unaligned regions.** If a Word section has no XML counterpart (or the reverse), its changes become `needs_review` with `reason=SECTION_UNALIGNED`; they are never guessed into another section.

### 5.2 Context each unit receives

| Item | Rule |
|---|---|
| Unit XML slice | Subtree bytes plus an **ancestor stub** (QName, attributes, ids of ancestors) so context checks and schema checks have the path |
| Word paragraphs | The range for the unit plus overlap; text, formatting runs, numbering, revision metadata |
| Changes | Only the unit's changes, with `left_context`/`right_context` 180-char windows (already in `RevisionEvent`) |
| Schema | Reference to the pinned schema version; loaded once per process |
| Style slice (Analytical) | Roles allowed at the insertion parent, at most about 2,000 tokens, plus up to 3 local exemplars |
| Instruction rules | Only rules whose scope selector matches the unit |
| LLM calls | Receive candidate IDs and short excerpts, never the whole unit ([KB 08](../agentic-ai/08-context-engineering-and-memory.md)) |

### 5.3 Parallelism, merge and conflicts

```mermaid
sequenceDiagram
    participant PL as Planner
    participant Q as SQS unit queue
    participant UW as Unit workers (N)
    participant D as DynamoDB
    participant MG as Merger
    PL->>D: write job plan, create unit rows
    PL->>Q: enqueue one message per unit
    par each unit
      Q->>UW: unit message
      UW->>UW: ADK Workflow on slice
      UW->>D: conditional write change rows, unit result
      UW->>D: atomic ADD units_done, if last then enqueue merge
    end
    D-->>MG: merge message
    MG->>MG: splice slices, global pass, markup
    MG->>MG: rejected view equals source, accepted view validates
    MG->>D: final per-change status, job outcome
```

- **Conflict detection.** Units own disjoint subtrees, so unit outputs cannot overlap by construction. The merger asserts it: (a) the set of node identities touched by each unit is disjoint; (b) outside all unit slices the output bytes equal the input bytes; (c) the **rejected projection of the merged output equals the original XML** (QCU already enforces this per file); (d) the accepted projection equals the splice of the accepted slices. A failed assertion demotes that unit's changes to `needs_review`, never silently drops them.
- **Overlapping changes across units** (for example a deletion crossing a boundary) are detected during planning (a change whose Word range crosses two shard roots) and promoted to the global pass.
- **Single `time` value.** QCU stamps every marker with one epoch-millisecond `time` per run. The planner fixes this value in the plan so units and replays are byte-reproducible.

### 5.4 Throttling and cost

- Per-task LLM concurrency stays at the existing semaphore (default 10). Fleet-wide concurrency = tasks x 10, capped by a configured **fleet token budget** and adaptive back-off on 429 (AIMD: halve on throttle, add one per quiet minute). The gateway's real limits are unknown (Q9).
- Cost model **[ASSUMED parameters, formulas exact]**. Let `N` = changes, `a` = fraction escalated to an LLM, `n_add` = added paragraphs classified, `t_in`, `t_out` = tokens per call, `p_in`, `p_out` = price per million tokens.
  `cost = (N*a*(t_in_resolve*p_in + t_out_resolve*p_out) + n_add*c*(t_in_class*p_in + t_out_class*p_out) + recovery) / 1e6`.
  Example: N = 8,000, a = 8%, resolve 8k in/0.8k out, `n_add` = 1,200 with c = 40% needing a model, classify 4k in/0.4k out, price 2.2 and 11 USD per million (LiteLLM local price map for a US Bedrock Sonnet 5.5 profile, **[VERIFIED in the map, not against AWS's live price list]**): resolve = 640 calls x (17.6 + 8.8 mUSD) = about 16.9 USD; classify = 480 calls x (8.8 + 4.4 mUSD) = about 6.3 USD; recovery and retries assumed to add 50% = about 11.6 USD; **about 35 USD for the largest job**, and cents for a 10-page file. Deterministic work costs compute only. The point is the structure: cost scales with the *ambiguous fraction*, which the benchmark must measure.
- Prompt caching is available on these models in the price map (`supports_prompt_caching`), so repeated static prefixes (instructions, schema slice) can be cached **[UNRUN through the gateway]**.

## 6. Deployment topology

```mermaid
flowchart TB
    subgraph VPC[VPC private subnets]
      ALB[Internal ALB\n/quantum_change_updater/*]
      subgraph ECS[ECS cluster Fargate]
        A[tcs-api\n2+ tasks, 1 vCPU 2 GB]
        P[tcs-planner-merger\n1-4 tasks, 8 vCPU 32 GB]
        U[tcs-unit-worker\n2-30 tasks, 2 vCPU 8 GB]
        S[tcs-style-batch\nrun-task or schedule]
      end
      EFS[(EFS optional scratch)]
    end
    SQS[(SQS)]
    DDB[(DynamoDB)]
    S3[(S3 bucket 8059-quantum-env)]
    SEC[(Secrets Manager)]
    GW[AI gateway]
    BR[Bedrock]
    CW[CloudWatch logs, metrics, alarms]
    ALB --> A
    A --> SQS
    SQS --> P
    SQS --> U
    A --> DDB
    P --> DDB
    U --> DDB
    P --> S3
    U --> S3
    S --> S3
    U --> GW
    S --> GW
    GW --> BR
    A --> SEC
    ECS --> CW
    P -.-> EFS
```

**Execution flow.** The ALB route stays the same, so Lambda callers do not change. The API is stateless. Planner/merger and unit workers are separate ECS services so memory-hungry whole-document work and small parallel unit work scale on different signals (queue depth per task). The Style Engine runs as an on-demand ECS task. All AWS access uses task roles; Secrets Manager holds the gateway credential and Contenta credentials only ([09](09-security-and-audit.md)). EFS becomes optional scratch ([ADR-004](adr/ADR-004-state-in-dynamodb-and-s3.md)). Sizing and rollout: [12](12-deployment-and-operations.md). **These are proposals for human implementation; house rules bar assistant sessions from infrastructure changes.**

## 7. Orchestration layers

| Layer | Owns | Technology | Alternative rejected |
|---|---|---|---|
| Job | Admission, retries, fan-out, fan-in, DLQ, status | SQS + ECS workers + DynamoDB | Step Functions Distributed Map; AWS Batch; the current EFS file queue |
| Unit | The sequence of steps and bounded model calls for one shard | ADK 2.x `Workflow` | Deprecated `SequentialAgent`/`LoopAgent`; custom loop only |
| Step | One bounded decision | `LlmAgent` single-turn or function node | Multi-agent supervisor |

Reasoning and trade-offs are in [ADR-003](adr/ADR-003-orchestration-layers.md) and [ADR-002](adr/ADR-002-adk-2x-workflow.md). Short version: Step Functions is attractive for fan-out but adds a second orchestrator, payload limits and per-transition cost for a fan-out of only tens to low hundreds of units; the team already runs SQS-triggered Lambdas; and ADK `Workflow` is mandated for the unit graph.

## 8. Failure modes of the architecture itself

| Failure | Effect | Mitigation |
|---|---|---|
| Skeleton alignment wrong at the top level | Whole sections unaligned | Align by text hash and numbering, fall back to `needs_review` per section; benchmark on corpus |
| Shard boundary cuts a logical edit | Orphan half-change | Planning detects crossing ranges and promotes to the global pass |
| Planner out of memory on the largest job | Job stuck | Size by file size at admission; large-memory task definition; streaming extraction in Phase 2 |
| Fan-in counter lost or double-incremented | Merge never or twice | Per-unit conditional write sets `unit.state=DONE` once; counter derived from unit rows; merge guarded by job state transition |
| Fleet LLM throttle | Slow, not wrong | AIMD, queue backpressure, per-job token budget |

## 9. How the design is tested

Deterministic units (extraction, alignment, shard planning, splice invariants, gates) run with no model. Workflow routing and
gates are tested with stub model nodes ([KB 10](../agentic-ai/10-agent-evaluation-and-testing.md)). Scale is tested by replaying
synthetic and real documents at 10, 100, 1,000 and 10,000 pages in a staging environment and checking wall time, memory,
and the splice invariants. Accuracy testing is in [10](10-evaluation-and-quality.md).
