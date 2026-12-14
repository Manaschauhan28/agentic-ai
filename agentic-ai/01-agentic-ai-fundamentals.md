# 01 - Fundamentals of Agentic AI

**Prerequisites:** Python basics. **Last verified:** 2026-12-11

**Learning objectives:** explain the agent loop precisely; know how a model "calls" a tool;
distinguish workflows from agents; identify where control, memory and guardrails live.

## 1. The stack, briefly

| Layer | Definition | Key point |
|-------|-----------|-----------|
| AI | Systems performing tasks that normally need human intelligence | Umbrella term; includes rules and classic ML |
| Generative AI | Models that produce new content (text, images, code) | Output is sampled, so it varies |
| LLM | A neural network trained to predict tokens, instruction-tuned to follow prompts | Stateless: it only sees what is in the request |
| AI agent | An LLM in a loop that can request actions and observe results | The loop is code you write or a framework provides |
| Agentic AI | Systems where the model chooses among actions to reach a goal | A spectrum, not a binary |

**Why it matters.** Most failures come from treating the LLM as a database or a program.
It is a probabilistic text transformer; everything else (state, tools, retries) is your code.

## 2. Traditional software vs LLM app vs workflow vs agent

| | Traditional | LLM app | AI workflow | Autonomous agent |
|---|---|---|---|---|
| Control flow | Code | Code | Code (LLM at some nodes) | Model decides next step |
| Path known in advance | Yes | Yes | Yes | No |
| Repeatability | High | Medium | Medium-high | Low |
| Cost/latency | Lowest | One call | Fixed N calls | Variable, unbounded without limits |
| Good for | Well-specified logic | Text transforms | Multi-step known process | Open-ended tasks |

## 3. Agent architecture

```mermaid
flowchart LR
    U[User / trigger] --> O[Orchestration code]
    O --> C[Context assembly]
    C --> M[LLM]
    M -->|text| R[Final response]
    M -->|tool call request| T[Tool executor]
    T --> V[Validation / guardrails]
    V -->|result| S[(State + history)]
    S --> C
```

**Execution flow.** Code assembles context (instructions, history, tool schemas) and calls
the model. The model returns either text (done) or a structured *request* to call a tool.
Your executor runs the function, validation/guardrails inspect the result, the result is
appended to history, and the loop calls the model again. The model never runs code itself.

## 4. The loop: Reason, Plan, Act, Observe, Evaluate

| Step | What happens | Who does it |
|------|--------------|-------------|
| Reason | Interpret goal and current context | LLM |
| Plan | Choose next action(s), possibly decomposing | LLM (or explicit planner) |
| Act | Emit a tool call | LLM emits, code executes |
| Observe | Tool output appended to context | Code |
| Evaluate | Decide: done, retry, change plan, escalate | LLM and/or code stop conditions |

**Production consideration.** Always enforce a hard maximum on iterations, wall-clock time
and spend in *code*. Never rely on the model deciding to stop.

**Common mistake.** No loop bound; an agent retries a failing tool indefinitely.

## 5. How an LLM decides to call a tool

1. You send the model: messages **plus tool declarations** (name, description, JSON-schema parameters).
2. The model generates tokens; when appropriate it emits a *function call part*
   (`name`, `args`) instead of prose. Selection is driven by the descriptions and schemas you gave.
3. Your code validates the args, executes the function, and captures the result (or error).
4. You append a *function response* message and call the model again.
5. The model now sees the result and either calls another tool or answers.

```python
# Pseudocode: provider-agnostic agent loop (PSEUDOCODE, not a library API)
async def run(goal: str, tools: dict[str, Callable], max_steps: int = 8) -> str:
    messages = [{"role": "user", "content": goal}]
    for _ in range(max_steps):
        reply = await llm(messages, tool_schemas=[schema(t) for t in tools.values()])
        if reply.tool_call is None:
            return reply.text
        name, args = reply.tool_call.name, reply.tool_call.args
        try:
            result = await tools[name](**validate(name, args))   # code decides what runs
        except Exception as exc:                                  # errors are observations
            result = {"error": str(exc)}
        messages += [reply.as_message(), {"role": "tool", "name": name, "content": result}]
    raise RuntimeError("step budget exhausted")
```

**Common mistakes.** Vague tool descriptions (the model picks wrong tools); returning huge
payloads (context pollution); swallowing errors so the model cannot adapt.

## 6. Context engineering vs prompt engineering

- **Prompt engineering:** wording of instructions.
- **Context engineering:** deciding *everything* in the window each turn: instructions, which
  tools are visible, retrieved facts, history, state summaries. See chapter 08.

Most reliability gains come from showing the model *less, more relevant* context.

## 7. Memory and state

| Kind | Lifetime | Example | ADK analogue |
|------|----------|---------|--------------|
| Working / short-term | One invocation or session | Conversation turns | Session events |
| State | Session / user / app | `{"doc_id": ...}` | `session.state`, `user:`/`app:` prefixes |
| Long-term | Across sessions | Learned user preferences | MemoryService |

## 8. Planning, reflection, autonomy

- **Task decomposition:** break goals into steps; explicit plans can be validated and logged.
- **Reflection/self-correction:** a second pass critiques output; helps on checkable criteria,
  adds cost, and can reinforce errors when the critic shares the generator's blind spots.
- **Autonomy is a dial.** Set it per operation: read-only actions autonomous; irreversible
  actions gated.

## 9. Skills vs Tools vs MCP servers

| | What it is | Where it runs | Loaded |
|---|-----------|---------------|--------|
| Tool | One callable with a schema | In your process | Statically or per toolset |
| Skill (ADK) | A folder of instructions/resources the agent can load on demand | Instructions in context | Dynamically (see ch.04) |
| MCP server | A separate process/service exposing tools, resources, prompts over a protocol | Out of process | At connect time |

## 10. Deterministic vs non-deterministic execution

Even at temperature 0, hosted models are not guaranteed bit-identical. Design for variance:
validate outputs, make tool calls idempotent, test with sampled evaluations (ch.10), and keep
the *decisions that must be right* in code.

## 11. Guardrails

Layered controls: input checks, tool allow-lists, argument validation, output schemas,
confirmation for risky tools, spend/step limits, audit logs. A prompt saying "never do X"
is **not** a guardrail; enforcement must be in code.
