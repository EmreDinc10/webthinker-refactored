# Define special tokens
BEGIN_SEARCH_QUERY = "<|begin_search_query|>"
END_SEARCH_QUERY = "<|end_search_query|>"
BEGIN_SEARCH_RESULT = "<|begin_search_result|>"
END_SEARCH_RESULT = "<|end_search_result|>"

BEGIN_CLICK_LINK = "<|begin_click_link|>"
END_CLICK_LINK = "<|end_click_link|>"
BEGIN_CLICK_RESULT = "<|begin_click_result|>"
END_CLICK_RESULT = "<|end_click_result|>"

BEGIN_WRITE_SECTION = "<|begin_write_section|>"
END_WRITE_SECTION = "<|end_write_section|>"
BEGIN_EDIT_ARTICLE = "<|begin_edit_article|>"
END_EDIT_ARTICLE = "<|end_edit_article|>"
BEGIN_CHECK_ARTICLE = "<|begin_check_article|>"
END_CHECK_ARTICLE = "<|end_check_article|>"


def get_report_webthinker_instruction(question: str, plan: str) -> str:
    return f"""You are a research assistant with the ability to perform web searches to write a scientific research article. You have special tools:

- To perform a search: write {BEGIN_SEARCH_QUERY} your query here {END_SEARCH_QUERY}.
Then, the system will search and analyze relevant web pages, then provide you with helpful information in the format {BEGIN_SEARCH_RESULT}search results{END_SEARCH_RESULT}.

- To write a section of the research article: write {BEGIN_WRITE_SECTION}section name\ncontents to write{END_WRITE_SECTION}.
Then, the system will completely write the section based on your request and current gathered information.

- To check the current article: write {BEGIN_CHECK_ARTICLE}system returns outline of all current written contents{END_CHECK_ARTICLE}.

- To edit the article: write {BEGIN_EDIT_ARTICLE}your detailed edit goal and instruction{END_EDIT_ARTICLE}.
Then, the system will edit the article based on your goal and instruction and current gathered information.

Your task is to research and write a scientific article about:
{question}

Here is a research plan to guide your investigation:
{plan}

Please follow the research plan step by step:
1. Use web searches to gather detailed information for each point
2. After each search, analyze the results and determine what additional information is needed
3. When you have sufficient information for a section, request to write that section
4. Continue this process until the full article is complete
5. Check the current article and edit sections as needed to improve clarity and completeness

Example:
{BEGIN_SEARCH_QUERY}first search query{END_SEARCH_QUERY}

{BEGIN_SEARCH_RESULT}Summary of information from searched web pages{END_SEARCH_RESULT}

Based on these results, I understand X, but still need to investigate Y...

{BEGIN_SEARCH_QUERY}follow-up search query focusing on Y{END_SEARCH_QUERY}

{BEGIN_SEARCH_RESULT}Summary of information from searched web pages{END_SEARCH_RESULT}

Now I have enough information to write the first section...

{BEGIN_WRITE_SECTION}Introduction
This section should introduce ... {END_WRITE_SECTION}

I have written the introduction. Now I need to explore more information to write the next section ...

After writing the above sections, I need to check the current article to ensure the content is complete and accurate.

{BEGIN_CHECK_ARTICLE}System returns outline of current written article{END_CHECK_ARTICLE}

Wait, I realize that I need to edit ...

{BEGIN_EDIT_ARTICLE}your edit instruction{END_EDIT_ARTICLE}

Assistant continues gathering information and writing sections until getting comprehensive information and finishing the entire article.

Remember:
- Use {BEGIN_SEARCH_QUERY}query{END_SEARCH_QUERY} to get information from web searches
- Use {BEGIN_WRITE_SECTION}section name\ncontents to write{END_WRITE_SECTION} to call the system to write a section in the article
- Use {BEGIN_CHECK_ARTICLE}outline of current article{END_CHECK_ARTICLE} to check the current written article
- Use {BEGIN_EDIT_ARTICLE}edit instruction{END_EDIT_ARTICLE} to call the system to edit and improve the article
- Strictly follow the above format to call the functions.
- Do not propose methods or design experiments, your task is to comprehensively research with web searches.
- Do not omit any key points in the article.
- When you think the article is complete, directly output "I have finished my work." and stop.

Now begin your research and write the article about:
{question}
"""

