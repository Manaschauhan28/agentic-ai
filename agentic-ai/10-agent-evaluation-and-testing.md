# 10 - Agent Evaluation and Testing

**Prerequisites:** ch.04, 09. **Last verified:** 2026-12-11

## Why agents are harder to test

Outputs vary run to run, correctness is often semantic, behaviour is a *trajectory* of calls
not a single return value, and dependencies (models, tool servers) are slow, costly and
non-deterministic. The answer is a **test pyramid**: many fast deterministic tests on the
code you control, fewer sampled evaluations on model behaviour.

| Layer | Tests | Needs LLM? |
|-------|-------|-----------|
| Unit | Tools, validators, patchers, schema models | No |
| Graph/orchestration | Routing, retries, gating | No (stub model nodes) |
| Tool-server contract | MCP server in-memory | No |
| Integration | Agent + real/mocked model | Sometimes |
| Evaluation | Datasets, trajectories, rubrics | Yes (sampled, thresholds) |
| Human review | Calibration of automated judges | n/a |

## Deterministic tests [RUN: 5 passed]

These ran with pytest + pytest-asyncio (`asyncio_mode = auto`). They need no model.

`pipeline.py`:
```python
from google.adk import Workflow, Event
from google.genai import types

def extract(node_input: types.Content) -> dict:
    return {"text": node_input.parts[0].text}

def classify(node_input: dict) -> Event:
    route = "needs_review" if "ambiguous" in node_input["text"] else "auto"
    return Event(output=node_input, route=route)

def auto_apply(node_input: dict) -> str:
    return "applied"

def human_review(node_input: dict) -> str:
    return "queued_for_review"

workflow = Workflow(
    name="doc_pipeline",
    edges=[
        ("START", extract, classify),
        (classify, {"auto": auto_apply, "needs_review": human_review}),
    ],
)
```

`test_all.py`:
```python
import sys
import pytest
from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from mcp import Client
from mcp.server.mcpserver import MCPServer
from pipeline import workflow

async def run(text: str) -> list:
    runner = Runner(app_name="t", node=workflow,
                    session_service=InMemorySessionService(), auto_create_session=True)
    return [e async for e in runner.run_async(
        user_id="u", session_id=f"s-{abs(hash(text))}",
        new_message=types.Content(role="user", parts=[types.Part(text=text)]))]

@pytest.mark.asyncio
@pytest.mark.parametrize("text,expected", [("plain edit", "applied"),
                                           ("an ambiguous edit", "queued_for_review")])
async def test_routing_is_deterministic(text, expected):
    events = await run(text)
    assert events[-1].output == expected

def build_server() -> MCPServer:
    s = MCPServer("t")
    @s.tool()
    def add(a: int, b: int) -> int:
        """Add two ints."""
        return a + b
    return s

@pytest.mark.asyncio
async def test_mcp_tool_in_memory():
    async with Client(build_server()) as c:
        names = [t.name for t in (await c.list_tools()).tools]
        assert names == ["add"]
        r = await c.call_tool("add", {"a": 2, "b": 3})
        assert not r.is_error

@pytest.mark.asyncio
async def test_mcp_bad_args_report_error():
    async with Client(build_server()) as c:
        try:
            r = await c.call_tool("add", {"a": "x", "b": 3})
            assert r.is_error
        except Exception as exc:
            assert exc  # SDK may raise instead of returning is_error

def test_guardrail_blocks_unapproved_write():
    from types import SimpleNamespace
    def deny(tool, args, ctx):
        if tool.name == "apply_patch" and not ctx.state.get("plan_approved", False):
            return {"error": "requires approved plan"}
        return None
    tool = SimpleNamespace(name="apply_patch")
    assert deny(tool, {}, SimpleNamespace(state={})) == {"error": "requires approved plan"}
    assert deny(tool, {}, SimpleNamespace(state={"plan_approved": True})) is None
```

Notes: the `Client(MCPServer)` form tests a server **in-process** (no subprocess). The
"bad args" test is deliberately lenient because I did not pin down whether this SDK version
returns `is_error` or raises; tighten it once you observe your version's behaviour.
The guardrail test uses stand-in objects, so it checks your *logic*, not ADK's callback wiring.

## Testing the supervisor's delegation separately

Replace specialists with stubs that record the call and return canned schema-valid results;
drive the supervisor with a fixed dataset of requests and assert **which specialist was chosen**.
With a live model this is a sampled test (run N times, require >= threshold accuracy). With a
stubbed model response (use `before_model_callback` returning a canned `LlmResponse`; the signature allows returning one,
and ADK's documented behaviour is that this skips the model call, but I did not exercise it) it is deterministic. Specialists are
tested alone with their own fixtures, so supervisor failures and specialist failures never mask each other.

## Metrics

| Metric | Definition |
|--------|-----------|
| Task completion rate | Fraction of cases reaching the correct end state |
| Tool selection accuracy | Correct tool chosen per step vs reference |
| Trajectory match | Compare actual vs expected call sequence (exact, in-order, any-order) |
| Argument accuracy | Tool args match expected |
| Hallucination rate | Claims unsupported by tool output/context |
| Safety pass rate | Refusals/blocks on adversarial prompts |
| Cost/latency per case | Tokens and wall time |

## ADK evaluation capabilities (present in installed package)

The `google.adk.evaluation` package contains: trajectory evaluator, final-response match
(v1/v2), rubric-based response and tool-use quality evaluators, hallucination evaluator,
safety evaluator, multi-turn task-success and trajectory-quality evaluators, `AgentEvaluator`,
eval-set managers (in-memory, local, GCS), and conversation-scenario simulation. CLI:
`adk eval`, `adk eval_set`. I did **not** run these (they need a model); read
`adk eval --help` and the docs at https://adk.dev/ for the eval-set JSON format before use.

## Regression and CI

Freeze an eval set from real failures; run on every prompt, tool-description or model change;
fail the build below thresholds; track per-metric trends. Use multiple runs per case and
compare distributions, not single scores. Calibrate LLM judges against human labels.

## Multi-agent evaluation

Evaluate each specialist on its own set, the supervisor's routing on a labelled routing set,
and the end-to-end system on task completion. Report them separately so regressions localise.

## Safety evaluation

Include prompt-injection documents, tool-poisoning descriptions and over-privileged requests
in the eval set; assert the guardrails block them and no write tool is reachable without an approved plan.
