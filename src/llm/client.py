import logging
from openai import AsyncOpenAI
from config import config

logger = logging.getLogger(__name__)

class LLMClient:
    """Wrapper to handle different LLM providers (OpenAI or Together) using the official asynchronous SDK."""
    def __init__(self, provider=config.DEFAULT_PROVIDER):
        self.provider = provider.lower()
        if self.provider == "together":
            api_key = config.TOGETHER_API_KEY
            base_url = config.TOGETHER_BASE_URL
        else:
            api_key = config.OPENAI_API_KEY
            base_url = config.OPENAI_BASE_URL

        if not api_key:
            raise ValueError(f"API key missing for provider: {self.provider}. Check your .env file.")

        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
    
    async def generate_completion(
        self, 
        messages: list, 
        model: str, 
        temperature: float = 0.7, 
        max_tokens: int = 8192, 
        stop: list = None
    ) -> str:
        """Helper to invoke the chat completion endpoint directly with the provided list of messages."""
        try:
            extra_body = {}
            if stop:
                # Hint to vLLM/Together to append the stop token back into the output if applicable
                extra_body["include_stop_str_in_output"] = True

            response = await self.client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stop=stop,
                extra_body=extra_body if extra_body else None
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"LLM Generation Error ({self.provider}): {str(e)}")
            return ""
