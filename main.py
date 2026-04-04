import asyncio
import argparse
import logging
from src.agent.orchestrator import AgentOrchestrator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s]: %(message)s")

async def main():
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
        default="Qwen/QwQ-32B-Preview",
        help="Specifies the Large Reasoning Model for thinking and acting."
    )

    parser.add_argument(
        "--aux_model",
        type=str,
        default="meta-llama/Llama-3-70b-chat-hf",
        help="Specifies the auxiliary model used for extracting HTML and inferring intent."
    )

    args = parser.parse_args()

    orchestrator = AgentOrchestrator(main_model=args.main_model, aux_model=args.aux_model)
    
    print(f"\n--- Starting WebThinker (Refactored) ---\n")
    print(f"Goal: {args.query}\n")
    
    final_article = await orchestrator.run(args.query)

    print("\n\n=== FINAL RESEARCH REPORT ===\n")
    print(final_article)

if __name__ == "__main__":
    asyncio.run(main())
