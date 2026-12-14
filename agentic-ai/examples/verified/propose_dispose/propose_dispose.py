"""LLM proposes; deterministic code disposes. The proposer is a stub here; swap in an agent."""
from __future__ import annotations
import hashlib, json
from typing import Literal, Protocol
from pydantic import BaseModel, Field, ValidationError

class Operation(BaseModel):
    op: Literal["replace_text", "insert_after", "delete"]
    xml_id: str = Field(pattern=r"^sec-\d+$")
    text: str | None = Field(default=None, max_length=2000)

class Plan(BaseModel):
    change_id: str
    operations: list[Operation] = Field(min_length=1, max_length=20)
    confidence: float = Field(ge=0, le=1)

class Proposer(Protocol):
    async def propose(self, change_text: str) -> dict: ...

CONFIDENCE_THRESHOLD = 0.8
KNOWN_IDS = {"sec-1", "sec-2", "sec-12"}

def plan_hash(plan: Plan) -> str:
    return hashlib.sha256(json.dumps(plan.model_dump(), sort_keys=True).encode()).hexdigest()

def validate(raw: dict) -> tuple[Plan | None, str]:
    try:
        plan = Plan.model_validate(raw)
    except ValidationError as e:
        return None, f"schema: {e.error_count()} error(s)"
    unknown = [o.xml_id for o in plan.operations if o.xml_id not in KNOWN_IDS]
    if unknown:
        return None, f"unknown ids: {unknown}"
    if plan.confidence < CONFIDENCE_THRESHOLD:
        return None, "low confidence -> human review"
    return plan, "ok"

APPLIED: set[str] = set()   # idempotency ledger (use a DB in production)

def apply_plan(plan: Plan, xml: dict[str, str]) -> dict[str, str]:
    key = plan_hash(plan)
    if key in APPLIED:
        return xml                       # idempotent no-op
    out = dict(xml)
    for o in plan.operations:
        if o.op == "replace_text":
            out[o.xml_id] = o.text or ""
        elif o.op == "delete":
            out.pop(o.xml_id, None)
    APPLIED.add(key)
    return out

async def handle(proposer: Proposer, change_text: str, xml: dict[str, str]):
    raw = await proposer.propose(change_text)
    plan, why = validate(raw)
    if plan is None:
        return {"status": "needs_review", "reason": why}, xml
    return {"status": "applied", "plan_hash": plan_hash(plan)}, apply_plan(plan, xml)
