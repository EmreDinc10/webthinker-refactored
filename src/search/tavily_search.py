import aiohttp
import asyncio
import logging
from typing import Dict, Any, List
from config import config

logger = logging.getLogger(__name__)

async def tavily_search_async(query: str, timeout: int = 20, max_results: int = 10) -> dict:
    """
    Perform an asynchronous search using the Tavily API.
    """
    if not config.TAVILY_API_KEY:
        logger.warning("Tavily API key not found. Returning empty results.")
        return {}

    url = "https://api.tavily.com/search"
    headers = {
        "Content-Type": "application/json"
    }
    payload = {
        "api_key": config.TAVILY_API_KEY,
        "query": query,
        "search_depth": "advanced",
        "include_answer": False,
        "include_images": False,
        "include_raw_content": False,
        "max_results": max_results
    }

    max_retries = 3
    client_timeout = aiohttp.ClientTimeout(total=timeout)

    for retry_count in range(max_retries):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=payload, timeout=client_timeout) as response:
                    response.raise_for_status()
                    return await response.json()
        except asyncio.TimeoutError:
            logger.warning(f"Tavily search timeout for query: '{query}'. Retry {retry_count + 1}/{max_retries}")
        except aiohttp.ClientError as e:
            logger.error(f"Tavily search network error for query: '{query}': {e}. Retry {retry_count + 1}/{max_retries}")
        except Exception as e:
            logger.error(f"Unexpected error in Tavily search for query: '{query}': {e}. Retry {retry_count + 1}/{max_retries}")
        
        if retry_count < max_retries - 1:
            await asyncio.sleep(1)

    return {}

def extract_relevant_info_tavily(search_results: dict) -> list:
    """
    Extract relevant information from Tavily search results.
    Normalizes to the same format as Serper results.
    """
    results = search_results.get("results", [])
    extracted_info = []

    for item in results:
        url = item.get("url", "")
        
        title = item.get("title", "")
        snippet = item.get("content", "")
        
        from urllib.parse import urlparse
        try:
            parsed_url = urlparse(url)
            site_name = parsed_url.netloc
        except Exception:
            site_name = ""

        extracted_info.append({
            "title": title,
            "url": url,
            "site_name": site_name,
            "date": "", # Tavily doesn't always provide a distinct date in standard search
            "snippet": snippet,
            "context": ""
        })

    return extracted_info
