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

    # Determines which LLM provider to use by default (can be overridden in usage)
    DEFAULT_PROVIDER = "openai"  # or "together"
    
config = Config()
