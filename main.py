import asyncio
import argparse
import logging
from config import config
from src.agent.orchestrator import AgentOrchestrator

from search_agent_runner import configure_pipeline_logging

async def async_main():
    parser = argparse.ArgumentParser(description="Run the Refactored WebThinker CLI.")
    parser.add_argument(
        "--query", 
        type=str, 
        required=True, 
        help="The single overarching question or topic you want the Deep Research agent to investigate."
    )
    
    parser.add_argument(
        "--main_model",
        type=str,
        default=None,
        help=(
            "Main model (OpenRouter slug when DEFAULT_PROVIDER=openrouter). "
            f"Omit to use DEFAULT_MAIN_MODEL from env (currently {config.DEFAULT_MAIN_MODEL!r})."
        ),
    )

    parser.add_argument(
        "--aux_model",
        type=str,
        default=None,
        help=(
            "Auxiliary model for planning, intent, and drafting. "
            f"Omit to use DEFAULT_AUX_MODEL from env (currently {config.DEFAULT_AUX_MODEL!r})."
        ),
    )
    parser.add_argument(
        "--log-file",
        type=str,
        default="",
        help="If set, configure logging to this path plus stdout (same format as search_agent_runner).",
    )
    parser.add_argument(
        "--max-search-turns",
        type=int,
        default=None,
        help="Optional override for the web search budget (see MAX_SEARCH_TURNS in config).",
    )

    args = parser.parse_args()

    if args.log_file:
        configure_pipeline_logging(args.log_file)
    else:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s]: %(message)s")

    orchestrator = AgentOrchestrator(main_model=args.main_model, aux_model=args.aux_model)
    
    print(f"\n--- Starting WebThinker (Refactored) ---\n")
    print(f"Goal: {args.query}\n")
    
    run_kw = {}
    if args.max_search_turns is not None:
        run_kw["max_search_turns"] = args.max_search_turns
    final_article = await orchestrator.run(args.query, **run_kw)

    print("\n\n=== FINAL RESEARCH REPORT ===\n")
    print(final_article)

def cli_main() -> None:
    """Console entry point for `webthinker` (see pyproject.toml)."""
    asyncio.run(async_main())


if __name__ == "__main__":
    cli_main()
