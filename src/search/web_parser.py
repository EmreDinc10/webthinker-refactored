import logging
import time
from typing import List, Dict, Optional, Tuple
import string
import re
from urllib.parse import urljoin, urlparse

from requests.exceptions import Timeout
from bs4 import BeautifulSoup
import aiohttp
import asyncio
import chardet
from config import config
from src.search.github_api import fetch_github_issue_markdown, parse_github_issue_url

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
from readability import Document
import markdownify

logger = logging.getLogger(__name__)

ERROR_INDICATORS = [
    'limit exceeded',
    'error fetching',
    'account balance not enough',
    'invalid bearer token',
    'http error occurred',
    'error: connection error occurred',
    'error: request timed out',
    'unexpected error',
    'please turn on javascript',
    'enable javascript',
    'port=443',
    'please enable cookies',
]

def remove_punctuation(text: str) -> str:
    """Removes punctuation from plain text."""
    return text.translate(str.maketrans("", "", string.punctuation))

def calculate_f1(true_set: set, pred_set: set) -> float:
    """Calculates word-overlap F1 score between two sets of text tokens."""
    intersection = len(true_set.intersection(pred_set))
    if not intersection:
        return 0.0
    precision = intersection / float(len(pred_set))
    recall = intersection / float(len(true_set))
    return 2 * (precision * recall) / (precision + recall)

def extract_snippet_with_context(full_text: str, snippet: str, context_chars: int = 3000) -> Tuple[bool, str]:
    """Finds and extracts the paragraph containing the snippet from a large HTML body."""
    try:
        full_text = full_text[:100000]
        snippet_clean = remove_punctuation(snippet.lower())
        snippet_words = set(snippet_clean.split())

        best_sentence = None
        best_f1 = 0.2

        import nltk
        try:
            from nltk.tokenize import sent_tokenize
            sentences = sent_tokenize(full_text)
        except Exception:
            nltk.download('punkt')
            from nltk.tokenize import sent_tokenize
            sentences = sent_tokenize(full_text)

        for sentence in sentences:
            key_sentence = remove_punctuation(sentence.lower())
            sentence_words = set(key_sentence.split())
            f1 = calculate_f1(snippet_words, sentence_words)
            if f1 > best_f1:
                best_f1 = f1
                best_sentence = sentence

        if best_sentence:
            para_start = full_text.find(best_sentence)
            para_end = para_start + len(best_sentence)
            start_index = max(0, para_start - context_chars)
            end_index = min(len(full_text), para_end + context_chars)
            return True, full_text[start_index:end_index]
        
        # Fallback to the top of the text
        return False, full_text[:context_chars * 2]
    except Exception as e:
        logger.error(f"Failed to extract snippet context: {str(e)}")
        return False, f"Failed to extract context: {str(e)}"

class RateLimiter:
    """Async Semaphore equivalent to manage API request ratelimits."""
    def __init__(self, rate_limit: int, time_window: int = 60):
        self.rate_limit = rate_limit
        self.time_window = time_window
        self.tokens = rate_limit
        self.last_update = time.time()
        self.lock = asyncio.Lock()

    async def acquire(self):
        async with self.lock:
            while self.tokens <= 0:
                now = time.time()
                time_passed = now - self.last_update
                self.tokens = min(
                    self.rate_limit,
                    self.tokens + (time_passed * self.rate_limit / self.time_window)
                )
                self.last_update = now
                if self.tokens <= 0:
                    import random
                    await asyncio.sleep(random.randint(5, 30))
            self.tokens -= 1
            return True

jina_rate_limiter = RateLimiter(rate_limit=130)

async def handle_jina_extraction(url: str, session: aiohttp.ClientSession, keep_links: bool) -> str:
    """Uses Jina's API to fetch markdown representation of the webpage."""
    await jina_rate_limiter.acquire()
    jina_key = config.JINA_API_KEY
    headers = {
        'Authorization': f'Bearer {jina_key}',
        'X-Return-Format': 'markdown',
    }
    async with session.get(f'https://r.jina.ai/{url}', headers=headers) as response:
        text = await response.text()
        if not keep_links:
            # Remove raw URLs from the text
            text = re.sub(r"\(https?:.*?\)|\[https?:.*?\]", "", text)
        return text.replace('---', '-').replace('===', '=').replace('   ', ' ')

