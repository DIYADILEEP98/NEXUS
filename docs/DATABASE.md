# NEXUS Database Architecture

## Overview

NEXUS uses PostgreSQL for persistent storage of AI agents,
task execution records and structured workflow data.

The database architecture supports transactional integrity,
role separation, automated migrations and connection pooling.

## Technology Stack

| Component | Technology |
|---|---|
| Database | PostgreSQL 17 |
| ORM | SQLAlchemy 2.x |
| Database Driver | pg8000 |
| Migrations | Alembic |
| Containerisation | Docker Compose |
| Configuration | Pydantic Settings |
| Testing | Pytest |

## Database Configuration

| Property | Value |
|---|---|
| Database | nexus_db |
| Schema | nexus |
| Default Host | 127.0.0.1 |
| Default Port | 5432 |
| Administrator | nexus_admin |
| Application User | nexus_user |

## Entity Relationship Diagram

```mermaid
erDiagram
    AGENTS o|--o{ TASKS : assigned

    AGENTS {
        UUID id PK
        VARCHAR name
        TEXT description
        VARCHAR agent_type
        VARCHAR status
        VARCHAR department
        VARCHAR model_provider
        VARCHAR model_name
        TEXT system_prompt
        FLOAT temperature
        INTEGER max_steps
        BOOLEAN requires_approval
        BOOLEAN is_archived
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    TASKS {
        UUID id PK
        VARCHAR title
        TEXT description
        VARCHAR status
        VARCHAR priority
        UUID agent_id FK
        JSONB input_data
        JSONB output_data
        INTEGER retry_count
        TEXT error_message
        TIMESTAMPTZ started_at
        TIMESTAMPTZ completed_at
        TIMESTAMPTZ created_at
        TIMESTAMPTZ updated_at
    }

    ALEMBIC_VERSION {
        VARCHAR version_num PK
    }
```

## Database Tables

### Agents

Stores AI agent configurations, model preferences,
execution limits and approval requirements.

Supported agent types include:

- Orchestrator
- Research
- Sales
- Finance
- Document
- Analytics
- Communication
- Support
- Validation
- Custom

### Tasks

Stores task assignments, priorities, execution states,
structured inputs, outputs and failure information.

Supported task statuses include:

| Status | Description |
|---|---|
| pending | Awaiting processing |
| queued | Waiting for execution |
| running | Currently executing |
| awaiting_approval | Requires human approval |
| completed | Successfully completed |
| failed | Execution failed |
| cancelled | Execution cancelled |

### Alembic Version

Tracks applied database migrations.

## Relationships

- An agent can have multiple tasks.
- A task can optionally reference one agent.
- The foreign key uses ON DELETE SET NULL.
- Removing an agent preserves its associated task records.

## Data Integrity

| Constraint | Validation |
|---|---|
| Agent name | Cannot be empty |
| Temperature | 0 to 2 |
| Maximum steps | 1 to 100 |
| Task title | Cannot be empty |
| Retry count | Greater than or equal to zero |
| Execution time | Completion cannot precede start |
| Agent status | Restricted to supported values |
| Task priority | Restricted to supported values |

## Database Permissions

The application uses a restricted PostgreSQL role.

| Permission | Application User |
|---|---|
| CONNECT | Allowed |
| Schema USAGE | Allowed |
| SELECT on application tables | Allowed |
| INSERT on application tables | Allowed |
| UPDATE on application tables | Allowed |
| DELETE | Restricted |
| TRUNCATE | Restricted |
| CREATE TABLE in nexus | Restricted |
| Administrative privileges | Restricted |

## Connection Pooling

| Configuration | Default |
|---|---:|
| Pool size | 5 |
| Maximum overflow | 10 |
| Pool timeout | 30 seconds |
| Connection recycle | 1800 seconds |
| Connection pre-ping | Enabled |

## Local Database Setup

### Prerequisites

- Python 3.14
- Docker Desktop
- Docker Compose
- Git

### Install Dependencies

```powershell
python -m pip install -r backend/requirements-dev.txt
```

### Configure Environment

For a fresh installation, copy `.env.example` to `.env`
and configure separate administrator and application passwords.

Never commit the `.env` file.

### Initialise Database

Run from the repository root.

```powershell
python scripts/setup_database.py
```

The setup script performs:

1. Docker Compose validation.
2. PostgreSQL startup.
3. Database role and schema initialization.
4. Database migrations.
5. Migration consistency checks.
6. Database connectivity verification.
7. Database integration testing.

## Database Migrations

Run the following commands from the backend directory.

### Apply migrations

```powershell
python -m alembic upgrade head
```

### Check current revision

```powershell
python -m alembic current
```

### Display migration history

```powershell
python -m alembic history
```

### Check schema consistency

```powershell
python -m alembic check
```

## Automated Testing

Run from the backend directory.

```powershell
python -m pytest -v
```

### Coverage Analysis

```powershell
python -m pytest --cov=app --cov-report=term-missing
```

## Health Monitoring

| Endpoint | Purpose |
|---|---|
| GET /health | Application availability |
| GET /ready | Database connectivity |

## Security Practices

- Separate administrative and application credentials.
- Environment-based credential management.
- Restricted application privileges.
- SQLAlchemy parameter binding.
- Database-level integrity constraints.
- Hidden SQL parameter values in error messages.
- Transaction rollback during integration testing.

## Planned Extensions

- Agent execution history
- Workflow persistence
- Human approval records
- Tool execution logs
- AI evaluation metrics
- Token usage and cost tracking
- Vector-based memory
- Audit logging
- Multi-tenant data isolation