"""Chat models: Claude through the Anthropic API or Vertex AI (HF_LLM_PROVIDER), with LangChain's `ChatAnthropic`.

Sonnet 5.5 and Opus 5.5 reject forced tool choice (`tool_choice` "any" or "tool"), so
structured output uses the provider's native strict JSON schema (`ProviderStrategy`). On Vertex an
organisation policy can block that feature for some models (Opus and Haiku 5.5 on our project);
`ask` then asks for the JSON in the prompt and validates it.
"""

import json
import logging
from functools import cached_property
from typing import Any

from anthropic import AnthropicVertex, AsyncAnthropicVertex
from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, ValidationError, model_validator

from hindsight_forge.config import (
    DEFAULT_MODEL,
    LLM_PROVIDER,
    VERTEX_LOCATION,
    VERTEX_PROJECT,
)

logger = logging.getLogger(__name__)


def vertex_project() -> str:
    """HF_VERTEX_PROJECT, or the application-default credentials' project."""
    if VERTEX_PROJECT:
        return VERTEX_PROJECT
    import google.auth

    project = google.auth.default()[1]
    if not project:
        raise RuntimeError("No GCP project: set HF_VERTEX_PROJECT or the credentials' quota project")
    return project


class ChatAnthropicVertex(ChatAnthropic):
    """`ChatAnthropic` over Vertex AI: the Anthropic SDK's Vertex clients, everything else inherited
    (tools, native structured output, thinking, streaming). Credentials: application-default."""

    project: str | None = None
    location: str = "global"

    @property
    def _llm_type(self) -> str:
        # "anthropic-chat" means the first-party API, the only one taking a top-level cache_control.
        return "anthropic-vertex-chat"

    @model_validator(mode="after")
    def _default_project(self) -> "ChatAnthropicVertex":
        if self.project is None:
            self.project = vertex_project()
        return self

    @cached_property
    def _vertex_client_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {"project_id": self.project, "region": self.location,
                                  "max_retries": self.max_retries, "default_headers": self.default_headers or {}}
        if self.default_request_timeout is None or self.default_request_timeout > 0:
            params["timeout"] = self.default_request_timeout
        return params

    @cached_property
    def _client(self) -> AnthropicVertex:
        return AnthropicVertex(**self._vertex_client_params)

    @cached_property
    def _async_client(self) -> AsyncAnthropicVertex:
        return AsyncAnthropicVertex(**self._vertex_client_params)


def get_model(model: str = DEFAULT_MODEL, **kwargs) -> ChatAnthropic:
    """A Claude chat model on the configured provider. `kwargs` go to `ChatAnthropic`.

    `max_tokens` defaults to 16k: the models' own default (128k) makes the SDK refuse
    non-streaming calls. Pass `streaming=True` to go higher.
    """
    kwargs.setdefault("max_tokens", 16_000)
    kwargs.setdefault("max_retries", 3)
    if LLM_PROVIDER == "vertex":
        return ChatAnthropicVertex(model=model, location=VERTEX_LOCATION, **kwargs)
    return ChatAnthropic(model=model, **kwargs)


# One-shot calls stream, so they may write long answers (a large feature's goal spec or tests): thinking
# counts toward max_tokens, and 16k cut a 10-fact spec short. 128k is the most Sonnet, Haiku and Opus 5.5
# accept; only the tokens produced are billed.
ONE_SHOT_MAX_TOKENS = 128_000


# Models whose native structured output Vertex refused (organisation policy), found on first use.
_NO_STRUCTURED_OUTPUT: set[str] = set()


def ask[T: BaseModel](schema: type[T], prompt: str, model: str = DEFAULT_MODEL) -> T:
    """One structured call: the provider's strict JSON schema output, or the JSON asked for in the
    prompt where Vertex blocks that feature for the model."""
    if model in _NO_STRUCTURED_OUTPUT:
        return _ask_json(schema, prompt, model)
    agent = create_agent(get_model(model, max_tokens=ONE_SHOT_MAX_TOKENS, streaming=True), tools=[],
                         response_format=ProviderStrategy(schema, strict=True))
    try:
        return agent.invoke({"messages": [HumanMessage(prompt)]})["structured_response"]
    except Exception as e:
        if LLM_PROVIDER != "vertex" or "structured_outputs" not in str(e):
            raise
        logger.warning(f"Vertex blocks structured output for {model}; asking for the JSON in the prompt")
        _NO_STRUCTURED_OUTPUT.add(model)
        return _ask_json(schema, prompt, model)


def _ask_json[T: BaseModel](schema: type[T], prompt: str, model: str) -> T:
    """The JSON object asked for in the prompt and validated against `schema`; one retry with the error."""
    request = (f"{prompt}\n\nReply with only a JSON object that matches this JSON schema, with no other "
               f"text:\n{json.dumps(schema.model_json_schema())}")
    reply = ask_text(request, model)
    try:
        return schema.model_validate_json(_json_object(reply))
    except (ValidationError, ValueError) as e:
        retry = f"{request}\n\nYour previous reply was not valid ({str(e)[:500]}). Reply again with only the JSON object."
        return schema.model_validate_json(_json_object(ask_text(retry, model)))


def _json_object(text: str) -> str:
    """The outermost {...} of a reply, without code fences or surrounding text."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return text[start:end + 1]


def ask_text(prompt: str, model: str = DEFAULT_MODEL) -> str:
    return get_model(model, max_tokens=ONE_SHOT_MAX_TOKENS, streaming=True).invoke(prompt).text.strip()
