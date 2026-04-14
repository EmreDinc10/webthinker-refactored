import logging
import json
import asyncio
import aiohttp
from urllib.parse import urlparse
from config import config

logger = logging.getLogger(__name__)

def extract_relevant_info_serper(search_results: dict) -> list:
    """
    Parses Google Serper API response and extracts relevant information.
    
    Args:
        search_results: JSON payload directly returned from Serper API.
        
    Returns:
        List of formatted dictionaries representing search hits.
    """
    useful_info = []
    if 'organic' in search_results:
        for i, result in enumerate(search_results['organic']):
            site_name = ''
            url = result.get('link', '')
            
            try:
                site_name = urlparse(url).netloc
            except Exception as e:
                logger.debug(f"Could not extract netloc from URL: {str(e)}")

            info = {
                'id': i + 1,
                'title': result.get('title', ''),
                'url': result.get('link', ''),
                'site_name': site_name, 
                'date': result.get('date', ''),
                'snippet': result.get('snippet', ''),
                'context': ''  # Reserved field to be filled after scraping
            }
            useful_info.append(info)
    return useful_info

async def google_serper_search_async(query: str, timeout: int = 20) -> dict:
    """
    Performs an asynchronous search using the Google Serper API.

    Args:
        query: Search query string.
        timeout: Request timeout in seconds.

    Returns:
        Dictionary of search results or an empty dictionary on failure.
    """
    api_key = config.SERPER_API_KEY
    if not api_key:
        logger.error("SERPER_API_KEY is not set.")
        return {}

    url = "https://google.serper.dev/search"
    payload_dict = {"q": query}
    payload = json.dumps(payload_dict)
    headers = {
        'X-API-KEY': api_key,
        'Content-Type': 'application/json'
    }
    
    max_retries = 3
    client_timeout = aiohttp.ClientTimeout(total=timeout)

    for retry_count in range(max_retries):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, data=payload, timeout=client_timeout) as response:
                    response.raise_for_status() 
                    return await response.json()
        except asyncio.TimeoutError:
            logger.warning(f"Google Serper timeout ({timeout}s) for query: '{query}'. Retrying {retry_count+1}/{max_retries}")
        except aiohttp.ClientError as e:
            logger.warning(f"Google Serper Client Error: {e}. Retrying {retry_count+1}/{max_retries}")
        
        await asyncio.sleep(1)

    logger.error(f"Google Serper failed completely after {max_retries} attempts.")
    return {}
