"""
Pipeline helpers: configure dual-target logging (file + stdout), optional PID file,
and thin wrappers around AgentOrchestrator.run with explicit search budgets.

Matches the pattern described for agentic_rag pipelines: logs flow to both a file
handler and StreamHandler so nohup/tee captures the same records as on-disk logs.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

from src.agent.orchestrator import AgentOrchestrator


def configure_pipeline_logging(log_path: str, level: int = logging.INFO) -> None:
    """Reset root handlers and attach FileHandler + StreamHandler with a shared format."""
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.addHandler(sh)


def write_pid_file(pid_path: str | None) -> None:
    if not pid_path:
        return
    p = Path(pid_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(os.getpid()), encoding="utf-8")


async def run_verified_sources_research(
    question: str,
    *,
    main_model: str,
    aux_model: str,
    max_search_turns: int = 3,
    log_file: str | None = None,
    pid_file: str | None = None,
) -> str:
    """
    Verified-sources / gather-only run: CONTEXT_ONLY_MODE behavior (search+click traces),
    bounded by max_search_turns for search actions.
    """
    if log_file:
        configure_pipeline_logging(log_file)
    write_pid_file(pid_file)

    orchestrator = AgentOrchestrator(main_model=main_model, aux_model=aux_model)
    orchestrator.context_only_mode = True
    return await orchestrator.run(question, max_search_turns=max_search_turns)


async def run_search_agent(
    question: str,
    *,
    main_model: str,
    aux_model: str,
    max_search_turns: int | None = None,
    log_file: str | None = None,
    pid_file: str | None = None,
) -> str:
    """
    Full WebThinker loop (report + tools) unless CONTEXT_ONLY_MODE is set true in env/config.
    """
    if log_file:
        configure_pipeline_logging(log_file)
    write_pid_file(pid_file)

    orchestrator = AgentOrchestrator(main_model=main_model, aux_model=aux_model)
    if max_search_turns is not None:
        return await orchestrator.run(question, max_search_turns=max_search_turns)
    return await orchestrator.run(question)
