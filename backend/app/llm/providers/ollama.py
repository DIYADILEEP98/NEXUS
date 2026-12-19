"""NEXUS - Local Ollama LLM provider."""

import json
from time import perf_counter
from typing import Any

import httpx

from app.llm.base import BaseLLMProvider
from app.llm.exceptions import (
    LLMConfigurationError,
    LLMError,
    LLMResponseError,
    LLMTimeoutError,
    ProviderUnavailableError,
)
from app.llm.financial_schema import (
    FinancialLLMRequest,
    FinancialRecommendations,
)
from app.llm.schemas import (
    LLMProviderName,
    LLMRequest,
    LLMResponse,
    TokenUsage,
)


class OllamaProvider(BaseLLMProvider):
    """Local AI inference through Ollama."""

    BASE_URL = "http://127.0.0.1:11434"

    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=120.0,
            trust_env=False,
            transport=transport,
        )

    @property
    def name(self) -> LLMProviderName:
        """Return the provider identifier."""
        return LLMProviderName.OLLAMA

    async def _request(
        self,
        method: str,
        endpoint: str,
        *,
        payload: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        """Execute an Ollama API request."""

        if self._client.is_closed:
            raise ProviderUnavailableError("Ollama provider is closed.")

        try:
            response = await self._client.request(
                method,
                endpoint,
                json=payload,
                timeout=timeout,
            )

        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama request timed out.") from exc

        except httpx.RequestError as exc:
            raise ProviderUnavailableError("Unable to connect to Ollama.") from exc

        if response.status_code == 404 and endpoint == "/api/chat":
            raise LLMConfigurationError(
                "Requested model was not found. Check ollama list."
            )

        if response.status_code >= 500:
            raise ProviderUnavailableError("Ollama server encountered an error.")

        if not response.is_success:
            raise LLMResponseError(f"Ollama returned HTTP {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMResponseError("Ollama returned invalid JSON.") from exc

        if not isinstance(data, dict) or "error" in data:
            raise LLMResponseError("Invalid Ollama response.")

        return data

    async def health_check(self) -> bool:
        """Check whether Ollama is available."""

        try:
            data = await self._request(
                "GET",
                "/api/version",
                timeout=5.0,
            )
            return bool(data.get("version"))

        except LLMError:
            return False

    async def list_models(self) -> list[str]:
        """Return installed model names."""

        data = await self._request("GET", "/api/tags")

        models = data.get("models")

        if not isinstance(models, list):
            raise LLMResponseError("Invalid model list.")

        return [
            model["name"]
            for model in models
            if isinstance(model, dict)
            and isinstance(model.get("name"), str)
            and model["name"]
        ]

    async def generate(
        self,
        request: LLMRequest,
    ) -> LLMResponse:
        """Generate an AI response."""

        if request.max_tokens >= 4096:
            raise LLMConfigurationError(
                "Output limit must be below the 4096-token context."
            )

        payload = {
            "model": request.model,
            "messages": [
                message.model_dump(mode="json") for message in request.messages
            ],
            "stream": False,
            "think": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
                "num_ctx": 4096,
            },
        }

        if isinstance(request, FinancialLLMRequest):
            payload["format"] = FinancialRecommendations.model_json_schema()
        elif request.json_mode:
            payload["format"] = "json"

        started = perf_counter()

        data = await self._request(
            "POST",
            "/api/chat",
            payload=payload,
            timeout=request.timeout_seconds,
        )

        latency_ms = round(
            (perf_counter() - started) * 1000,
            2,
        )

        message = data.get("message")

        if not isinstance(message, dict):
            raise LLMResponseError("Missing response message.")

        content = message.get("content")

        if not isinstance(content, str) or not content.strip():
            raise LLMResponseError("Empty AI response.")

        if data.get("done") is not True:
            raise LLMResponseError("Incomplete AI response.")

        if request.json_mode:
            try:
                json.loads(content)
            except json.JSONDecodeError as exc:
                raise LLMResponseError(
                    "Model returned invalid structured JSON."
                ) from exc

        try:
            usage = TokenUsage(
                input_tokens=data.get("prompt_eval_count", 0),
                output_tokens=data.get("eval_count", 0),
            )

            return LLMResponse(
                request_id=request.request_id,
                provider=self.name,
                model=data.get("model", request.model),
                content=content,
                usage=usage,
                finish_reason=data.get("done_reason"),
                latency_ms=latency_ms,
            )

        except ValueError as exc:
            raise LLMResponseError("Invalid response metadata.") from exc

    async def close(self) -> None:
        """Release HTTP connection resources."""

        if not self._client.is_closed:
            await self._client.aclose()
