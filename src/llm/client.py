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
        elif self.provider == "openrouter":
            api_key = config.OPENROUTER_API_KEY
            base_url = config.OPENROUTER_BASE_URL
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
        stop: list | None = None,
        response_format: dict | None = None,
    ) -> str | None:
        """Invoke chat completions. Optional response_format e.g. {\"type\": \"json_object\"} for JSON mode."""
        extra_body: dict = {}
        if stop and self.provider == "together":
            extra_body["include_stop_str_in_output"] = True

        logger.info(f"CLIENT DEBUG: calling model={model} stop={stop} max_tokens={max_tokens}")

        kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stop": stop,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format

        try:
            response = await self.client.chat.completions.create(
                **kwargs,
                extra_body=extra_body if extra_body else None,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"LLM Generation Error ({self.provider}): {str(e)}")
            raise

    async def chat_completion(
        self,
        messages: list,
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 8192,
        tools: list | None = None,
        tool_choice: str | object = "auto",
        response_format: dict | None = None,
    ):
        """
        Non-streaming chat completion returning the assistant message object
        (supports tool_calls). Omit tools for plain text completions.
        """
        extra_body: dict = {}
        kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools is not None:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice
        if response_format is not None:
            kwargs["response_format"] = response_format

        logger.info(
            "CLIENT DEBUG: chat_completion model=%s tools=%s max_tokens=%s",
            model,
            "yes" if tools else "no",
            max_tokens,
        )

        try:
            response = await self.client.chat.completions.create(
                **kwargs,
                extra_body=extra_body if extra_body else None,
            )
            return response.choices[0].message
        except Exception as e:
            logger.error(f"LLM chat_completion Error ({self.provider}): {str(e)}")
            raise
