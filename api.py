from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import asyncio
from src.agent.orchestrator import AgentOrchestrator
from config import config
import logging
import json

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s]: %(message)s")

app = FastAPI(title="WebThinker Agent API")

# Allow CORS since frontend runs on port 3000
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ResearchRequest(BaseModel):
    query: str
    max_search_turns: int | None = Field(
        default=None,
        ge=1,
        le=200,
        description="Web search budget; if omitted, config.MAX_SEARCH_TURNS is used.",
    )

@app.post("/api/research")
async def run_research(request: ResearchRequest):
    if not request.query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    effective_search_turns = (
        request.max_search_turns
        if request.max_search_turns is not None
        else config.MAX_SEARCH_TURNS
    )
    logging.info(
        "Research request: max_search_turns requested=%s effective=%s",
        request.max_search_turns,
        effective_search_turns,
    )

    async def generate_events():
        # First NDJSON line must be config_ack (Next.js proxy + Playwright ui.spec mock contract).
        yield json.dumps(
            {
                "type": "config_ack",
                "max_search_turns": effective_search_turns,
                "requested": request.max_search_turns,
            }
        ) + "\n"

        queue = asyncio.Queue()

        async def stream_callback(data):
            await queue.put(data)

        orchestrator = AgentOrchestrator()

        async def run_agent():
            try:
                run_kw = {"max_search_turns": effective_search_turns}
                final_article = await orchestrator.run(
                    request.query, stream_callback=stream_callback, **run_kw
                )
                await queue.put({"type": "done", "content": final_article})
            except Exception as e:
                logging.error(f"Error during research: {str(e)}")
                await queue.put({"type": "error", "content": str(e)})
        
        agent_task = asyncio.create_task(run_agent())
        
        while True:
            event = await queue.get()
            yield json.dumps(event) + "\n"
            if event["type"] in ["done", "error"]:
                break
    
    return StreamingResponse(generate_events(), media_type="application/x-ndjson")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
