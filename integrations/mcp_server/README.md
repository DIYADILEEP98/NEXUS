# NEXUS tools over MCP

Ask an MCP client “Is the API running, and can it reach PostgreSQL?” The two answers can differ. The server uses standard input and output, opens no listening port and takes no API credentials.

| Tool | Data source |
| --- | --- |
| `nexus_health` | GET `http://127.0.0.1:8000/health` |
| `nexus_readiness` | GET `http://127.0.0.1:8000/ready`, checking the database component |
| `check_invoice` | Local arithmetic only. Supply subtotal, tax and reported total in the same currency's minor units. No fees, credits or discounts. |

From this directory with Python 3.12 in a dedicated virtual environment:

```sh
python -m pip install -r requirements.txt
python -m unittest -v
```

The tests launch a real stdio client and server, discover the tools and submit two invoice totals. HTTP tests use mock responses. Start the NEXUS backend separately to run live health checks.

For a desktop client that supports the following configuration, replace both paths with absolute paths on your machine. On Windows use forward slashes and the environment's `Scripts/python.exe`.

```json
{
  "mcpServers": {
    "nexus": {
      "command": "/absolute/path/to/venv/bin/python",
      "args": ["/absolute/path/to/NEXUS/integrations/mcp_server/server.py"]
    }
  }
}
```

Try asking the client to call `check_invoice` with `subtotal_minor=10000`, `tax_minor=500` and `total_minor=10499`. The expected total is 10500, so the difference is −1 and the invoice needs review. No records are written or approved.
