"""OpenAI-style function/tool definitions for the research agent (no custom <|...|> syntax in the main loop)."""

TOOLS_WEB_RESEARCH_FULL = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Run a web search (Google/Serper or configured provider). Each call counts against your search budget.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Focused search query; include language, entities, and years when helpful.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch and extract readable text from a specific HTTP(S) URL when snippets are not enough.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full URL to open."},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_report_section",
            "description": "Append a markdown section to the running report using retrieved evidence (aux model writes the prose).",
            "parameters": {
                "type": "object",
                "properties": {
                    "section_title": {"type": "string"},
                    "instructions": {
                        "type": "string",
                        "description": "What this section must cover and tone; cite evidence from prior tool results.",
                    },
                },
                "required": ["section_title", "instructions"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_report",
            "description": "Return the current report draft outline to the model (injects outline into context).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_report",
            "description": "Edit the full markdown report according to instructions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "edit_instructions": {"type": "string"},
                },
                "required": ["edit_instructions"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish_research",
            "description": "Call when you are done: no more searches or edits needed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "One short sentence on coverage or gaps (optional).",
                    }
                },
            },
        },
    },
]

TOOLS_WEB_RESEARCH_VERIFIED = [
    t
    for t in TOOLS_WEB_RESEARCH_FULL
    if t["function"]["name"]
    in ("web_search", "fetch_url", "finish_research")
]
