import argparse
import asyncio
import csv
import json
import logging
import os
from pathlib import Path

import aiohttp

from src.agent.orchestrator import AgentOrchestrator
from src.llm.client import LLMClient
from src.prompts.classification import generate_classification_prompts
from src.search.github_api import parse_github_issue_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s]: %(message)s")
logger = logging.getLogger(__name__)


async def fetch_issue_json(issue_url: str, github_pat: str | None) -> dict:
    parsed = parse_github_issue_url(issue_url)
    if not parsed:
        raise ValueError(f"Unsupported issue URL: {issue_url}")

    owner, repo, issue_number = parsed
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "WebThinker-Refactored",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if github_pat:
        headers["Authorization"] = f"Bearer {github_pat}"

    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{issue_number}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as response:
            if response.status == 401:
                raise RuntimeError("GitHub API rejected GITHUB_PAT with HTTP 401.")
            response.raise_for_status()
            return await response.json()


def load_issue_url_from_csv(csv_path: str, issue_number: str) -> str:
    with Path(csv_path).open() as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row.get("number") == issue_number:
                return row["url"]
    raise ValueError(f"Issue {issue_number} not found in {csv_path}")


async def main():
    parser = argparse.ArgumentParser(description="Run WebThinker-backed invalid issue classification.")
    parser.add_argument("--issue-url", type=str, help="Full GitHub issue URL to classify.")
    parser.add_argument("--issue-number", type=str, help="Issue number to look up from a CSV dataset.")
    parser.add_argument(
        "--csv-path",
        type=str,
        default="",
        help="CSV file containing issue numbers and URLs (optional if --issue-url is provided).",
    )
    parser.add_argument(
        "--cache-file",
        type=str,
        default="classification_cache.json",
        help="Path to save incremental results.",
    )
    parser.add_argument(
        "--research-model",
        type=str,
        default="Qwen/Qwen2.5-7B-Instruct-Turbo",
        help="Model used by WebThinker for research.",
    )
    parser.add_argument(
        "--aux-model",
        type=str,
        default="meta-llama/Llama-3.3-70B-Instruct-Turbo",
        help="Auxiliary model used by WebThinker.",
    )
    parser.add_argument(
        "--classification-model",
        type=str,
        default="Qwen/Qwen2.5-7B-Instruct-Turbo",
        help="Model used for final classification JSON.",
    )
    parser.add_argument(
        "--max-search-turns",
        type=int,
        default=int(os.environ.get("ISSUE_RESEARCH_MAX_SEARCH_TURNS", "12")),
        help="Hard cap on web search actions for the research agent (per issue).",
    )
    parser.add_argument(
        "--full-report",
        action="store_true",
        help="If set, build a full markdown article. Default is verified-sources: search/click traces only for the classifier.",
    )
    args = parser.parse_args()

    if not args.issue_url and not args.issue_number:
        raise ValueError("Provide either --issue-url or --issue-number.")

    issue_url = args.issue_url or load_issue_url_from_csv(args.csv_path, args.issue_number)

    cache_path = Path(args.cache_file)
    cache = {}
    if cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as f:
            cache = json.load(f)
    
    if issue_url in cache:
        logger.info("Found cached result for %s", issue_url)
        print(json.dumps(cache[issue_url], indent=2, ensure_ascii=False))
        return

    from config import config

    issue = await fetch_issue_json(issue_url, config.GITHUB_PAT)
    title = issue.get("title", "").strip()
    body = (issue.get("body") or "").strip()
    created_at = (issue.get("created_at") or "")[:10]

    research_query = f"""Investigate the following GitHub issue and provide a comprehensive analysis of its root cause, related reports, and potential solutions.

Issue URL: {issue_url}
Issue title: {title}
Issue body:
{body}

Find historical reports, community discussions, or official context that help determine the nature of this issue.
Focus on:
- Similar reports from other users
- Known workarounds or fixes
- External System & Dependency Issues
- Whether it is an intended behavior or a genuine bug

Return evidence that is useful for understanding the issue and potential guidance.
"""

    logger.info("Running WebThinker research for issue %s", issue_url)
    orchestrator = AgentOrchestrator(main_model=args.research_model, aux_model=args.aux_model)
    if not args.full_report:
        orchestrator.context_only_mode = True
    webthinker_context = await orchestrator.run(research_query, max_search_turns=args.max_search_turns)

    logger.info("Running classification model using WebThinker context")
    system_prompt, user_prompt = generate_classification_prompts(title, body, webthinker_context or "No WebThinker context available.")
    client = LLMClient()
    json_mode = {"type": "json_object"} if config.DEFAULT_PROVIDER in ("openai", "openrouter") else None
    classification_text = await client.generate_completion(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        model=args.classification_model,
        temperature=0.2,
        max_tokens=config.CLASSIFICATION_MAX_TOKENS,
        response_format=json_mode,
    )

    if not classification_text:
        classification_json = {
            "classification": "Failed Parse",
            "reasoning": "Empty classification response from model.",
            "no_code_fix": "",
        }
    else:
        try:
            classification_json = json.loads(classification_text)
        except json.JSONDecodeError:
            classification_json = {
                "classification": "Failed Parse",
                "reasoning": classification_text,
                "no_code_fix": "",
            }

    output = {
        "issue_url": issue_url,
        "issue_title": title,
        "issue_created_at": created_at,
        "webthinker_context": webthinker_context,
        "search_audit": orchestrator.search_audit,
        "classification_result": classification_json,
    }
    
    cache[issue_url] = output
    with cache_path.open("w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)
        
    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
