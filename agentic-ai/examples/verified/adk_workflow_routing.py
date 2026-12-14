import asyncio
from google.adk import Workflow, Runner, Event
from google.adk.sessions import InMemorySessionService
from google.genai import types

def extract(node_input: types.Content) -> dict:
    text = node_input.parts[0].text
    return {"text": text.upper()}

def classify(node_input: dict) -> Event:
    route = "long" if len(node_input["text"]) > 5 else "short"
    return Event(output=node_input["text"], route=route)

def handle_long(node_input: str) -> str:
    return f"LONG path got {node_input}"

def handle_short(node_input: str) -> str:
    return f"SHORT path got {node_input}"

wf = Workflow(
    name="demo",
    edges=[
        ("START", extract, classify),
        (classify, {"long": handle_long, "short": handle_short}),
    ],
)

async def main():
    svc = InMemorySessionService()
    runner = Runner(app_name="demo_app", node=wf, session_service=svc, auto_create_session=True)
    for msg in ["hi", "hello world"]:
        async for ev in runner.run_async(
            user_id="u1", session_id=f"s-{msg[:2]}",
            new_message=types.Content(role="user", parts=[types.Part(text=msg)]),
        ):
            print(ev.author, ev.output)
asyncio.run(main())
