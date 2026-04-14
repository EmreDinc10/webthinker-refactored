import logging
import re
import asyncio
import inspect
import aiohttp
import json
from src.llm.client import LLMClient
from src.search.serper import google_serper_search_async, extract_relevant_info_serper
from src.search.tavily_search import tavily_search_async, extract_relevant_info_tavily
from src.search.web_parser import extract_text_from_url_async
from src.prompts.instructions import *
from src.agent.tools import TOOLS_WEB_RESEARCH_FULL, TOOLS_WEB_RESEARCH_VERIFIED

logger = logging.getLogger(__name__)

LOW_SIGNAL_DOMAIN_PATTERNS = [
    "instagram.com",
    "youtube.com/c/",
    "youtube.com/@",
    "youtube.com/channel/",
    "tiktok.com",
    "pinterest.com",
]

class AgentOrchestrator:
    def __init__(self, main_model=None, aux_model=None):
        from config import config
        provider = config.DEFAULT_PROVIDER
        self.main_client = LLMClient(provider=provider) 
        self.aux_client = LLMClient(provider=provider)
        self.main_model = main_model if main_model is not None else config.DEFAULT_MAIN_MODEL
        self.aux_model = aux_model if aux_model is not None else config.DEFAULT_AUX_MODEL
        self.max_search_turns = config.MAX_SEARCH_TURNS
        self.max_agent_turns = config.MAX_AGENT_TURNS
        self.main_max_tokens = config.MAIN_MAX_TOKENS
        self.main_tool_max_tokens = config.MAIN_TOOL_MAX_TOKENS
        self.planner_max_tokens = config.PLANNER_MAX_TOKENS
        self.aux_max_tokens = config.AUX_MAX_TOKENS
        self.write_max_tokens = config.WRITE_MAX_TOKENS
        self.context_only_mode = config.CONTEXT_ONLY_MODE
        self.history = []
        self.article = ""
        self.search_audit = []
        self.seen_query_keys = set()
        self._search_turns = 0
        self._effective_search_budget = self.max_search_turns
        self._forced_search_cap_notice = False
        self._run_finished = False

    def _serialize_assistant_message(self, msg) -> dict:
        d: dict = {"role": "assistant", "content": getattr(msg, "content", None) or None}
        tcalls = getattr(msg, "tool_calls", None)
        if tcalls:
            d["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": getattr(tc, "type", None) or "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments or "{}",
                    },
                }
                for tc in tcalls
            ]
        return d

    def extract_between(self, text: str, begin_token: str, end_token: str) -> str:
        """Helper to extract text between special formatting tokens."""
        start_idx = text.find(begin_token)
        if start_idx == -1:
            return ""
        start_idx += len(begin_token)
        end_idx = text.find(end_token, start_idx)
        if end_idx == -1:
            return ""
        return text[start_idx:end_idx].strip()

    def extract_markdown_content(self, text: str) -> str:
        """Extract content between ```markdown and ``` tags."""
        pattern = r"```markdown\n(.*?)\n```"
        match = re.search(pattern, text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return text.strip()

    def normalize_query_key(self, query: str) -> str:
        lowered = query.lower()
        lowered = re.sub(r"\bsite:[^\s]+\b", "", lowered)
        lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
        lowered = re.sub(r"\s+", " ", lowered).strip()
        return lowered

    def sanitize_search_query(self, query: str) -> str:
        """Remove leaked tool tokens and accidental narrative from a search query."""
        cleaned = query.strip()

        # Strip any leaked tool tokens.
        cleaned = re.sub(r"<\|[^>]+\|>", " ", cleaned)

        # Drop accidental embedded result/narrative sections.
        stop_markers = [
            "Based on these results",
            "Final Information",
            "Sources Searched",
            "Synthesized Info",
            "Search Evaluator",
            "I understand that",
        ]
        for marker in stop_markers:
            idx = cleaned.find(marker)
            if idx != -1:
                cleaned = cleaned[:idx]

        # Prefer the first non-empty line if the model spilled into multiple lines.
        lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        if lines:
            cleaned = lines[0]

        # Remove repeated punctuation artifacts and normalize whitespace.
        cleaned = cleaned.replace("|", " ")
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,:-")
        return cleaned

    def candidate_priority(self, item: dict) -> tuple[int, int]:
        url = (item.get("url") or "").lower()
        title = (item.get("title") or "").lower()
        snippet = (item.get("snippet") or "").lower()

        for pattern in LOW_SIGNAL_DOMAIN_PATTERNS:
            if pattern in url:
                return (3, 0)

        return (2, 0)

    def prioritize_candidates(self, candidates: list[dict]) -> list[dict]:
        filtered = []
        for item in candidates:
            url = (item.get("url") or "").lower()
            if any(pattern in url for pattern in LOW_SIGNAL_DOMAIN_PATTERNS):
                continue
            filtered.append(item)
        return sorted(filtered, key=self.candidate_priority)

    def parse_evaluator_json(self, raw: str) -> dict:
        text = raw.strip()
        fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
        if fenced:
            text = fenced.group(1).strip()
        return json.loads(text)

    def _json_response_format(self) -> dict | None:
        """JSON mode where the stack is known to accept OpenAI-style response_format."""
        from config import config
        if config.DEFAULT_PROVIDER in ("openai", "openrouter"):
            return {"type": "json_object"}
        return None

    async def _execute_tool(
        self,
        name: str,
        args: dict,
        question: str,
        session: aiohttp.ClientSession,
        stream_callback,
    ) -> str:
        if name == "web_search":
            q = (args.get("query") or "").strip()
            if stream_callback:
                await stream_callback({"type": "action", "content": f"web_search: {q}"})
            return await self._handle_search(question, session, q, audit_raw=q)

        if name == "fetch_url":
            url = (args.get("url") or "").strip()
            if stream_callback:
                await stream_callback({"type": "action", "content": f"fetch_url: {url}"})
            return await self._handle_click(question, session, url)

        if self.context_only_mode:
            return f"Tool `{name}` is not available in verified-sources mode."

        if name == "write_report_section":
            title = (args.get("section_title") or "Section").strip()
            instr = (args.get("instructions") or "").strip()
            if stream_callback:
                await stream_callback({"type": "action", "content": f"write_report_section: {title}"})
            return await self._handle_write(question, title, instr)

        if name == "check_report":
            if stream_callback:
                await stream_callback({"type": "action", "content": "check_report"})
            return await self._handle_check(question)

        if name == "edit_report":
            instr = (args.get("edit_instructions") or "").strip()
            if stream_callback:
                await stream_callback({"type": "action", "content": "edit_report"})
            return await self._handle_edit(instr)

        if name == "finish_research":
            self._run_finished = True
            return "finish_research acknowledged. Do not call further tools."

        return f"Unknown tool: {name}"

    async def run(self, question: str, stream_callback=None, *, max_search_turns: int | None = None):
        search_budget = self.max_search_turns if max_search_turns is None else max_search_turns
        self._effective_search_budget = search_budget
        self._search_turns = 0
        self._forced_search_cap_notice = False
        self._run_finished = False

        max_tool_rounds = max(8, search_budget * 3 + 3)
        agent_turn_cap = min(self.max_agent_turns, max(max_tool_rounds, search_budget + 6))

        logger.info("Generating research plan (search budget=%s, tool rounds cap=%s)...", search_budget, agent_turn_cap)
        plan_sig = inspect.signature(get_search_plan_instruction)
        plan_kwargs = {"query": question, "max_search_turns": search_budget}
        plan_prompt = get_search_plan_instruction(
            **{k: v for k, v in plan_kwargs.items() if k in plan_sig.parameters}
        )
        if stream_callback:
            await stream_callback({"type": "stage", "content": "Generating search plan..."})
        plan = await self.aux_client.generate_completion(
            messages=[{"role": "user", "content": plan_prompt}],
            model=self.aux_model,
            max_tokens=self.planner_max_tokens,
        )
        logger.info("Research Plan Generated:\n%s\n", plan or "")
        if stream_callback:
            await stream_callback({"type": "plan", "content": plan})

        if self.context_only_mode:
            sys_prompt = get_system_prompt_tools_verified(
                question,
                plan or "",
                max_search_turns=search_budget,
                max_tool_rounds=max_tool_rounds,
            )
            tools = TOOLS_WEB_RESEARCH_VERIFIED
        else:
            sys_prompt = get_system_prompt_tools_full(
                question,
                plan or "",
                max_search_turns=search_budget,
                max_tool_rounds=max_tool_rounds,
            )
            tools = TOOLS_WEB_RESEARCH_FULL

        self.history = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": "Begin. Use the function tools to research the question."},
        ]
        main_tok = min(self.main_max_tokens, self.main_tool_max_tokens)

        async with aiohttp.ClientSession() as session:
            turn = 0
            while turn < agent_turn_cap and not self._run_finished:
                turn += 1
                logger.info("--- Tool round %s / %s ---", turn, agent_turn_cap)

                if self._search_turns >= search_budget and not self._forced_search_cap_notice:
                    logger.info("Max search turns (%s) reached. Instructing model to stop searching.", search_budget)
                    self.history.append(
                        {
                            "role": "user",
                            "content": (
                                f"You have reached the maximum allowed web_search calls ({search_budget}). "
                                "Do not call web_search again. Use fetch_url if needed, then call finish_research."
                            ),
                        }
                    )
                    self._forced_search_cap_notice = True

                if stream_callback:
                    await stream_callback({"type": "stage", "content": f"Agent step {turn} (tools)..."})

                msg = await self.main_client.chat_completion(
                    self.history,
                    self.main_model,
                    temperature=0.45,
                    max_tokens=main_tok,
                    tools=tools,
                    tool_choice="auto",
                )

                if not msg:
                    logger.error("Empty assistant message from LLM.")
                    break

                self.history.append(self._serialize_assistant_message(msg))

                if stream_callback:
                    preview = (msg.content or "").strip() or "(tool calls)"
                    await stream_callback({"type": "thinking", "content": preview[:8000]})

                if msg.content and "I have finished my work" in msg.content:
                    logger.info("Task completed (finish phrase in assistant text).")
                    break

                if not getattr(msg, "tool_calls", None):
                    self.history.append(
                        {
                            "role": "user",
                            "content": (
                                "You must respond by calling tools (web_search, fetch_url, write_report_section, "
                                "check_report, edit_report) or finish_research when done—not plain text only."
                            ),
                        }
                    )
                    continue

                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    body = await self._execute_tool(
                        tc.function.name,
                        args,
                        question,
                        session,
                        stream_callback,
                    )
                    self.history.append({"role": "tool", "tool_call_id": tc.id, "content": body})
                    if self._run_finished:
                        break

        if self.context_only_mode:
            gathered = []
            for msg in self.history:
                if msg.get("role") != "tool":
                    continue
                text = msg.get("content", "")
                if BEGIN_SEARCH_RESULT in text or BEGIN_CLICK_RESULT in text:
                    gathered.append(text)
            compiled = "\n\n".join(gathered)
            return compiled.strip() or "No search results were gathered."

        return self.article

    async def _decompose_query(self, query: str) -> list[str]:
        from config import config
        if not config.ENABLE_MINDSEARCH_PLANNER:
            return []
        prompt = get_query_decomposition_instruction(query)
        response = await self.main_client.generate_completion(
            messages=[{"role": "user", "content": prompt}],
            model=self.main_model,
            max_tokens=self.main_max_tokens,
        )
        if not response:
            return []
        
        # Clean up the output (remove numbers, bullets)
        sub_queries = []
        for line in response.split('\n'):
            cleaned = re.sub(r'^[\d\.\-\*]+\s*', '', line.strip()).strip()
            if cleaned and len(cleaned) > 5:
                sub_queries.append(cleaned)

        max_sub = 2 if self._effective_search_budget <= 3 else 4
        return sub_queries[:max_sub]

    async def _reflect_on_content(self, question: str, url: str, content: str) -> bool:
        prompt = get_reflection_instruction(question, url, content[:15000])
        response = await self.aux_client.generate_completion(
            messages=[{"role": "user", "content": prompt}],
            model=self.aux_model,
            max_tokens=self.aux_max_tokens,
            response_format=self._json_response_format(),
        )
        if not response:
            return True
        try:
            evaluator = self.parse_evaluator_json(response)
            return evaluator.get("is_relevant", True)
        except Exception:
            return True

    async def _handle_search(
        self,
        question: str,
        session: aiohttp.ClientSession,
        search_query: str,
        audit_raw: str | None = None,
    ) -> str:
        raw_search_query = audit_raw or search_query
        sanitized_query = self.sanitize_search_query(raw_search_query)
        search_query = sanitized_query.strip()
        if not search_query:
            return "Error: empty search query."
        if self._search_turns >= self._effective_search_budget:
            return (
                f"{BEGIN_SEARCH_RESULT}\n[Sources Searched]:\nNo search executed.\n\n"
                f"[Synthesized Info]:\nFinal Information\n"
                f"Search budget ({self._effective_search_budget}) is exhausted.\n"
                f"{END_SEARCH_RESULT}"
            )

        logger.info("Executing Search: %s", search_query)

        query_key = self.normalize_query_key(search_query)
        if query_key in self.seen_query_keys:
            duplicate_msg = (
                f"{BEGIN_SEARCH_RESULT}\n[Sources Searched]:\nNo search executed.\n\n"
                f"[Synthesized Info]:\nFinal Information\nThe query `{search_query}` was skipped because it is too similar to a previous search. "
                f"Try a more diverse query: different angles, authoritative domains, exact names, and concrete keywords.\n"
                f"{END_SEARCH_RESULT}"
            )
            self.search_audit.append(
                {
                    "raw_query": raw_search_query,
                    "sanitized_query": sanitized_query,
                    "effective_query": search_query,
                    "accepted": [],
                    "rejected": [],
                    "evaluator": {
                        "search_quality": "low",
                        "reasoning": "Skipped duplicate or near-duplicate query.",
                        "relevant_urls": [],
                        "duplicate_query": True,
                        "suggested_next_queries": [],
                    },
                }
            )
            return duplicate_msg
        self.seen_query_keys.add(query_key)
        self._search_turns += 1

        # Determine intent (Auxiliary model)
        intent_prompt = get_search_intent_instruction(question, str(self.history[-1]))
        intent = await self.aux_client.generate_completion(
            [{"role": "user", "content": intent_prompt}],
            model=self.aux_model,
            max_tokens=self.aux_max_tokens,
        )
        
        from config import config
        
        queries_to_run = [search_query]
        if config.ENABLE_MINDSEARCH_PLANNER:
            logger.info(f"Decomposing query: {search_query}")
            sub_queries = await self._decompose_query(search_query)
            if sub_queries:
                logger.info(f"Decomposed into: {sub_queries}")
                queries_to_run.extend(sub_queries)
                
        # Deduplicate queries
        queries_to_run = list(dict.fromkeys(queries_to_run))
        
        async def fetch_search_results(q):
            if config.SEARCH_PROVIDER == "tavily":
                res = await tavily_search_async(q)
                return extract_relevant_info_tavily(res)
            res = await google_serper_search_async(q)
            return extract_relevant_info_serper(res)
        
        search_tasks = [fetch_search_results(q) for q in queries_to_run]
        results_list = await asyncio.gather(*search_tasks, return_exceptions=True)
        
        candidate_info = []
        seen_urls = set()
        for res in results_list:
            if isinstance(res, list):
                for item in res:
                    url = item.get("url")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        candidate_info.append(item)
                        
        candidate_info = self.prioritize_candidates(candidate_info)[:15]

        relevant_info = []
        audit_entry = {
            "raw_query": raw_search_query,
            "sanitized_query": sanitized_query,
            "effective_query": search_query,
            "accepted": [],
            "rejected": [],
        }
        for item in candidate_info:
            relevant_info.append(item)
            audit_entry["accepted"].append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "search_date": item.get("date"),
                "snippet": item.get("snippet", ""),
            })
            if len(relevant_info) >= 8:
                break

        candidate_results_for_eval = "\n".join([
            f"- title: {item.get('title', '')}\n  url: {item.get('url', '')}\n  search_date: {item.get('date', '')}\n  snippet: {item.get('snippet', '')}"
            for item in relevant_info
        ]) or "No candidate results."
        prior_queries = "\n".join(
            f"- {entry['effective_query']}" for entry in self.search_audit[-5:]
        ) or "None"
        evaluator_prompt = get_search_evaluator_instruction(
            question=question,
            search_query=search_query,
            candidate_results=candidate_results_for_eval,
            prior_queries=prior_queries,
        )
        evaluator_raw = await self.aux_client.generate_completion(
            [{"role": "user", "content": evaluator_prompt}],
            model=self.aux_model,
            max_tokens=self.aux_max_tokens,
            response_format=self._json_response_format(),
        )
        if not evaluator_raw:
            evaluator = {
                "search_quality": "low",
                "reasoning": "Empty evaluator response.",
                "relevant_urls": [],
                "duplicate_query": False,
                "suggested_next_queries": [],
            }
        else:
            try:
                evaluator = self.parse_evaluator_json(evaluator_raw)
            except Exception:
                evaluator = {
                    "search_quality": "medium",
                    "reasoning": evaluator_raw,
                    "relevant_urls": [],
                    "duplicate_query": False,
                    "suggested_next_queries": [],
                }

        relevant_urls = set(evaluator.get("relevant_urls", []))
        if relevant_urls:
            relevant_info = [item for item in relevant_info if item.get("url", "") in relevant_urls]
        else:
            relevant_info = []

        audit_entry["evaluator"] = evaluator
        audit_entry["accepted"] = [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "search_date": item.get("date"),
                "snippet": item.get("snippet", ""),
            }
            for item in relevant_info
        ]
        self.search_audit.append(audit_entry)

        # Format results
        formatted_res = "\n".join([
            f"[{i.get('url', '')}] {i.get('title', '')} (date={i.get('date') or 'unknown'}): {i.get('snippet', '')}"
            for i in relevant_info
        ]) or "No useful results were selected for this search."

        # Deep exploration logic (Using Aux model to process Search Results based on Intent)
        explore_prompt = get_deep_web_explorer_instruction(search_query, intent, formatted_res)
        processed_result = await self.aux_client.generate_completion(
            [{"role": "user", "content": explore_prompt}],
            model=self.aux_model,
            max_tokens=self.aux_max_tokens,
        )

        evaluator_note = evaluator.get("reasoning", "")
        suggestions = evaluator.get("suggested_next_queries", [])
        suggestion_text = "\n".join(f"- {query}" for query in suggestions) if suggestions else "None"

        result_msg = (
            f"{BEGIN_SEARCH_RESULT}\n[Sources Searched]:\n{formatted_res}\n\n"
            f"[Search Evaluator]:\nQuality={evaluator.get('search_quality', 'unknown')}\n"
            f"Reasoning={evaluator_note}\nSuggested next queries:\n{suggestion_text}\n\n"
            f"[Synthesized Info]:\n{processed_result or ''}\n{END_SEARCH_RESULT}"
        )
        return result_msg

    async def _handle_click(self, question: str, session: aiohttp.ClientSession, url: str) -> str:
        if not url:
            return "Error: empty URL."

        logger.info("Executing Click: %s", url)

        # Extract intent
        intent_prompt = get_click_intent_instruction(question, str(self.history[-1]))
        intent = await self.aux_client.generate_completion(
            [{"role": "user", "content": intent_prompt}],
            model=self.aux_model,
            max_tokens=self.aux_max_tokens,
        )
        
        # Parse logic
        parsed_html = await extract_text_from_url_async(url, session, keep_links=True)
        
        from config import config
        if config.ENABLE_DIFY_REFLECTION:
            is_relevant = await self._reflect_on_content(question, url, parsed_html)
            if not is_relevant:
                logger.info("Reflection rejected content from %s", url)
                return (
                    f"{BEGIN_CLICK_RESULT}\n[Source URL: {url}]\n\n[Extracted Content]:\n"
                    f"(Page discarded as irrelevant to the question.)\n{END_CLICK_RESULT}"
                )

        # Read content via auxiliary model context window compression
        reader_prompt = get_click_web_page_reader_instruction(intent, parsed_html[:15000], url)
        reader_result = await self.aux_client.generate_completion(
            [{"role": "user", "content": reader_prompt}],
            model=self.aux_model,
            max_tokens=self.write_max_tokens,
        )

        return (
            f"{BEGIN_CLICK_RESULT}\n[Source URL: {url}]\n\n[Extracted Content]:\n{reader_result}\n{END_CLICK_RESULT}"
        )

    async def _handle_write(self, question: str, section_name: str, task: str) -> str:
        if not (section_name or task):
            return "Error: write_report_section requires section_title and instructions."

        logger.info("Writing a new article section using Auxiliary Model...")

        # Gather the latest document context from the trajectory
        relevant_docs = []
        for msg in self.history:
            text = msg.get("content", "") or ""
            if BEGIN_SEARCH_RESULT in text or BEGIN_CLICK_RESULT in text:
                relevant_docs.append(text)
        docs_str = "\n\n".join(relevant_docs[-10:])
        docs_str = docs_str.replace("\x00", "")
        max_docs_chars = 48_000
        if len(docs_str) > max_docs_chars:
            docs_str = (
                docs_str[:max_docs_chars]
                + "\n\n[... truncated retrieved context to stay within model request limits ...]"
            )

        write_prompt = get_write_section_instruction(
            question=question,
            previous_thoughts="... (Agent's ongoing thought process) ...",
            relevant_documents=docs_str,
            section_name=section_name,
            task=task,
            current_article=self.article,
        )

        section_content = await self.aux_client.generate_completion(
            messages=[{"role": "user", "content": write_prompt}],
            model=self.aux_model,
            max_tokens=self.write_max_tokens,
        )

        clean_section = self.extract_markdown_content(section_content)

        self.article += f"\n\n{clean_section}"
        return f"Section '{section_name}' written to report memory ({len(clean_section)} chars)."

    async def _handle_edit(self, edit_instruction: str) -> str:
        if not edit_instruction or len(edit_instruction) <= 15:
            logger.info("Edit instruction too short or empty, skipping.")
            return "Edit instruction too short, ignored."

        logger.info("Editing Article with Instruction:\n%s", edit_instruction[:500])
        
        if self.article:
            edit_prompt = get_edit_article_instruction(edit_instruction, self.article)
            edit_response = await self.aux_client.generate_completion(
                messages=[{"role": "user", "content": edit_prompt}],
                model=self.aux_model,
                max_tokens=self.write_max_tokens,
            )
            self.article = self.extract_markdown_content(edit_response)
            return "Article edited successfully."
        return "No article to edit yet."

    async def _handle_check(self, question: str) -> str:
        logger.info("Checking article status...")

        # Check and add title if needed
        if self.article and not self.article.strip('\n').strip().startswith("# "):
            title_prompt = get_title_instruction(question, self.article)
            title = await self.aux_client.generate_completion(
                messages=[{"role": "user", "content": title_prompt}],
                model=self.aux_model,
                max_tokens=self.aux_max_tokens,
            )
            title = title.replace('\n', '').strip('"').strip("'").strip()
            self.article = f"# {title}\n\n{self.article}"
            
        outline = self.article or "(empty report)"
        return f"Current report draft (markdown):\n\n{outline[:120_000]}"
