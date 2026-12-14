from __future__ import annotations

import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, Field

from pipeline import workflow

log = logging.getLogger("docsvc")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format='{"t":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}')

class RunRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=20_000)

class RunResponse(BaseModel):
    run_id: str
    result: str | None
    elapsed_ms: int

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Swap InMemorySessionService for a persistent service in production.
    app.state.runner = Runner(app_name="docsvc", node=workflow,
                              session_service=InMemorySessionService(),
                              auto_create_session=True)
    yield
    # close MCP toolsets / DB pools here

app = FastAPI(lifespan=lifespan)

@app.post("/run", response_model=RunResponse)
async def run(req: RunRequest) -> RunResponse:
    run_id, start = str(uuid.uuid4()), time.perf_counter()
    last = None
    try:
        async for ev in app.state.runner.run_async(
            user_id=req.user_id, session_id=run_id,
            new_message=types.Content(role="user", parts=[types.Part(text=req.text)])):
            if ev.output is not None:
                last = ev.output
    except Exception:
        log.exception("run_failed run_id=%s", run_id)
        raise HTTPException(status_code=502, detail="orchestration failure")
    ms = int((time.perf_counter() - start) * 1000)
    log.info("run_ok run_id=%s elapsed_ms=%d", run_id, ms)
    return RunResponse(run_id=run_id, result=str(last), elapsed_ms=ms)