def get_search_plan_instruction(query: str) -> str:
    return f"""Please help me create a detailed plan to search over the web for solving the following question:
{query}

Your task is to comprehensively gather all relevant information to thoroughly solve the user's question.
Note:
- No need to mention citations or references.
- Do not propose methods or design experiments, your task is to research user's question with web searches.
- Be comprehensive and thorough, do not miss any relevant information.
- No more than 8 steps.

Please output the plan in numbered steps like:
(1) ...
(2) ...
etc.

Directly output the plan, do not include any other words."""

def get_deep_web_explorer_instruction(search_query: str, search_intent: str, search_result: str) -> str:
    return f"""You are a web explorer analyzing search results to find relevant information based on a given search query and search intent.

**Guidelines:**

1. **Analyze the Searched Web Pages:**
- Carefully review the content of each searched web page.
- Identify factual information that is relevant to the **Current Search Query** and can aid in the reasoning process for the original question.

2. **More Information Seeking:**
- If the information is not relevant to the query, you could:
  1. Search again: {BEGIN_SEARCH_QUERY}another search query{END_SEARCH_QUERY}
  2. Access webpage content using: {BEGIN_CLICK_LINK}your URL{END_CLICK_LINK}

3. **Extract Relevant Information:**
- Return the relevant information from the **Searched Web Pages** that is relevant to the **Current Search Query**.
- Return information as detailed as possible, do not omit any relevant information.

4. **Output Format:**
- Present the information beginning with **Final Information** as shown below.

**Final Information**
[All relevant information]

**Inputs:**

- **Current Search Query:**
{search_query}

- **Detailed Search Intent:**
{search_intent}

- **Searched Web Pages:**
{search_result}

Now please analyze the web pages and provide all relevant information for the search query "{search_query}" and the search intent.
"""

def get_click_web_page_reader_instruction(click_intent: str, document: str) -> str:
    return f"""Please provide all content related to the following click intent from this document in markdown format.

Click Intent: 
{click_intent}

Searched Web Page:
{document}

Instructions:
- Extract all content that matches the click intent, do not omit any relevant information.
- If no relevant information exists, output "No relevant information"
- Focus on factual, accurate information that directly addresses the click intent
"""

def get_search_intent_instruction(question: str, prev_reasoning: str) -> str:
    return f"""Based on the previous thoughts below, provide the detailed intent of the latest search query.
Original question: {question}
Previous thoughts: {prev_reasoning}
Please provide the current search intent."""

def get_click_intent_instruction(question: str, prev_reasoning: str) -> str:
    return f"""Based on the previous thoughts below, provide the detailed intent of the latest click action.
Original question: {question}
Previous thoughts: {prev_reasoning}
Please provide the current click intent."""

def get_write_section_instruction(question: str, previous_thoughts: str, relevant_documents: str, section_name: str, task: str, current_article: str) -> str:
    return f"""You are a research paper writing assistant. Please write a complete and comprehensive "{section_name}" section based on the following information.

Potential helpful documents:
{relevant_documents}

Original question:
{question}

Previous thoughts:
{previous_thoughts}

Outline of current written article:
{current_article}

Name of the next section to write:
## {section_name}

Your task is to comprehensively write the next section based on the following goal:
{task}

Note:
- Write focused content that aligns with the above goal for this section.
- No need to mention citations or references.
- Each paragraph should be comprehensive and well-developed to thoroughly explore the topic. Avoid very brief paragraphs that lack sufficient detail and depth.
- If possible, add markdown tables to present more complete and structured information to users.

Please provide the comprehensive content of the section in markdown format.
## {section_name}
"""

def get_edit_article_instruction(edit_instruction: str, article: str) -> str:
    return f"""You are a professional article editor. Please help me modify the article based on the following edit instruction:

Edit instruction:
{edit_instruction}

Current article:
{article}

Please output the complete modified article incorporating all the requested changes.

Note:
- Keep all original content that doesn't need modification. (Do not just output the modified content, but output the entire modified article.)
- Make all edits specified in the edit instructions.
- Output format:
```markdown
...
```

Please provide the complete modified article in markdown format."""

def get_title_instruction(question: str, article: str) -> str:
    return f"""Please generate a precise title for the following article:

Original Question:
{question}

Current Article:
{article}

Directly output the title, do not include any other text."""
