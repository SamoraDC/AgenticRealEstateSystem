"""Models with a free tier, in the order they are tried.

A model is written as ``provider:model``. Only providers with a key take part in the chain, and
``LLM_CHAIN`` replaces the whole order without touching the code.
"""

import logging

from pydantic_ai.models import Model
from pydantic_ai.models.cloudflare import CloudflareChatModel
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.groq import GroqModel
from pydantic_ai.models.ollama import OllamaModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.cloudflare import CloudflareProvider
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.groq import GroqProvider
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.settings import ModelSettings

from config import Settings

logger = logging.getLogger(__name__)

# Best answers first, then the largest daily allowances. Each Groq model has its own quota.
DEFAULT_CHAIN = (
    "groq:openai/gpt-oss-120b",
    "google:gemini-3.5-flash-lite",
    "groq:qwen/qwen3.8-27b",
    "groq:openai/gpt-oss-20b",
    "cloudflare:@cf/zai-org/glm-4.7-flash",
    "openrouter:openrouter/free",
    "nvidia:openai/gpt-oss-120b",
)

PROVIDERS = ("groq", "google", "openrouter", "cloudflare", "nvidia", "ollama")

# These can answer without reasoning first. The others reason as little as possible.
_NO_REASONING = ("groq:qwen/", "cloudflare:", "ollama:")

_NVIDIA_URL = "https://integrate.api.nvidia.com/v1"


def _model_settings(spec: str, settings: Settings) -> ModelSettings:
    """Return the request settings of one model.

    The provider SDK must not retry: a retry spends the same small quota, and the next model of
    the chain is a better use of the customer's time. Reasoning counts in ``max_tokens``, so a
    long one could leave no room for the answer.
    """
    return ModelSettings(
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        max_retries=0,
        thinking=False if spec.startswith(_NO_REASONING) else "low",
    )


def seconds_allowed(spec: str, settings: Settings) -> float:
    """Return how long one request may take. Local models are slower than hosted ones."""
    if spec.startswith("ollama:"):
        return max(60, settings.llm_timeout_seconds)
    return settings.llm_timeout_seconds


def build_model(spec: str, settings: Settings) -> Model | None:
    """Create the model of a chain entry, or return None if its provider has no key."""
    provider, _, name = spec.partition(":")
    if provider not in PROVIDERS or not name:
        raise ValueError(
            f"Invalid model {spec!r} in LLM_CHAIN. Use provider:model, "
            f"with one of these providers: {', '.join(PROVIDERS)}."
        )
    options = _model_settings(spec, settings)
    if provider == "groq" and settings.groq_api_key:
        return GroqModel(
            name, provider=GroqProvider(api_key=settings.groq_api_key), settings=options
        )
    if provider == "google" and settings.google_api_key:
        return GoogleModel(
            name, provider=GoogleProvider(api_key=settings.google_api_key), settings=options
        )
    if provider == "openrouter" and settings.openrouter_api_key:
        return OpenRouterModel(
            name, provider=OpenRouterProvider(api_key=settings.openrouter_api_key), settings=options
        )
    if provider == "cloudflare" and settings.cloudflare_api_token:
        if not settings.cloudflare_account_id:
            logger.warning("Cloudflare needs CLOUDFLARE_ACCOUNT_ID besides the token")
            return None
        return CloudflareChatModel(
            name,
            provider=CloudflareProvider(
                api_key=settings.cloudflare_api_token,
                account_id=settings.cloudflare_account_id,
            ),
            # The library assumes the least of a model that it does not list, and would not even
            # send a request with tools. Cloudflare documents the tools and the switch of GLM.
            profile=OpenAIModelProfile(
                supports_tools=True,
                supports_thinking="glm" in name,
                openai_chat_thinking_false_body={
                    "chat_template_kwargs": {"enable_thinking": False}
                },
            ),
            settings=options,
        )
    if provider == "nvidia" and settings.nvidia_api_key:
        return OpenAIChatModel(
            name,
            provider=OpenAICompatibleProvider(
                "nvidia", base_url=_NVIDIA_URL, api_key=settings.nvidia_api_key
            ),
            profile=OpenAIModelProfile(
                supports_thinking="gpt-oss" in name,
                openai_supports_strict_tool_definition=False,
                openai_chat_supports_max_completion_tokens=False,
            ),
            settings=options,
        )
    if provider == "ollama" and settings.ollama_base_url:
        url = settings.ollama_base_url.rstrip("/").removesuffix("/v1") + "/v1"
        return OllamaModel(name, provider=OllamaProvider(base_url=url), settings=options)
    return None


def chain_specs(settings: Settings) -> list[str]:
    """Return the configured order. Ollama, when present, is the last resort before offline."""
    if settings.llm_chain:
        return list(dict.fromkeys(settings.llm_chain))
    return [*DEFAULT_CHAIN, f"ollama:{settings.ollama_model}"]
