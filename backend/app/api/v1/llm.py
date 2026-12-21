"""NEXUS - AI generation REST API."""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi import Depends as RBACDepends
from pydantic import BaseModel

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.llm.exceptions import (
    LLMConfigurationError,
    LLMError,
    LLMResponseError,
    LLMTimeoutError,
    ProviderUnavailableError,
)
from app.llm.providers.ollama import OllamaProvider
from app.llm.schemas import LLMRequest, LLMResponse

router = APIRouter(
    prefix="/api/v1/llm",
    tags=["AI Models"],
)


class LLMHealthResponse(BaseModel):
    """Provider health information."""

    provider: str
    status: str
    available: bool


class ModelListResponse(BaseModel):
    """Installed AI models."""

    provider: str
    models: list[str]
    total: int


async def get_llm_provider() -> AsyncGenerator[OllamaProvider]:
    """Provide an Ollama connection."""

    provider = OllamaProvider()

    try:
        yield provider
    finally:
        await provider.close()


ProviderDependency = Annotated[
    OllamaProvider,
    Depends(get_llm_provider),
]


@router.get(
    "/health",
    response_model=LLMHealthResponse,
    summary="Check AI provider health",
    responses={
        503: {"model": LLMHealthResponse, "description": "AI provider unavailable"}
    },
    dependencies=[RBACDepends(require_permissions(Permission.LLM_EXECUTE))],
)
async def check_llm_health(
    response: Response,
    provider: ProviderDependency,
) -> LLMHealthResponse:
    """Check local Ollama availability."""

    available = await provider.health_check()

    if not available:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return LLMHealthResponse(
        provider=provider.name.value,
        status="healthy" if available else "unavailable",
        available=available,
    )


@router.get(
    "/models",
    response_model=ModelListResponse,
    summary="List installed AI models",
    dependencies=[RBACDepends(require_permissions(Permission.LLM_EXECUTE))],
)
async def list_models(
    provider: ProviderDependency,
) -> ModelListResponse:
    """Retrieve available local AI models."""

    try:
        models = await provider.list_models()

    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Model discovery timed out.",
        ) from exc

    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="AI provider unavailable.",
        ) from exc

    except LLMError as exc:
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve AI models.",
        ) from exc

    return ModelListResponse(
        provider=provider.name.value,
        models=models,
        total=len(models),
    )


@router.post(
    "/generate",
    response_model=LLMResponse,
    summary="Generate an AI response",
    responses={
        400: {"description": "Invalid model configuration"},
        502: {"description": "Invalid AI response"},
        503: {"description": "AI provider unavailable"},
        504: {"description": "AI generation timed out"},
    },
    dependencies=[RBACDepends(require_permissions(Permission.LLM_EXECUTE))],
)
async def generate_response(
    request: LLMRequest,
    provider: ProviderDependency,
) -> LLMResponse:
    """Generate a response using a local AI model."""

    try:
        installed_models = await provider.list_models()

        if request.model not in installed_models:
            raise HTTPException(
                status_code=400,
                detail="Requested model is not installed.",
            )

        return await provider.generate(request)

    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid model configuration.",
        ) from exc

    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="AI generation timed out.",
        ) from exc

    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail="AI provider unavailable.",
        ) from exc

    except LLMResponseError as exc:
        raise HTTPException(
            status_code=502,
            detail="Invalid response from AI provider.",
        ) from exc

    except LLMError as exc:
        raise HTTPException(
            status_code=502,
            detail="AI generation failed.",
        ) from exc
