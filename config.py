import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    
    TOGETHER_API_KEY = os.getenv("TOGETHER_API_KEY")
    TOGETHER_BASE_URL = os.getenv("TOGETHER_BASE_URL", "https://api.together.xyz/v1")
    
    SERPER_API_KEY = os.getenv("SERPER_API_KEY")
    JINA_API_KEY = os.getenv("JINA_API_KEY")
    GITHUB_PAT = os.getenv("GITHUB_PAT")

    # Determines which LLM provider to use by default (can be overridden in usage).
    # Use openrouter for OpenAI-compatible access to many vendors (see DEFAULT_*_MODEL).
    DEFAULT_PROVIDER = os.getenv("DEFAULT_PROVIDER", "openrouter")

    # Default model IDs are OpenRouter slugs when DEFAULT_PROVIDER=openrouter.
    DEFAULT_MAIN_MODEL = os.getenv(
        "DEFAULT_MAIN_MODEL",
        "qwen/qwen3-30b-a3b-thinking-2507",
    )
    DEFAULT_AUX_MODEL = os.getenv(
        "DEFAULT_AUX_MODEL",
        "google/gemma-3-12b-it",
    )

    # New Settings
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_ROUTER_API_KEY")
    OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    
    MAX_SEARCH_TURNS = int(os.getenv("MAX_SEARCH_TURNS", "35"))
    # Total main-loop iterations (LLM steps); separate from search-budget enforcement.
    MAX_AGENT_TURNS = int(os.getenv("MAX_AGENT_TURNS", "80"))
    CONTEXT_ONLY_MODE = os.getenv("CONTEXT_ONLY_MODE", "false").lower() == "true"

    # Per-phase max_tokens defaults (all calls use LLMClient unless overridden at call site).
    MAIN_MAX_TOKENS = int(os.getenv("MAIN_MAX_TOKENS", "8192"))
    # Main model when using native tool calling (smaller default = crisper tool JSON).
    MAIN_TOOL_MAX_TOKENS = int(os.getenv("MAIN_TOOL_MAX_TOKENS", "4096"))
    AUX_MAX_TOKENS = int(os.getenv("AUX_MAX_TOKENS", "4096"))
    # Strategic plan from aux model (shorter completion).
    PLANNER_MAX_TOKENS = int(os.getenv("PLANNER_MAX_TOKENS", "2048"))
    WRITE_MAX_TOKENS = int(os.getenv("WRITE_MAX_TOKENS", "8192"))
    CLASSIFICATION_MAX_TOKENS = int(os.getenv("CLASSIFICATION_MAX_TOKENS", "4096"))
    
    # New Search & Agentic Features
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
    ENABLE_MINDSEARCH_PLANNER = os.getenv("ENABLE_MINDSEARCH_PLANNER", "true").lower() == "true"
    ENABLE_DIFY_REFLECTION = os.getenv("ENABLE_DIFY_REFLECTION", "true").lower() == "true"
    SEARCH_PROVIDER = os.getenv("SEARCH_PROVIDER", "serper") # 'serper' or 'tavily'
    
config = Config()
