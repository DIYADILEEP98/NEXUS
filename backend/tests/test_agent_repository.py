"""NEXUS Agent Repository Integration Tests."""

from uuid import uuid4

import pytest

from app.models.enums import AgentStatus, AgentType
from app.repositories import AgentRepository
from app.schemas import AgentCreate, AgentUpdate


@pytest.fixture
def repo(db_session):
    return AgentRepository(db_session)


@pytest.fixture
def marker():
    return uuid4().hex


@pytest.fixture
def create_agent(repo, marker):
    def create(**changes):
        fields = {
            "name": f"Research {marker}",
            "agent_type": "research",
            "department": "Sales",
            "description": "Market analysis",
        }
        fields.update(changes)
        return repo.create(AgentCreate.model_validate(fields))

    return create


@pytest.fixture
def agent(create_agent):
    return create_agent()


def update(repo, agent, **changes):
    return repo.update(
        agent,
        AgentUpdate.model_validate(changes),
    )


def test_create_defaults(agent):
    assert agent.id is not None
    assert agent.created_at is not None
    assert agent.status == AgentStatus.INACTIVE
    assert agent.requires_approval
    assert not agent.is_archived


def test_reload_by_id(repo, agent, db_session):
    key = agent.id
    name = agent.name

    db_session.expunge_all()

    saved = repo.get_by_id(key)

    assert saved is not None
    assert saved.name == name


def test_missing_agent(repo):
    assert repo.get_by_id(uuid4()) is None


def test_list_agents(repo, agent, marker):
    results = repo.list_agents(search=marker)

    assert len(results) == 1
    assert results[0].id == agent.id


def test_count(repo, marker, create_agent):
    assert repo.count(search=marker) == 0

    create_agent()

    assert repo.count(search=marker) == 1


@pytest.mark.parametrize(
    "field",
    ["name", "description", "department"],
)
def test_case_insensitive_search(repo, marker, create_agent, field):
    fields = {
        "name": "Search example",
        field: f"Alpha{marker}",
    }

    saved = create_agent(**fields)

    results = repo.list_agents(search=f" ALPHA{marker.upper()} ")

    assert results == [saved]


@pytest.mark.parametrize("wildcard", ["%", "_"])
def test_literal_search(repo, marker, create_agent, wildcard):
    saved = create_agent(name=f"{marker}{wildcard}test")

    create_agent(name=f"{marker}Xtest")

    results = repo.list_agents(search=f"{marker}{wildcard}test")

    assert results == [saved]


def test_combined_filters(repo, marker, agent, create_agent):
    create_agent(agent_type="finance")

    create_agent(department="Engineering")

    update(
        repo,
        create_agent(),
        status="active",
    )

    filters = {
        "search": marker,
        "agent_type": AgentType.RESEARCH,
        "department": " SALES ",
        "status": AgentStatus.INACTIVE,
    }

    assert repo.list_agents(**filters) == [agent]
    assert repo.count(**filters) == 1


def test_no_results(repo, marker):
    assert repo.list_agents(search=marker) == []


def test_pagination(repo, marker, create_agent):
    ids = {create_agent(name=f"{marker} {i}").id for i in range(5)}

    pages = [
        repo.list_agents(
            search=marker,
            page=i,
            page_size=2,
        )
        for i in range(1, 5)
    ]

    assert [len(page) for page in pages] == [2, 2, 1, 0]

    returned_ids = {item.id for page in pages for item in page}

    assert returned_ids == ids

    assert (
        repo.list_agents(
            search=marker,
            page_size=2,
        )
        == pages[0]
    )


@pytest.mark.parametrize(
    ("page", "size"),
    [
        (0, 10),
        (-1, 10),
        (1, 0),
        (1, -5),
        (1, 101),
    ],
)
def test_invalid_pagination(repo, page, size):
    with pytest.raises(ValueError):
        repo.list_agents(
            page=page,
            page_size=size,
        )


def test_update(repo, agent):
    changed = update(
        repo,
        agent,
        name="Updated",
        temperature=0.7,
        max_steps=25,
    )

    assert changed.name == "Updated"
    assert changed.temperature == pytest.approx(0.7)
    assert changed.max_steps == 25
    assert changed.department == "Sales"


def test_activate(repo, agent):
    changed = update(
        repo,
        agent,
        status="active",
    )

    assert changed.status == AgentStatus.ACTIVE


def test_clear_description(repo, agent):
    changed = update(
        repo,
        agent,
        description=None,
    )

    assert changed.description is None


def test_archive(repo, agent):
    update(repo, agent, status="active")

    saved = repo.archive(agent)

    assert saved.is_archived
    assert saved.status == AgentStatus.INACTIVE
    assert repo.get_by_id(saved.id) is None


def test_retrieve_archived(repo, agent):
    repo.archive(agent)

    result = repo.get_by_id(
        agent.id,
        include_archived=True,
    )

    assert result == agent


def test_archive_visibility(repo, agent, marker):
    repo.archive(agent)

    assert repo.list_agents(search=marker) == []
    assert repo.count(search=marker) == 0

    assert (
        repo.count(
            search=marker,
            include_archived=True,
        )
        == 1
    )


def test_archived_update_rejected(repo, agent):
    repo.archive(agent)

    with pytest.raises(
        ValueError,
        match="Archived agents cannot be updated",
    ):
        update(repo, agent, name="Blocked")


def test_repeat_archive(repo, agent):
    repo.archive(agent)

    assert repo.archive(agent).is_archived


def test_restore(repo, agent):
    repo.archive(agent)

    restored = repo.restore(agent)

    assert not restored.is_archived
    assert restored.status == AgentStatus.INACTIVE
    assert repo.get_by_id(agent.id) == restored


def test_restore_active_is_noop(repo, agent):
    update(repo, agent, status="active")

    restored = repo.restore(agent)

    assert restored.status == AgentStatus.ACTIVE
