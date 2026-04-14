from __future__ import annotations

import os
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent
os.chdir(REPO_ROOT)

from dotenv import load_dotenv

load_dotenv(REPO_ROOT / ".env")

from mcp.server.fastmcp import FastMCP

from config import config
from src.agent.orchestrator import AgentOrchestrator

mcp = FastMCP("webthinker")


@mcp.tool()
async def webthinker_research(
    query: str,
    main_model: str = config.DEFAULT_MAIN_MODEL,
    aux_model: str = config.DEFAULT_AUX_MODEL,
    max_search_turns: int | None = None,
) -> str:
    """
    Run the local WebThinker refactor and return a final research report.

    Use this for deeper web research tasks where you want WebThinker's
    search, click, synthesis, and report-writing loop.
    """

    orchestrator = AgentOrchestrator(
        main_model=main_model,
        aux_model=aux_model,
    )
    if max_search_turns is not None:
        return await orchestrator.run(query, max_search_turns=max_search_turns)
    return await orchestrator.run(query)


if __name__ == "__main__":
    mcp.run()
