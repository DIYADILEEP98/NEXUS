"""NEXUS - AI-powered task execution service."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.task_exceptions import (
    InvalidTaskStateError,
    TaskAssignmentError,
)
from app.llm.prompts.library import prompt_registry
from app.models.enums import TaskStatus
from app.schemas.task import TaskResponse
from app.services.execution_engine import (
    AIExecutionEngine,
    ExecutionInput,
    ExecutionResult,
)
from app.services.task_lifecycle import TaskLifecycleService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExecutionSnapshot:
    """Capture the identity of a running task attempt."""

    task_id: UUID
    agent_id: UUID
    retry_count: int
    started_at: datetime | None
    requires_approval: bool
    execution: ExecutionInput


class TaskExecutionService(TaskLifecycleService):
    """Execute AI tasks with transactional state management."""

    def __init__(self, db: Session) -> None:
        super().__init__(db)
        self._session = db

    def _prepare_execution(
        self,
        task_id: UUID,
    ) -> ExecutionSnapshot:
        """Validate and claim a queued task."""

        with self._transaction():
            task = self._get_task(
                task_id,
                lock=True,
            )

            if task.status != TaskStatus.QUEUED:
                raise InvalidTaskStateError("Only queued tasks can be executed.")

            agent = self._validate_execution_agent(task)

            provider = (agent.model_provider or "ollama").strip().lower()

            if provider != "ollama":
                raise ValueError("Only Ollama is currently supported.")

            data = task.input_data

            if not isinstance(data, dict):
                raise ValueError("Task input_data must be a JSON object.")

            prompt_name = data.get("prompt_name")
            variables = data.get("variables")

            if not isinstance(prompt_name, str):
                raise ValueError("A prompt_name is required.")

            if not isinstance(variables, dict):
                raise ValueError("Prompt variables must be a JSON object.")

            execution = ExecutionInput(
                prompt_name=prompt_name,
                prompt_version=data.get("prompt_version"),
                variables=variables,
                model=agent.model_name or "qwen3:4b",
                temperature=agent.temperature,
                max_tokens=1024,
                timeout_seconds=180,
            )

            template = prompt_registry.get(
                execution.prompt_name,
                execution.prompt_version,
            )

            # Validate before changing task status.
            template.render(execution.variables)

            execution = execution.model_copy(
                update={"prompt_version": template.version}
            )

            self._validate_transition(
                task,
                TaskStatus.RUNNING,
            )

            running = self.repository.mark_running(task)

            self._session.flush()

            snapshot = ExecutionSnapshot(
                task_id=running.id,
                agent_id=agent.id,
                retry_count=running.retry_count,
                started_at=running.started_at,
                requires_approval=agent.requires_approval,
                execution=execution,
            )

        return snapshot

    async def _run_inference(
        self,
        execution: ExecutionInput,
    ) -> ExecutionResult:
        """Run AI inference outside database transactions."""

        async with AIExecutionEngine() as engine:
            return await engine.execute(execution)

    def _get_current_attempt(
        self,
        snapshot: ExecutionSnapshot,
    ):
        """Prevent stale AI results from overwriting newer tasks."""

        self._session.expire_all()

        task = self._get_task(
            snapshot.task_id,
            lock=True,
        )

        if (
            task.status != TaskStatus.RUNNING
            or task.retry_count != snapshot.retry_count
            or task.started_at != snapshot.started_at
            or task.agent_id != snapshot.agent_id
        ):
            raise InvalidTaskStateError("Task execution is no longer current.")

        return task

    def _save_result(
        self,
        snapshot: ExecutionSnapshot,
        result: ExecutionResult,
    ) -> TaskResponse:
        """Persist AI output and enforce human approval."""

        with self._transaction():
            task = self._get_current_attempt(snapshot)

            agent = self._validate_execution_agent(task)

            if agent.id != snapshot.agent_id:
                raise TaskAssignmentError("Assigned agent has changed.")

            output = result.model_dump(mode="json")

            if snapshot.requires_approval or agent.requires_approval:
                self._validate_transition(
                    task,
                    TaskStatus.AWAITING_APPROVAL,
                )

                task.output_data = output

                updated = self.repository.mark_awaiting_approval(task)

            else:
                self._validate_transition(
                    task,
                    TaskStatus.COMPLETED,
                )

                updated = self.repository.mark_completed(
                    task,
                    output,
                )

            response = TaskResponse.model_validate(updated)

        return response

    def _record_failure(
        self,
        snapshot: ExecutionSnapshot,
    ) -> TaskResponse:
        """Record a failed attempt without exposing internal errors."""

        with self._transaction():
            task = self._get_current_attempt(snapshot)

            self._validate_transition(
                task,
                TaskStatus.FAILED,
            )

            failed = self.repository.mark_failed(
                task,
                "AI execution failed. Check provider availability "
                "and task configuration.",
            )

            response = TaskResponse.model_validate(failed)

        return response

    def execute_task(
        self,
        task_id: UUID,
    ) -> TaskResponse:
        """Execute a queued task using its assigned AI agent."""

        snapshot = self._prepare_execution(task_id)

        try:
            result = asyncio.run(self._run_inference(snapshot.execution))

        except Exception as exc:
            logger.error(
                "AI execution failed for task %s. Error type: %s",
                task_id,
                type(exc).__name__,
            )

            return self._record_failure(snapshot)

        return self._save_result(
            snapshot,
            result,
        )
