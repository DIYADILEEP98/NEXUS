<div align="center">

# NEXUS

### Autonomous Enterprise AI Agent Platform

An open-source-oriented platform for building, orchestrating
and monitoring intelligent business automation workflows.

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-red)
![Status](https://img.shields.io/badge/Status-In%20Development-orange)

[Overview](#overview) •
[Architecture](#system-architecture) •
[Installation](#getting-started) •
[API](#api-documentation) •
[Roadmap](#development-roadmap)

</div>

---

## Overview

NEXUS is a modular AI agent platform under active development
for enterprise automation, intelligent decision support and
cross-functional business workflows.

The project aims to provide reusable infrastructure for
developing AI agents that interact with business applications,
databases, external APIs and human approval processes.

### Target Use Cases

- Autonomous business research
- B2B sales intelligence
- Financial reporting and analysis
- Document intelligence
- Enterprise knowledge retrieval
- Intelligent workflow automation
- Operational anomaly detection
- Human-in-the-loop decision support

## Current Implementation

| Feature | Status |
|---|---|
| FastAPI backend | Implemented |
| Environment configuration | Implemented |
| PostgreSQL persistence infrastructure | Implemented |
| Docker Compose infrastructure | Implemented |
| SQLAlchemy ORM | Implemented |
| Database migrations | Implemented |
| Agent and task data models | Implemented |
| Database role separation | Implemented |
| Automated database setup | Implemented |
| Health and readiness endpoints | Implemented |
| Database integration tests | Implemented |
| Agent management APIs | Planned |
| LLM integration | Planned |
| Multi-agent orchestration | Planned |
| Enterprise dashboard | Planned |

---

## System Architecture

### Current Architecture

```mermaid
flowchart TD
    A[API Client] --> B[FastAPI Backend]

    B --> C[Application Configuration]
    B --> D[Health and Readiness API]

    D --> E[Database Dependency]
    E --> F[SQLAlchemy Session Factory]

    G[Agent and Task Models] --> H[SQLAlchemy ORM]
    H --> F

    F --> I[Connection Pool]
    I --> J[pg8000 Driver]
    J --> K[(PostgreSQL)]

    L[Alembic Migrations] --> K
    M[Database Bootstrap] --> K

    N[Automated Tests] --> B
    N --> H
```

### Planned AI Architecture

```mermaid
flowchart TD
    A[User Request] --> B[API Gateway]
    B --> C[Agent Orchestrator]

    C --> D[Research Agent]
    C --> E[Finance Agent]
    C --> F[Document Agent]
    C --> G[Custom Agent]

    D --> H[Tool Execution Layer]
    E --> H
    F --> H
    G --> H

    H --> I{Approval Required?}

    I -->|Yes| J[Human Review]
    I -->|No| K[Execute Action]

    J -->|Approved| K
    J -->|Rejected| L[Cancel Action]

    K --> M[Result Validation]
    M --> N[Memory and Audit Storage]

    C --> O[LLM Provider Layer]
    C --> P[Knowledge Retrieval]
```

---

## Technology Stack

### Implemented

| Category | Technology |
|---|---|
| Programming Language | Python |
| Backend Framework | FastAPI |
| Application Server | Uvicorn |
| Data Validation | Pydantic |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database Driver | pg8000 |
| Schema Migrations | Alembic |
| Containerisation | Docker Compose |
| Testing | Pytest |
| Coverage | pytest-cov |
| Code Quality | Ruff |
| Version Control | Git |

### Planned Technologies

| Category | Technology |
|---|---|
| Agent Orchestration | LangGraph |
| LLM Providers | OpenAI, Anthropic, Ollama |
| Vector Search | pgvector |
| Background Processing | Celery and Redis |
| Frontend | Next.js and TypeScript |
| Observability | OpenTelemetry |
| Monitoring | Prometheus and Grafana |
| Enterprise Integration | Microsoft Graph |
| Workflow Integration | n8n |
| CI/CD | GitHub Actions |

---

## Repository Structure

```text
NEXUS/
├── .github/
├── backend/
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── agents/
│   │   ├── api/
│   │   ├── core/
│   │   ├── database/
│   │   ├── evaluation/
│   │   ├── integrations/
│   │   ├── llm/
│   │   ├── memory/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── tools/
│   │   ├── workflows/
│   │   └── main.py
│   ├── tests/
│   ├── alembic.ini
│   ├── requirements.txt
│   └── requirements-dev.txt
├── deployment/
│   └── database/
│       └── bootstrap.sql
├── docs/
│   └── DATABASE.md
├── examples/
├── frontend/
├── scripts/
│   ├── bootstrap_database.py
│   ├── check_database.py
│   └── setup_database.py
├── .env.example
├── .gitignore
├── compose.yaml
└── README.md
```

Some directories are reserved for upcoming development stages.

---

## Getting Started

### Prerequisites

- Python 3.14
- Git
- Docker Desktop with Docker Compose
- An available local PostgreSQL port (5432)

The following instructions use Windows PowerShell.

### 1. Clone the Repository

Once the repository is published:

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

## Development Roadmap

### Phase 1 - Backend Foundation

- [x] Modular repository architecture
- [x] FastAPI application
- [x] Environment configuration
- [x] Application health endpoints
- [x] Automated API testing

### Phase 2 - Database Infrastructure

- [x] PostgreSQL integration
- [x] Docker Compose
- [x] SQLAlchemy ORM
- [x] Alembic migrations
- [x] Agent and task models
- [x] Database permissions
- [x] Automated database setup
- [x] Database integration testing

### Phase 3 - Agent and Task Management

- [ ] Request and response schemas
- [ ] Repository layer
- [ ] Business service layer
- [ ] Agent management APIs
- [ ] Task management APIs
- [ ] Pagination and filtering
- [ ] API integration testing

### Phase 4 - Generative AI Integration

- [ ] Provider abstraction
- [ ] Structured LLM responses
- [ ] Prompt management
- [ ] Token usage tracking
- [ ] Cost monitoring
- [ ] Local model support

### Phase 5 - Agent Execution Engine

- [ ] Autonomous task execution
- [ ] Tool registration
- [ ] Function calling
- [ ] Execution limits
- [ ] Retry mechanisms
- [ ] Human approval workflows
- [ ] Execution history

### Phase 6 - Multi-Agent Orchestration

- [ ] Stateful workflows
- [ ] Agent coordination
- [ ] Task decomposition
- [ ] Conditional routing
- [ ] Parallel execution
- [ ] Workflow checkpointing

### Phase 7 - Knowledge and Memory

- [ ] Document ingestion
- [ ] Embedding generation
- [ ] Vector database integration
- [ ] Retrieval-augmented generation
- [ ] Hybrid search
- [ ] Source attribution

### Phase 8 - Enterprise Automation

- [ ] Sales intelligence
- [ ] Financial intelligence
- [ ] Document processing
- [ ] Microsoft 365 integration
- [ ] ERP connectors
- [ ] Workflow automation

### Phase 9 - Security and Observability

- [ ] Authentication and authorization
- [ ] Role-based access control
- [ ] Audit logging
- [ ] Agent evaluation
- [ ] Distributed tracing
- [ ] Performance monitoring

### Phase 10 - Platform and Deployment

- [ ] Web dashboard
- [ ] Agent configuration interface
- [ ] Workflow visualization
- [ ] Real-time execution monitoring
- [ ] Continuous integration
- [ ] Containerised deployment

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

## Project Status

NEXUS is currently under active development.

The backend and database foundations are implemented.
AI execution, authentication, enterprise integrations and
the frontend remain under development.

The application is intended for local development at this stage.

## License

An open-source license will be selected before public release.

---

<div align="center">

**NEXUS — Autonomous Enterprise AI Agent Platform**

</div>