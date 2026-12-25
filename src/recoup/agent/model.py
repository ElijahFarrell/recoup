"""Which chat model the agent runs on, chosen by the MODEL setting.

MODEL is `<provider>:<model>`:
- `gateway:anthropic/claude-haiku-5.5`: through Vercel AI Gateway, one key
  (AI_GATEWAY_API_KEY) for every provider; usage is billed to Vercel. The default.
- `anthropic:claude-opus-5-5`, `openai:...`, etc.: straight to that provider via
  LangChain's `init_chat_model`, with that provider's own key.

Switching providers is a config change. Nothing else in Recoup knows which model it runs.
"""

import os

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

GATEWAY_PROVIDER = "gateway"
GATEWAY_BASE_URL = "https://ai-gateway.vercel.sh/v1"

# The environment variable each provider's key lives in.
PROVIDER_KEY_ENV = {
    GATEWAY_PROVIDER: "AI_GATEWAY_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}


def provider_of(model_spec: str) -> str:
    return model_spec.split(":", 1)[0]


def missing_key_env(model_spec: str) -> str | None:
    """The env var this model needs but isn't set, or None if it's set (or unknown)."""
    key_env = PROVIDER_KEY_ENV.get(provider_of(model_spec))
    return key_env if key_env and not os.environ.get(key_env) else None


def resolve_model(model_spec: str) -> str | BaseChatModel:
    """Turn MODEL into what create_deep_agent accepts: a chat model, or a spec string it resolves itself."""
    if provider_of(model_spec) != GATEWAY_PROVIDER:
        return model_spec
    if key_env := missing_key_env(model_spec):
        raise RuntimeError(f"{key_env} is not set (needed for MODEL={model_spec}). Add it to .env.")
    # The gateway speaks the OpenAI Chat Completions API for every provider it routes to.
    return ChatOpenAI(
        model=model_spec.split(":", 1)[1],
        base_url=GATEWAY_BASE_URL,
        api_key=os.environ[PROVIDER_KEY_ENV[GATEWAY_PROVIDER]],
        # Every call on a case resends the prompt and conversation so far. Caching bills the
        # repeated part at the provider's cheaper cache-read rate.
        # With zeroDataRetention, the gateway only uses providers that keep nothing of what we send.
        extra_body={"providerOptions": {"gateway": {"caching": "auto", "zeroDataRetention": True}}},
    )
