"""Local, read-only MCP tools. Credentials and remote targets are deliberately unsupported."""
import httpx
from mcp.server.fastmcp import FastMCP

app = FastMCP("NEXUS")


async def probe(path: str, expected: str) -> dict[str, object]:
    try:
        async with httpx.AsyncClient(timeout=4, trust_env=False) as client:
            response = await client.get("http://127.0.0.1:8000" + path)
        if response.status_code != 200:
            return {"ok": False, "http_status": response.status_code}
        body = response.json()
        if not isinstance(body, dict) or body.get("status") != expected:
            return {"ok": False, "reason": "unexpected response"}
        if path == "/ready":
            components = body.get("components")
            if not isinstance(components, dict) or components.get("database") != "connected":
                return {"ok": False, "reason": "database unavailable"}
        return {"ok": True, "status": expected}
    except httpx.HTTPError:
        return {"ok": False, "reason": "connection failed"}
    except ValueError:
        return {"ok": False, "reason": "invalid JSON"}


@app.tool()
async def nexus_health() -> dict[str, object]:
    """Check whether the local NEXUS API responds. Does not test PostgreSQL."""
    return await probe("/health", "healthy")


@app.tool()
async def nexus_readiness() -> dict[str, object]:
    """Check the local NEXUS readiness endpoint, including PostgreSQL connectivity."""
    return await probe("/ready", "ready")


@app.tool()
def check_invoice(subtotal_minor: int, tax_minor: int, total_minor: int) -> dict[str, object]:
    """Check one invoice in integer minor units of one currency, excluding discounts and fees."""
    if min(subtotal_minor, tax_minor, total_minor) < 0:
        raise ValueError("Use non-negative values")
    expected = subtotal_minor + tax_minor
    return {"expected_minor": expected, "difference_minor": total_minor - expected,
            "needs_review": total_minor != expected}


if __name__ == "__main__":
    app.run(transport="stdio")
