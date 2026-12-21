"""NEXUS - AI tool discovery and execution API."""

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi import Depends as RBACDepends
from pydantic import BaseModel, ConfigDict, Field

from app.api.permissions import require_permissions
from app.core.permissions import Permission
from app.tools.catalog import tool_registry
from app.tools.exceptions import (
    ToolExecutionError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolTimeoutError,
    ToolValidationError,
)
from app.tools.orchestrator import ToolOrchestrator
from app.tools.schemas import ToolDefinition, ToolResult
from app.tools.selector import ToolSelection

router = APIRouter(
    prefix="/api/v1/tools",
    tags=["AI Tools"],
)


ALLOWED_TOOLS = frozenset(
    {
        "financial_calculator",
    }
)


class ToolListResponse(BaseModel):
    """Available enterprise tools."""

    total: int
    tools: list[ToolDefinition]


class ToolDetailResponse(BaseModel):
    """Tool metadata and argument schemas."""

    definition: ToolDefinition
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class ToolExecutionRequest(BaseModel):
    """Natural-language tool execution request."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    instruction: str = Field(
        min_length=1,
        max_length=5000,
    )


class ToolExecutionResponse(BaseModel):
    """AI selection and tool execution response."""

    selection: ToolSelection
    result: ToolResult | None = None


@router.get(
    "",
    response_model=ToolListResponse,
    summary="List available AI tools",
    dependencies=[RBACDepends(require_permissions(Permission.LLM_EXECUTE))],
)
def list_tools() -> ToolListResponse:
    """Return enabled and permitted enterprise tools."""

    tools = [tool for tool in tool_registry.list_tools() if tool.name in ALLOWED_TOOLS]

    return ToolListResponse(
        total=len(tools),
        tools=tools,
    )


@router.post(
    "/execute",
    response_model=ToolExecutionResponse,
    summary="Execute an AI-selected tool",
    responses={
        400: {"description": "Invalid tool arguments"},
        403: {"description": "Tool permission denied"},
        502: {"description": "AI tool selection failed"},
        504: {"description": "Tool selection timed out"},
    },
    dependencies=[RBACDepends(require_permissions(Permission.LLM_EXECUTE))],
)
async def execute_tool(
    request: ToolExecutionRequest,
) -> ToolExecutionResponse:
    """Select and execute a permitted enterprise tool."""

    orchestrator = ToolOrchestrator(
        registry=tool_registry,
        allowed_tools=ALLOWED_TOOLS,
    )

    try:
        selection, result = await orchestrator.execute(request.instruction)

        return ToolExecutionResponse(
            selection=selection,
            result=result,
        )

    except ToolValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid or ambiguous tool arguments.",
        ) from exc

    except ToolPermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail="Tool execution is not permitted.",
        ) from exc

    except ToolTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Tool selection timed out.",
        ) from exc

    except ToolExecutionError as exc:
        raise HTTPException(
            status_code=502,
            detail="AI tool selection failed.",
        ) from exc


@router.get(
    "/{tool_name}",
    response_model=ToolDetailResponse,
    summary="Retrieve AI tool details",
    dependencies=[RBACDepends(require_permissions(Permission.LLM_EXECUTE))],
)
def get_tool(tool_name: str) -> ToolDetailResponse:
    """Retrieve metadata for a permitted tool."""

    if tool_name not in ALLOWED_TOOLS:
        raise HTTPException(
            status_code=404,
            detail="Tool not found.",
        )

    try:
        tool = tool_registry.get(tool_name)

    except ToolNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Tool not found.",
        ) from exc

    if not tool.definition.enabled:
        raise HTTPException(
            status_code=404,
            detail="Tool not found.",
        )

    return ToolDetailResponse(
        definition=tool.definition,
        input_schema=tool.input_schema.model_json_schema(),
        output_schema=tool.output_schema.model_json_schema(),
    )
