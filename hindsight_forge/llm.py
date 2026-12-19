"""Chat models: Claude through the Anthropic API (`ANTHROPIC_API_KEY`), with LangChain's `ChatAnthropic`.

Sonnet 5.5 and Opus 5.5 reject forced tool choice (`tool_choice` "any" or "tool"), so
structured output uses the provider's native strict JSON schema (`ProviderStrategy`).
"""

from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from hindsight_forge.config import DEFAULT_MODEL


def get_model(model: str = DEFAULT_MODEL, **kwargs) -> ChatAnthropic:
    """A Claude chat model. `kwargs` go to `ChatAnthropic`.

    `max_tokens` defaults to 16k: the models' own default (128k) makes the SDK refuse
    non-streaming calls. Pass `streaming=True` to go higher.
    """
    kwargs.setdefault("max_tokens", 16_000)
    kwargs.setdefault("max_retries", 3)
    return ChatAnthropic(model=model, **kwargs)


# One-shot calls stream, so they may write long answers (a large feature's goal spec or tests): thinking
# counts toward max_tokens, and 16k cut a 10-fact spec short. 128k is the most Sonnet, Haiku and Opus 5.5
# accept; only the tokens produced are billed.
ONE_SHOT_MAX_TOKENS = 128_000


def ask[T: BaseModel](schema: type[T], prompt: str, model: str = DEFAULT_MODEL) -> T:
    """One structured call: the provider's strict JSON schema output."""
    agent = create_agent(get_model(model, max_tokens=ONE_SHOT_MAX_TOKENS, streaming=True), tools=[],
                         response_format=ProviderStrategy(schema, strict=True))
    return agent.invoke({"messages": [HumanMessage(prompt)]})["structured_response"]


def ask_text(prompt: str, model: str = DEFAULT_MODEL) -> str:
    return get_model(model, max_tokens=ONE_SHOT_MAX_TOKENS, streaming=True).invoke(prompt).text.strip()
