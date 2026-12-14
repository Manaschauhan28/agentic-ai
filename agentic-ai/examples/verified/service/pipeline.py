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
