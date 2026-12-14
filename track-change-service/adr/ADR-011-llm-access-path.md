# ADR-011: LLM access through LiteLLM and ADK; model per role in configuration; gateway kept, direct Bedrock evaluated

**Status:** Proposed · **Related:** [06](../06-agent-and-workflow-design.md) section 7, [09](../09-security-and-audit.md), [11](../11-observability-and-cost.md)

## Problem
The brief says Claude Sonnet on Amazon Bedrock via LiteLLM and ADK, with no hard-coded model name, task roles preferred over keys, and structured output. What exists: LiteLLM through an **AI gateway**, not Bedrock directly.

## Facts **[VERIFIED]** unless marked
- `agents/runtime.py` builds `ManagedLiteLlm(model, llm_client=SecretInjectingClient(), ...)` with a process semaphore (default 10), 429 backoff, per-run call cap and usage recording. Credentials (`AI_GATEWAY_TENANT_KEY`, `AI_GATEWAY_ENDPOINT`) come from Secrets Manager. Non-prod model string `litellm_proxy/<deployment>`; prod `anthropic/<deployment>`. There is no `bedrock/` prefix or Bedrock client anywhere.
- `google.adk.models.lite_llm.LiteLlm(model, **kwargs)` exists in ADK 2.16.1; its capability probe reports `output_schema_and_tools=False` for Claude-family models routed through Bedrock, Anthropic or unknown proxies. So an agent with `output_schema` must have no tools.
- LiteLLM 1.103.10's local model map contains `us.anthropic.claude-sonnet-5-5` (provider `bedrock_converse`, function calling and response schema flagged supported, 1,000,000-token context, caching flagged supported) and prices of 2.2 and 11 USD per million input/output tokens. The map is package data, not a live price list.
- Calls to Bedrock itself, model access in the target accounts, gateway rate limits and gateway data terms are **[UNRUN]/[UNVERIFIED]** (no credentials here).

## Decision
1. Keep LiteLLM through ADK `LiteLlm` as the one access layer. Model strings are **per-role configuration** (`resolver`, `classifier`, `recovery`, `selector`, `parser`, `summarizer`), defaulting to the environment-selected `ModelConfig`; no model name appears in code.
2. Keep the **gateway path as the default** (it exists, is operated, and carries the tenant controls). In Phase 0 evaluate **direct Bedrock via the ECS task role** as an alternative: it removes a long-lived key and a hop, but loses gateway controls and requires model-access, quota and cost-allocation setup.
3. Structured output: single-turn agents use `output_schema` with no tools; the tool-loop agent returns through tools and deterministic validation.
4. Cheaper models may serve simple roles (`parser`, `summarizer`) once the evaluation shows no loss; this is a config change gated by the evaluation.

## Alternatives rejected
- **Call Bedrock with boto3 directly.** Bypasses ADK's model interface and LiteLLM's retries/usage handling; contradicts the brief.
- **Hard-code the model.** Prohibited; breaks rollback of model changes.
- **Switch to direct Bedrock immediately.** Unverified quotas and approvals; cost of change without evidence.

## Trade-offs
Gateway: one more dependency and unknown limits (Q9, Q12); direct: IAM and quota work. Per-role models increase the evaluation matrix.

## When it fails
Gateway throttling or model deprecation (breaker, degrade, canaries detect behaviour change); schema-constrained output unsupported by a model (Pydantic validation rejects; falls to `needs_review`); a model swap changes calibration (re-fit before enabling).

## How it is tested
Capability test per configured model (schema output, tool calling) at startup/CI; stubbed model tests for gates; live provider tests are opt-in (the repo has `Tests/live/provider.py` **[VERIFIED]**); daily canary job checks behaviour drift; evaluation runs on every model or prompt change.
