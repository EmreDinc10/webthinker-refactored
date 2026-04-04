import logging
import re
import asyncio
import aiohttp
from src.llm.client import LLMClient
from src.search.serper import google_serper_search_async, extract_relevant_info_serper
from src.search.web_parser import extract_text_from_url_async
from src.prompts.instructions import *

logger = logging.getLogger(__name__)

class AgentOrchestrator:
    def __init__(self, main_model="Qwen/QwQ-32B-Preview", aux_model="meta-llama/Llama-3-70b-chat-hf"):
        self.main_client = LLMClient() 
        self.aux_client = LLMClient()
        self.main_model = main_model
        self.aux_model = aux_model
        self.history = []
        self.article = ""
    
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

    async def run(self, question: str):
        # 1. Generate Research Plan
        logger.info("Generating research plan...")
        plan_prompt = get_search_plan_instruction(question)
        plan = await self.aux_client.generate_completion(
            messages=[{"role": "user", "content": plan_prompt}],
            model=self.aux_model
        )
        logger.info(f"Research Plan Generated:\n{plan}\n")

        # 2. Main reasoning loop setup
        system_instruction = get_report_webthinker_instruction(question, plan)
        self.history.append({"role": "system", "content": system_instruction})
        self.history.append({"role": "user", "content": "Please start your research."})

        # 3. Execution Loop
        max_turns = 20
        turn = 0

        async with aiohttp.ClientSession() as session:
            while turn < max_turns:
                turn += 1
                logger.info(f"--- Turn {turn} Execution ---")
                
                # Get LRM's next step
                response = await self.main_client.generate_completion(
                    messages=self.history,
                    model=self.main_model,
                    stop=[END_SEARCH_QUERY, END_CLICK_LINK, END_WRITE_SECTION, END_EDIT_ARTICLE, BEGIN_CHECK_ARTICLE]
                )
                
                if not response:
                    logger.error("Empty response from LLM, breaking loop.")
                    break
                
                # Check for termination string based on original prompt instructions
                if "I have finished my work" in response:
                    logger.info("Task completed naturally.")
                    break

                # The LLM hit a stop token, we need to manually append the stop token to parsing output
                # because the OpenAI API strips the stop sequence from the returned completion.
                # However, we must deduce which stop token it hit based on the begin token present in the output.
                
                full_generation = response
                if BEGIN_SEARCH_QUERY in response and END_SEARCH_QUERY not in response:
                    full_generation += END_SEARCH_QUERY
                elif BEGIN_CLICK_LINK in response and END_CLICK_LINK not in response:
                    full_generation += END_CLICK_LINK
                elif BEGIN_WRITE_SECTION in response and END_WRITE_SECTION not in response:
                    full_generation += END_WRITE_SECTION
                elif BEGIN_EDIT_ARTICLE in response and END_EDIT_ARTICLE not in response:
                    full_generation += END_EDIT_ARTICLE
                elif BEGIN_CHECK_ARTICLE in response:
                    # BEGIN_CHECK_ARTICLE is the stop token itself
                    if not full_generation.rstrip().endswith(BEGIN_CHECK_ARTICLE):
                        full_generation += BEGIN_CHECK_ARTICLE

                # Add model's raw output to history first
                self.history.append({"role": "assistant", "content": full_generation})

                # Handle Actions
                if full_generation.rstrip().endswith(END_SEARCH_QUERY):
                    await self._handle_search(full_generation, question)

                elif full_generation.rstrip().endswith(END_CLICK_LINK):
                    await self._handle_click(full_generation, question, session)

                elif full_generation.rstrip().endswith(END_WRITE_SECTION):
                    self._handle_write(full_generation)

                elif full_generation.rstrip().endswith(BEGIN_CHECK_ARTICLE):
                    await self._handle_check(question)

                elif full_generation.rstrip().endswith(END_EDIT_ARTICLE):
                    await self._handle_edit(full_generation)
                
                else:
                    # Model just kept writing reasoning without acting
                    logger.info("Agent reasoning continuously without standard formatted action.")

        return self.article

    async def _handle_search(self, response: str, question: str):
        search_query = self.extract_between(response, BEGIN_SEARCH_QUERY, END_SEARCH_QUERY)
        if not search_query: return
        logger.info(f"Executing Search: {search_query}")
        
        # Determine intent (Auxiliary model)
        intent_prompt = get_search_intent_instruction(question, str(self.history[-1]))
        intent = await self.aux_client.generate_completion([{"role": "user", "content": intent_prompt}], self.aux_model)
        
        # Search via Serper
        results = await google_serper_search_async(search_query)
        relevant_info = extract_relevant_info_serper(results)[:5]
        
        # Format results
        formatted_res = "\n".join([f"[{i.get('url', '')}] {i.get('title', '')}: {i.get('snippet', '')}" for i in relevant_info])
        
        # Deep exploration logic (Using Aux model to process Search Results based on Intent)
        explore_prompt = get_deep_web_explorer_instruction(search_query, intent, formatted_res)
        processed_result = await self.aux_client.generate_completion(
            [{"role": "user", "content": explore_prompt}], 
            model=self.aux_model
        )

        result_msg = f"{BEGIN_SEARCH_RESULT}\n{processed_result}\n{END_SEARCH_RESULT}"
        self.history.append({"role": "user", "content": result_msg})

    async def _handle_click(self, response: str, question: str, session: aiohttp.ClientSession):
        url = self.extract_between(response, BEGIN_CLICK_LINK, END_CLICK_LINK)
        if not url: return
        logger.info(f"Executing Click: {url}")
        
        # Extract intent
        intent_prompt = get_click_intent_instruction(question, str(self.history[-1]))
        intent = await self.aux_client.generate_completion([{"role": "user", "content": intent_prompt}], self.aux_model)
        
        # Parse logic
        parsed_html = await extract_text_from_url_async(url, session, keep_links=True)
        
        # Read content via auxiliary model context window compression
        reader_prompt = get_click_web_page_reader_instruction(intent, parsed_html[:15000])
        reader_result = await self.aux_client.generate_completion([{"role": "user", "content": reader_prompt}], self.aux_model)

        result_msg = f"{BEGIN_CLICK_RESULT}\n{reader_result}\n{END_CLICK_RESULT}"
        self.history.append({"role": "user", "content": result_msg})

    def _handle_write(self, response: str):
        content = self.extract_between(response, BEGIN_WRITE_SECTION, END_WRITE_SECTION)
        if content:
            logger.info("Writing a new article section...")
            self.article += f"\n\n{content}"
            self.history.append({"role": "user", "content": "Section successfully written to article memory."})

    async def _handle_edit(self, response: str):
        edit_instruction = self.extract_between(response, BEGIN_EDIT_ARTICLE, END_EDIT_ARTICLE)
        if not edit_instruction or len(edit_instruction) <= 15:
            logger.info("Edit instruction too short or empty, skipping.")
            self.history.append({"role": "user", "content": "Edit instruction too short, ignored."})
            return

        logger.info(f"Editing Article with Instruction:\n{edit_instruction}")
        
        if self.article:
            edit_prompt = get_edit_article_instruction(edit_instruction, self.article)
            edit_response = await self.aux_client.generate_completion(
                messages=[{"role": "user", "content": edit_prompt}],
                model=self.aux_model
            )
            self.article = self.extract_markdown_content(edit_response)
            self.history.append({"role": "user", "content": "Article edited successfully based on your instructions."})
        else:
            self.history.append({"role": "user", "content": "No article to edit yet."})

    async def _handle_check(self, question: str):
        logger.info("Checking article status...")
        
        # Fold previous check contents in history.
        for msg in self.history:
            if msg["role"] == "user" and BEGIN_CHECK_ARTICLE in msg["content"] and END_CHECK_ARTICLE in msg["content"]:
                old_check = self.extract_between(msg["content"], BEGIN_CHECK_ARTICLE, END_CHECK_ARTICLE)
                if old_check and old_check != "folded":
                    msg["content"] = msg["content"].replace(
                        f"{BEGIN_CHECK_ARTICLE}{old_check}{END_CHECK_ARTICLE}",
                        f"{BEGIN_CHECK_ARTICLE}folded{END_CHECK_ARTICLE}"
                    )
        
        # Check and add title if needed
        if self.article and not self.article.strip('\n').strip().startswith("# "):
            title_prompt = get_title_instruction(question, self.article)
            title = await self.aux_client.generate_completion(
                messages=[{"role": "user", "content": title_prompt}],
                model=self.aux_model
            )
            title = title.replace('\n', '').strip('"').strip("'").strip()
            self.article = f"# {title}\n\n{self.article}"
            
        outline = self.article
        append_text = f"{outline}{END_CHECK_ARTICLE}\n\n"
        # We append as a user message the continuation of the check article block
        self.history.append({"role": "user", "content": append_text})
