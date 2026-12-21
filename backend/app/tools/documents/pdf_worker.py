"""NEXUS - Isolated PDF processing worker."""

import asyncio
import json
import sys

from app.tools.catalog import tool_registry
from app.tools.executor import ToolExecutionEngine
from app.tools.schemas import ToolCall


async def main() -> None:
    """Execute PDF extraction."""

    arguments = json.loads(sys.stdin.buffer.read())

    engine = ToolExecutionEngine(
        registry=tool_registry,
        allowed_tools=frozenset({"pdf_extractor"}),
    )

    request = ToolCall(
        tool_name="pdf_extractor",
        arguments=arguments,
    )

    result = await engine.execute(request)

    response = {
        "status": result.status.value,
        "latency_ms": result.latency_ms,
        "output": result.output,
    }

    sys.stdout.buffer.write(json.dumps(response, ensure_ascii=True).encode("utf-8"))


if __name__ == "__main__":
    asyncio.run(main())
