"""
Run the research agent on several diverse queries (CLI batch).

Optional env:
  BATCH_MAX_TURNS — cap agent loop turns per question (default: from config.MAX_SEARCH_TURNS)
"""
import asyncio
import logging
import os
from src.agent.orchestrator import AgentOrchestrator

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


async def run_test(orchestrator, question, index):
    banner = f"\n{'=' * 60}\n--- Theme run {index} ---\nQuestion: {question}\n{'=' * 60}\n"
    print(banner, flush=True)
    logging.info(banner.strip())

    try:
        result = await orchestrator.run(question)
        print(f"\n--- Final result (theme {index}) ---\n")
        print(result[:12000] if len(result) > 12000 else result)
        if len(result) > 12000:
            print(f"\n... [truncated output, total length {len(result)} chars]")
        return result
    except Exception as e:
        print(f"Error during theme {index}: {e}")
        return str(e)


async def main():
    # Grounded in a quick April 2026 landscape scan (tech, macro, geopolitics, society, climate).
    questions = [
        (
            "Technology / AI: As of April 2026, what are the main narratives around AI data-center "
            "power demand, chip supply, and cybersecurity—especially any major firm announcements on "
            "energy sourcing (renewables, grid deals, or nuclear)?"
        ),
        (
            "Economy / markets: Summarize widely cited 2026 macro themes—US growth vs China, "
            "central-bank easing, debt/fiscal pressure, and trade or industrial policy (tariffs, "
            "friend-shoring)—using recent analyst or think-tank outlooks."
        ),
        (
            "Geopolitics / energy: How are Middle East tensions and European gas or power security "
            "being framed in reputable reporting in early 2026, including any effects on oil/gas prices?"
        ),
        (
            "Society / health: What 2026 policy or expert debates stand out on youth well-being, "
            "social media or AI use, and platform or school safeguards?"
        ),
        (
            "Climate / infrastructure: What clean-tech, grid, or data-center sustainability themes "
            "are prominent in 2026 international or corporate discourse?"
        ),
    ]

    print("Initializing AgentOrchestrator...")
    orchestrator = AgentOrchestrator(main_model="gpt-4o", aux_model="gpt-4o-mini")
    cap = os.environ.get("BATCH_MAX_TURNS")
    if cap and cap.isdigit():
        orchestrator.max_search_turns = int(cap)
        print(f"BATCH_MAX_TURNS={orchestrator.max_search_turns} (capped for this run)\n")

    for i, q in enumerate(questions, 1):
        await run_test(orchestrator, q, i)
        orchestrator.history = []
        orchestrator.search_audit = []
        orchestrator.seen_query_keys = set()
        orchestrator.article = ""


if __name__ == "__main__":
    asyncio.run(main())
