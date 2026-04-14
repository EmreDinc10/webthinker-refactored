import logging
from typing import Optional, Tuple
from urllib.parse import urlparse

import aiohttp

from config import config

logger = logging.getLogger(__name__)


def parse_github_issue_url(url: str) -> Optional[Tuple[str, str, str]]:
    """Extract owner, repo, and issue number from a GitHub issue URL."""
    parsed = urlparse(url)
    if parsed.netloc not in {"github.com", "www.github.com"}:
        return None

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 4 or parts[2] != "issues":
        return None

    owner, repo, _, issue_number = parts[:4]
    if not issue_number.isdigit():
        return None

    return owner, repo, issue_number


async def fetch_github_issue_markdown(url: str, session: aiohttp.ClientSession) -> Optional[str]:
    """Fetch a GitHub issue and its comments via the GitHub API."""
    parsed = parse_github_issue_url(url)
    if not parsed:
        return None

    owner, repo, issue_number = parsed
    base_headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "WebThinker-Refactored",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    issue_api_url = f"https://api.github.com/repos/{owner}/{repo}/issues/{issue_number}"
    auth_failed = False
    issue = None
    headers_variants = []
    if config.GITHUB_PAT:
        authed_headers = dict(base_headers)
        authed_headers["Authorization"] = f"Bearer {config.GITHUB_PAT}"
        headers_variants.append(("authenticated", authed_headers))
    headers_variants.append(("unauthenticated", base_headers))

    for mode, headers in headers_variants:
        try:
            async with session.get(issue_api_url, headers=headers) as response:
                if response.status == 401 and mode == "authenticated":
                    auth_failed = True
                    logger.warning("GitHub PAT rejected for %s; retrying without auth", url)
                    continue
                response.raise_for_status()
                issue = await response.json()
                break
        except aiohttp.ClientResponseError as exc:
            logger.error("GitHub API issue fetch failed for %s with status %s", url, exc.status)
            return f"Error fetching GitHub issue via API: HTTP {exc.status}"
        except Exception as exc:
            logger.error("GitHub API issue fetch failed for %s: %s", url, exc)
            return f"Error fetching GitHub issue via API: {exc}"

    if issue is None:
        return "Error fetching GitHub issue via API: no successful response"

    body = issue.get("body") or ""
    lines = [
        f"# {issue.get('title', '').strip()}",
        "",
        f"- Issue URL: {issue.get('html_url', url)}",
        f"- State: {issue.get('state', 'unknown')}",
        f"- Created At: {issue.get('created_at', 'unknown')}",
        f"- Updated At: {issue.get('updated_at', 'unknown')}",
        f"- Author: {issue.get('user', {}).get('login', 'unknown')}",
        f"- API Auth Fallback Used: {'yes' if auth_failed else 'no'}",
        "",
        "## Description",
        body.strip() or "No description provided.",
    ]

    comments_url = issue.get("comments_url")
    comments_count = issue.get("comments", 0) or 0
    if comments_url and comments_count:
        comment_headers = dict(base_headers)
        if config.GITHUB_PAT and not auth_failed:
            comment_headers["Authorization"] = f"Bearer {config.GITHUB_PAT}"
        try:
            async with session.get(comments_url, headers=comment_headers) as response:
                response.raise_for_status()
                comments = await response.json()
        except Exception as exc:
            logger.warning("GitHub API comment fetch failed for %s: %s", url, exc)
            comments = []

        if comments:
            lines.extend(["", "## Comments"])
            for idx, comment in enumerate(comments, start=1):
                comment_body = (comment.get("body") or "").strip() or "No comment body provided."
                lines.extend([
                    "",
                    f"### Comment {idx}",
                    f"- Author: {comment.get('user', {}).get('login', 'unknown')}",
                    f"- Created At: {comment.get('created_at', 'unknown')}",
                    f"- URL: {comment.get('html_url', url)}",
                    "",
                    comment_body,
                ])

    return "\n".join(lines).strip()
