"""NEXUS - Prompt template engine."""

from string import Template

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.llm.schemas import LLMMessage, MessageRole


class PromptError(ValueError):
    """Base prompt management error."""


class PromptNotFoundError(PromptError):
    """Requested prompt does not exist."""


class PromptValidationError(PromptError):
    """Invalid prompt variables."""


class DuplicatePromptError(PromptError):
    """Prompt version already exists."""


class PromptTemplate(BaseModel):
    """Immutable, versioned AI prompt."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    version: int = Field(default=1, ge=1, strict=True)

    description: str = Field(
        min_length=1,
        max_length=500,
    )

    system_prompt: str = Field(
        min_length=1,
        max_length=20000,
    )

    user_template: str = Field(
        min_length=1,
        max_length=20000,
    )

    @field_validator("user_template")
    @classmethod
    def validate_template(cls, value: str) -> str:
        """Reject invalid placeholder syntax."""

        template = Template(value)

        if not template.is_valid():
            raise ValueError("Invalid prompt template syntax.")

        return value

    @property
    def variables(self) -> set[str]:
        """Return required template variables."""

        return set(Template(self.user_template).get_identifiers())

    def render(
        self,
        variables: dict[str, str],
    ) -> list[LLMMessage]:
        """Render system and user messages."""

        required = self.variables
        supplied = set(variables)

        missing = required - supplied
        unexpected = supplied - required

        if missing:
            raise PromptValidationError(f"Missing variables: {sorted(missing)}")

        if unexpected:
            raise PromptValidationError(f"Unexpected variables: {sorted(unexpected)}")

        cleaned = {}

        for key, value in variables.items():
            if not isinstance(value, str) or not value.strip():
                raise PromptValidationError(f"Invalid value for variable: {key}")

            if len(value) > 20000:
                raise PromptValidationError(f"Variable exceeds maximum length: {key}")

            cleaned[key] = value.strip()

        content = Template(self.user_template).substitute(cleaned)

        if len(content) > 100000:
            raise PromptValidationError("Rendered prompt exceeds maximum length.")

        return [
            LLMMessage(
                role=MessageRole.SYSTEM,
                content=self.system_prompt,
            ),
            LLMMessage(
                role=MessageRole.USER,
                content=content,
            ),
        ]


class PromptRegistry:
    """Manage prompt templates and their versions."""

    def __init__(self) -> None:
        self._templates: dict[str, dict[int, PromptTemplate]] = {}

    def register(self, template: PromptTemplate) -> None:
        """Register a unique prompt version."""

        versions = self._templates.setdefault(template.name, {})

        if template.version in versions:
            raise DuplicatePromptError(
                f"Prompt already registered: {template.name} v{template.version}"
            )

        versions[template.version] = template

    def get(
        self,
        name: str,
        version: int | None = None,
    ) -> PromptTemplate:
        """Retrieve a specific or latest prompt version."""

        versions = self._templates.get(name)

        if not versions:
            raise PromptNotFoundError(f"Prompt not found: {name}")

        selected = max(versions) if version is None else version

        if selected not in versions:
            raise PromptNotFoundError(f"Prompt version not found: {name} v{selected}")

        return versions[selected]

    def list_prompts(self) -> list[str]:
        """Return registered prompt names."""

        return sorted(self._templates)

    def list_versions(self, name: str) -> list[int]:
        """Return available prompt versions."""

        if name not in self._templates:
            raise PromptNotFoundError(f"Prompt not found: {name}")

        return sorted(self._templates[name])

    def render(
        self,
        name: str,
        variables: dict[str, str],
        version: int | None = None,
    ) -> list[LLMMessage]:
        """Render a registered prompt."""

        return self.get(name, version).render(variables)
