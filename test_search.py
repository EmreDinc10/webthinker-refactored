import asyncio
import logging
from src.agent.orchestrator import AgentOrchestrator

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

async def main():
    print("Initializing AgentOrchestrator...")
    # Using default models
    orchestrator = AgentOrchestrator(main_model="gpt-4o", aux_model="gpt-4o-mini")
    
    # Example detailed search task
    question = (
        "What are the strongest peer-reviewed or official-source findings on whether "
        "large language models meaningfully improve real-world software defect rates, as of 2024–2026?"
    )
    
    print(f"\n--- Starting search task ---\nQuestion: {question}\n")
    
    try:
        result = await orchestrator.run(question)
        print("\n--- Final Result ---")
        print(result)
    except Exception as e:
        print(f"Error during execution: {e}")

if __name__ == "__main__":
    asyncio.run(main())
