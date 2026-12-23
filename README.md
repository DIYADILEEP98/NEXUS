<div align="center">

# NEXUS

### Autonomous Enterprise AI Agent Platform

Investigate an invoice, ask a question about a policy or monitor the API from an AI client.

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-red)
![Status](https://img.shields.io/badge/Status-In%20Development-orange)

[API guide](#what-you-can-run) · [Quick start](#getting-started) · [MCP server](integrations/mcp_server/) · [n8n workflows](integrations/n8n/) · [Case study](docs/NEXUS_CASE_STUDY.md)

</div>

## What you can run

NEXUS is a local development project built around FastAPI, PostgreSQL and a Next.js interface. The backend supports agent and task management, Ollama generation, document retrieval and invoice checks. The links below go directly to the implementation and tests.

| Capability | Entry point | Evidence |
| --- | --- | --- |
| Manage agents and tasks | [Agents](backend/app/api/v1/agents.py), [tasks](backend/app/api/v1/tasks.py) and [task execution](backend/app/api/v1/execution.py) | [API tests](backend/tests/test_agent_api.py) and [isolation tests](backend/tests/test_agent_isolation.py) |
| Generate text with a local model | [Ollama provider](backend/app/llm/providers/ollama.py) and [LLM routes](backend/app/api/v1/llm.py) | [LLM API tests](backend/tests/test_llm_api.py) |
| Select a tool for a request | [Tool orchestrator](backend/app/tools/orchestrator.py) and [financial calculator](backend/app/tools/finance/calculator.py) | [Orchestrator tests](backend/tests/test_tool_orchestrator.py) |
| Ask a question with citations | [Retrieval API](backend/app/api/v1/rag.py) and [knowledge search](backend/app/api/v1/knowledge.py) | [Answer tests](backend/tests/test_rag_answer_engine.py) and [evaluation script](scripts/evaluate_rag.py) |
| Review a batch of invoices | [Invoice upload](backend/app/api/v1/invoice_batch.py) and [OCR](backend/app/api/v1/ocr.py) | [Batch tests](backend/tests/test_invoice_batch_api.py) and [audit tests](backend/tests/test_invoice_audit.py) |
| Explore financial data | [Forecasting](backend/app/api/v1/finance_forecast.py) and [finance copilot](backend/app/api/v1/finance_copilot.py) | [Synthetic dataset generator](scripts/generate_finance_dataset.py) |
| Use the web interface | [Agents](frontend/src/app/agents/page.tsx), [tasks](frontend/src/app/tasks/page.tsx), [knowledge](frontend/src/app/knowledge/page.tsx) and [evaluations](frontend/src/app/evaluations/page.tsx) | [Frontend project](frontend/) |

## Try the integrations

**MCP.** Launch the [Python stdio server](integrations/mcp_server/) to check API health, inspect database readiness or reconcile invoice amounts. Its protocol test runs locally without Gmail, PostgreSQL or a model. The invoice tool uses integer arithmetic and cannot approve payments.

**n8n.** The [monitoring examples](integrations/n8n/) include a reconstructed five-minute Gmail alert workflow and a separate header-authenticated webhook for on-demand checks. Import them unpublished and supply credentials locally.

[![Original n8n canvas showing the healthy branch skipping email](integrations/n8n/canvas.webp)](integrations/n8n/)

## Architecture

```mermaid
flowchart LR
    UI["Next.js"] --> API["FastAPI"]
    MCP["MCP client via stdio server"] -->|Health and readiness| API
    N["n8n schedule or webhook"] -->|Health| API
    N -->|Scheduled check fails| G["Gmail"]
    API --> DB["PostgreSQL"]
    API --> AI["Ollama"]
    API --> T["Tools and document retrieval"]
```

The [first public commit](https://github.com/DIYADILEEP98/NEXUS/commit/89b1c96eb4cd24de7b58944bdaae9d81f9c4ffdb) dates to **18 December 2026**. The project is under active development. Multi-agent coordination across external systems and production deployment remain future work.

## Getting Started

### Prerequisites

- Python 3.14
- Git
- Docker Desktop with Docker Compose
- An available local PostgreSQL port (5432)

The following instructions use Windows PowerShell.

### 1. Clone the Repository

```powershell
git clone https://github.com/DIYADILEEP98/NEXUS.git
Set-Location NEXUS
```

### 2. Create a Virtual Environment

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```powershell
python -m pip install -r backend/requirements-dev.txt
```

### 4. Configure Environment Variables

For a fresh installation:

```powershell
Copy-Item .env.example .env
```

Generate separate database passwords:

```powershell
python -c "import secrets; from dotenv import set_key; set_key('.env','POSTGRES_PASSWORD',secrets.token_urlsafe(32)); set_key('.env','DB_PASSWORD',secrets.token_urlsafe(32))"
```

Do not regenerate credentials for an existing database volume
without coordinating the database password change.

Never commit the `.env` file.

### 5. Initialise the Database

Ensure Docker Desktop is running.

```powershell
python scripts/setup_database.py
```

The setup script automates:

- Docker Compose validation
- PostgreSQL startup
- Database role initialization
- Schema configuration
- Database migrations
- Permission verification
- Database integration testing

### 6. Start the Backend

```powershell
Set-Location backend
```

```powershell
python -m uvicorn app.main:app --reload
```

The application will be available at:

http://127.0.0.1:8000

---

## API Documentation

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Application information |
| `/health` | GET | Application health |
| `/ready` | GET | Database readiness |
| `/docs` | GET | Swagger UI |
| `/redoc` | GET | ReDoc documentation |

### Selected business routes

Open [/docs](http://127.0.0.1:8000/docs) on the running server for the request schemas and authentication requirements. Protected routes require a NEXUS account and the corresponding permissions. Generation requires a configured Ollama model. Retrieval also needs indexed documents.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/agents` | List agents |
| POST | `/api/v1/tasks/{task_id}/execute` | Run an assigned task |
| GET | `/api/v1/llm/models` | List local models |
| POST | `/api/v1/llm/generate` | Generate text |
| POST | `/api/v1/tools/execute` | Select and run an allowed tool |
| POST | `/api/v1/rag/ask` | Ask a knowledge question |
| POST | `/api/v1/invoices/batch-upload` | Submit an invoice batch |

### Example Readiness Response

```json
{
  "status": "ready",
  "service": "NEXUS",
  "version": "0.1.0",
  "components": {
    "api": "healthy",
    "database": "connected"
  }
}
```

---

## Database Architecture

NEXUS uses a dedicated PostgreSQL schema with separate
administrative and application roles.

Key capabilities include:

- UUID primary keys
- Relational data modelling
- JSONB structured data storage
- Database-level validation
- Configurable connection pooling
- Transaction management
- Version-controlled migrations
- Restricted application privileges

See the [Database Architecture Documentation](docs/DATABASE.md)
for the complete entity relationship diagram and configuration.

---

## Testing and Code Quality

Run the following commands from the backend directory.

### Automated Tests

```powershell
python -m pytest -v
```

### Test Coverage

```powershell
python -m pytest --cov=app --cov-report=term-missing
```

### Code Quality

```powershell
python -m ruff check app tests
```

### Formatting Verification

```powershell
python -m ruff format --check app tests
```

### Migration Verification

```powershell
python -m alembic check
```

---

## Engineering Principles

- Modular architecture
- Reproducible development environments
- Separation of concerns
- Least-privilege database access
- Human oversight for sensitive actions
- Automated testing
- Observable AI execution
- Extensible integrations

## Contributing

NEXUS is being developed with community contributions in mind.

Planned contribution areas include:

- AI provider integrations
- Agent tools
- Enterprise connectors
- Workflow templates
- Evaluation frameworks
- Documentation
- Automated testing

Contribution guidelines will be published as the project matures.

## License

An open-source license will be selected before public release.

---

<div align="center">

**NEXUS — Autonomous Enterprise AI Agent Platform**

</div>