async def handle_native_html_extraction(url: str, session: aiohttp.ClientSession, keep_links: bool) -> str:
    """Fetches native HTML output using standard HTTP client and parses with BeautifulSoup."""
    async with session.get(url) as response:
        content_type = response.headers.get('content-type', '').lower()
        if 'charset' in content_type:
            charset = content_type.split('charset=')[-1]
            html = await response.text(encoding=charset)
        else:
            content = await response.read()
            detected = chardet.detect(content)
            encoding = detected['encoding'] if detected['encoding'] else 'utf-8'
            html = content.decode(encoding, errors='replace')
        
        # Check against common CAPTCHA / block indicators
        html_lower = html.lower()
        has_error = any(indicator in html_lower for indicator in ERROR_INDICATORS)
        is_too_short = len(html.split()) < 64

        if has_error or is_too_short:
            return f"Error extracting content natively: Server blocked or returned minimal content."
        
        soup = BeautifulSoup(html, 'html.parser')
        
        if keep_links:
            for element in soup.find_all(['script', 'style', 'meta', 'link']):
                element.decompose()
            text_parts = []
            for element in soup.body.descendants if soup.body else soup.descendants:
                if isinstance(element, str) and element.strip():
                    cleaned = ' '.join(element.strip().split())
                    if cleaned:
                        text_parts.append(cleaned)
                elif element.name == 'a' and element.get('href'):
                    href = element.get('href')
                    link_text = element.get_text(strip=True)
                    if href and link_text:
                        if href.startswith('/'):
                            base_url = '/'.join(url.split('/')[:3])
                            href = base_url + href
                        elif not href.startswith(('http://', 'https://')):
                            href = url.rstrip('/') + '/' + href
                        text_parts.append(f"[{link_text}]({href})")
            return ' '.join(' '.join(text_parts).split())
        else:
            return soup.get_text(separator=' ', strip=True)

async def handle_local_playwright_extraction(url: str, keep_links: bool) -> str:
    """Fetches and converts webpage to markdown using Playwright, Readability, and Markdownify locally."""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
                viewport={'width': 1920, 'height': 1080}
            )
            # Block media to save bandwidth/time
            await context.route("**/*", lambda route: route.abort() if route.request.resource_type in ["image", "media", "font"] else route.continue_())
            page = await context.new_page()
            
            # Wait until network idle avoids anti-bot locks
            await page.goto(url, wait_until="networkidle", timeout=20000)
            await page.wait_for_timeout(1500)
            
            html_content = await page.content()
            await browser.close()
            
            # Check against simple blocks
            html_lower = html_content.lower()
            if any(indicator in html_lower for indicator in ERROR_INDICATORS):
                return "Error extracting content natively: Server blocked or returned minimal content."

            # Fast content extraction using Readability
            doc = Document(html_content)
            clean_html = doc.summary()
            
            # Convert the clean HTML into Markdown
            strip_links = [] if keep_links else ['a']
            markdown_text = markdownify.markdownify(clean_html, heading_style="ATX", strip=strip_links)
            
            return markdown_text.strip()
            
    except PlaywrightTimeoutError:
        logger.error(f"Playwright timeout fetching {url}")
        return f"Error fetching {url}: Request timed out."
    except Exception as e:
        logger.error(f"Playwright error extracting {url}: {str(e)}")
        return f"Error extracting content natively: {str(e)}"

async def extract_text_from_url_async(
    url: str, 
    session: aiohttp.ClientSession, 
    use_jina: bool = False, 
    snippet: Optional[str] = None, 
    keep_links: bool = False
) -> str:
    """Async router for fetching webpage text utilizing either Playwright or Jina methodologies."""
    try:
        if parse_github_issue_url(url):
            github_text = await fetch_github_issue_markdown(url, session)
            if github_text and not github_text.startswith("Error fetching GitHub issue via API"):
                text = github_text
            else:
                text = github_text or ""
        elif use_jina and config.JINA_API_KEY:
            text = await handle_jina_extraction(url, session, keep_links)
        else:
            text = await handle_local_playwright_extraction(url, keep_links)
            
        if snippet:
            success, context = extract_snippet_with_context(text, snippet)
            return context if success else text
        return text[:50000]

    except Exception as e:
        logger.error(f"Failed to fetch url ({url}): {str(e)}")
        return f"Error fetching {url}: {str(e)}"
