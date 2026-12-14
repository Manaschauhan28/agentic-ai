import pytest
from propose_dispose import handle, APPLIED

class Stub:
    def __init__(self, raw): self.raw = raw
    async def propose(self, change_text): return self.raw

GOOD = {"change_id": "c1", "confidence": 0.95,
        "operations": [{"op": "replace_text", "xml_id": "sec-1", "text": "new"}]}

@pytest.mark.asyncio
async def test_valid_plan_applies_once():
    APPLIED.clear()
    xml = {"sec-1": "old"}
    r, xml2 = await handle(Stub(GOOD), "chg", xml)
    assert r["status"] == "applied" and xml2["sec-1"] == "new"
    r2, xml3 = await handle(Stub(GOOD), "chg", xml2)      # replay is a no-op
    assert xml3 == xml2

@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [
    {**GOOD, "confidence": 0.3},
    {**GOOD, "operations": [{"op": "replace_text", "xml_id": "sec-999", "text": "x"}]},
    {**GOOD, "operations": [{"op": "drop_table", "xml_id": "sec-1"}]},
    {"garbage": True},
])
async def test_bad_proposals_never_touch_xml(raw):
    xml = {"sec-1": "old"}
    r, out = await handle(Stub(raw), "chg", xml)
    assert r["status"] == "needs_review" and out == xml
