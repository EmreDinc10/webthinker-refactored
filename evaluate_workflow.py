import asyncio
import logging
from src.agent.orchestrator import AgentOrchestrator
from src.llm.client import LLMClient

# Setup basic logging to see progression without overwhelming the output
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
# Silence httpx/asyncio debug logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.WARNING)

SCENARIOS = [
    "Analyze the economic and environmental impacts of transitioning from internal combustion engine vehicles to electric vehicles (EVs) by 2035, focusing on battery material supply chains.",
]

class JudgeAgent:
    def __init__(self, model="meta-llama/Llama-3.3-70B-Instruct-Turbo"):
        # The judge gets its own discrete client instance 
        self.client = LLMClient()
        self.model = model

    async def evaluate(self, question: str, article: str) -> str:
        prompt = f"""You are an independent, rigorous academic evaluator assessing an AI-generated research report.
        
Original Research Question: 
{question}

Generated Article:
{article}

Please evaluate the article based on the following criteria:
1. Comprehensiveness & Depth: Does it completely and thoroughly answer the prompt?
2. Structure & Clarity: Is it logically organized, well-formatted, and easy to read?
3. Factual Alignment: Does it present scientifically accurate mechanisms and up-to-date findings?

Provide a concise, harsh but fair review for each criterion. 
Finally, give an overall score out of 10.
"""
        messages = [
            {"role": "system", "content": "You are a strict, objective, and highly knowledgeable academic peer-reviewer."},
            {"role": "user", "content": prompt}
        ]
        
        logging.info("Judge is evaluating the article...")
        response = await self.client.generate_completion(messages=messages, model=self.model, max_tokens=1500)
        return response

async def main():
    # Initialize the orchestrator for generating the report
    # Switching models over to the main 70B Turbo which exists right now as a serverless model on Together.
    orchestrator = AgentOrchestrator(
        main_model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
        aux_model="meta-llama/Llama-3.3-70B-Instruct-Turbo"
    )
    orchestrator.main_client = LLMClient(provider="together")
    orchestrator.aux_client = LLMClient(provider="together")
    
    judge = JudgeAgent(model="meta-llama/Llama-3.3-70B-Instruct-Turbo")
    judge.client = LLMClient(provider="together")

    for i, question in enumerate(SCENARIOS):
        print(f"\n==================================================")
        print(f"Running Scenario {i+2}: {question}")
        print(f"==================================================\n")
        
        # Reset orchestrator internal state for each scenario
        orchestrator.history = []
        orchestrator.article = ""
        orchestrator.search_audit = []
        orchestrator.seen_query_keys = set()
        
        # 1. Run the WebThinker agent
        # We can implement a simple caching mechanism here if needed, 
        # but for now we just run the orchestrator.
        final_article = await orchestrator.run(question)
        
        print(f"\n==================================================")
        print(f"Research Completed! Article length: {len(final_article)} characters.")
        print(f"Passing to Judge Agent for independent evaluation...")
        print(f"==================================================\n")
        
        # 2. Evaluate with the Judge
        if not final_article.strip():
            evaluation = "FAILED: The agent produced an empty article or crashed."
        else:
            evaluation = await judge.evaluate(question, final_article)
            
        print(f"\n==================================================")
        print(f"JUDGE EVALUATION RESULTS:")
        print(f"==================================================")
        print(evaluation)
        
        # Save to file for user to review
        filename = f"evaluation_scenario_{i+2}.md"
        with open(filename, "w") as f:
            f.write(f"# Research Question\n{question}\n\n")
            f.write(f"# Judge Evaluation\n{evaluation}\n\n")
            f.write(f"# Generated Article\n{final_article}\n")
        print(f"\nSaved full output to {filename}")

if __name__ == "__main__":
    asyncio.run(main())
