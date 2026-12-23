import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import server


class TestBridge(unittest.IsolatedAsyncioTestCase):
    async def test_protocol(self):
        params = StdioServerParameters(command=sys.executable,
                                       args=[str(Path(server.__file__).resolve())])
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = await session.list_tools()
                self.assertEqual({t.name for t in tools.tools},
                                 {"nexus_health", "nexus_readiness", "check_invoice"})
                for total, flagged in [(10500, False), (10499, True)]:
                    result = await session.call_tool("check_invoice", {
                        "subtotal_minor": 10000, "tax_minor": 500, "total_minor": total})
                    self.assertFalse(result.isError)
                    self.assertEqual(result.structuredContent["needs_review"], flagged)

    async def test_probes(self):
        with patch.object(httpx.AsyncClient, "get", new_callable=AsyncMock) as get:
            get.return_value = httpx.Response(200, json={"status": "healthy"})
            self.assertTrue((await server.nexus_health())["ok"])
            get.assert_awaited_once_with("http://127.0.0.1:8000/health")
            self.assertFalse((await server.nexus_readiness())["ok"])
            get.return_value = httpx.Response(200, json={
                "status": "ready", "components": {"database": "connected"}})
            self.assertTrue((await server.nexus_readiness())["ok"])
            for response in [httpx.Response(503), httpx.Response(200, text="bad")]:
                get.return_value = response
                self.assertFalse((await server.nexus_readiness())["ok"])
            get.side_effect = httpx.ConnectError("offline")
            self.assertFalse((await server.nexus_health())["ok"])

    def test_invalid_invoice(self):
        with self.assertRaises(ValueError):
            server.check_invoice(0, -1, 0)
