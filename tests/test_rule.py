"""Tests for the rule engine system.

Tests CRUD operations, conditions, actions, performance metrics,
and authorization for trading rules.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app import app
from models.rule import RuleType, RuleStatus, OperatorType
from services.auth_service import AuthService
from services.rule_service import RuleService


@pytest.mark.asyncio
async def test_create_rule(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test creating a new trading rule.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )
    assert user is not None

    # Create rule
    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="Buy on BOS",
        rule_type=RuleType.ENTRY,
        description="Buy when price breaks out of support",
        priority=10,
        status=RuleStatus.ACTIVE,
    )

    assert rule is not None
    assert rule.name == "Buy on BOS"
    assert rule.rule_type == RuleType.ENTRY
    assert rule.priority == 10
    assert rule.user_id == user.id


@pytest.mark.asyncio
async def test_get_rule(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test retrieving a specific rule.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    created_rule = await rule_service.create_rule(
        user_id=user.id,
        name="Test Rule",
        rule_type=RuleType.EXIT,
    )
    assert created_rule is not None

    # Retrieve rule
    retrieved_rule = await rule_service.get_rule(created_rule.id, user.id)

    assert retrieved_rule is not None
    assert retrieved_rule.id == created_rule.id
    assert retrieved_rule.name == "Test Rule"


@pytest.mark.asyncio
async def test_get_rule_unauthorized(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test that unauthorized users cannot retrieve rules.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create two users
    auth_service = AuthService(test_session)
    user1 = await auth_service.register_user(
        email="user1@example.com",
        password="TestPassword123!",
    )
    user2 = await auth_service.register_user(
        email="user2@example.com",
        password="TestPassword123!",
    )

    # User 1 creates a rule
    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user1.id,
        name="User1 Rule",
    )
    assert rule is not None

    # User 2 tries to access it
    retrieved = await rule_service.get_rule(rule.id, user2.id)
    assert retrieved is None


@pytest.mark.asyncio
async def test_list_user_rules(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test listing a user's rules with filters.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    # Create multiple rules
    rule_service = RuleService(test_session)
    rule1 = await rule_service.create_rule(
        user_id=user.id,
        name="Entry Rule",
        rule_type=RuleType.ENTRY,
        status=RuleStatus.ACTIVE,
    )
    rule2 = await rule_service.create_rule(
        user_id=user.id,
        name="Exit Rule",
        rule_type=RuleType.EXIT,
        status=RuleStatus.ACTIVE,
    )
    rule3 = await rule_service.create_rule(
        user_id=user.id,
        name="Draft Rule",
        rule_type=RuleType.GENERAL,
        status=RuleStatus.DRAFT,
    )

    # List all rules
    all_rules = await rule_service.list_user_rules(user.id)
    assert len(all_rules) == 3

    # List only ENTRY rules
    entry_rules = await rule_service.list_user_rules(
        user.id,
        rule_type=RuleType.ENTRY,
    )
    assert len(entry_rules) == 1
    assert entry_rules[0].name == "Entry Rule"

    # List only ACTIVE rules
    active_rules = await rule_service.list_user_rules(
        user.id,
        status=RuleStatus.ACTIVE,
    )
    assert len(active_rules) == 2


@pytest.mark.asyncio
async def test_update_rule(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test updating a trading rule.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="Original Name",
        priority=5,
        status=RuleStatus.ACTIVE,
    )
    assert rule is not None

    # Update rule
    updated = await rule_service.update_rule(
        rule_id=rule.id,
        user_id=user.id,
        name="Updated Name",
        priority=10,
        status=RuleStatus.INACTIVE,
    )

    assert updated is not None
    assert updated.name == "Updated Name"
    assert updated.priority == 10
    assert updated.status == RuleStatus.INACTIVE


@pytest.mark.asyncio
async def test_delete_rule(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test deleting a trading rule.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="To Delete",
    )
    assert rule is not None

    # Delete rule
    success = await rule_service.delete_rule(rule.id, user.id)
    assert success is True

    # Verify it's deleted
    retrieved = await rule_service.get_rule(rule.id, user.id)
    assert retrieved is None


@pytest.mark.asyncio
async def test_add_condition_to_rule(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test adding conditions to a rule.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="Test Rule",
    )
    assert rule is not None

    # Add condition
    condition = await rule_service.add_condition(
        rule_id=rule.id,
        user_id=user.id,
        field_name="price",
        operator=OperatorType.GREATER_THAN,
        value="1.2000",
        order=0,
    )

    assert condition is not None
    assert condition.field_name == "price"
    assert condition.operator == OperatorType.GREATER_THAN
    assert condition.value == "1.2000"


@pytest.mark.asyncio
async def test_add_action_to_rule(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test adding actions to a rule.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="Test Rule",
    )
    assert rule is not None

    # Add action
    action = await rule_service.add_action(
        rule_id=rule.id,
        user_id=user.id,
        action_type="signal",
        description="Generate BUY signal",
        priority=10,
    )

    assert action is not None
    assert action.action_type == "signal"
    assert action.description == "Generate BUY signal"


@pytest.mark.asyncio
async def test_record_rule_execution(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test recording rule executions.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="Test Rule",
    )
    assert rule is not None

    # Record execution
    execution = await rule_service.record_execution(
        rule_id=rule.id,
        was_triggered=True,
        conditions_met=2,
        total_conditions=2,
        result="BUY signal generated",
        success=True,
    )

    assert execution is not None
    assert execution.was_triggered is True
    assert execution.success is True


@pytest.mark.asyncio
async def test_rule_performance_metrics(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test getting rule performance metrics.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and rule
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="test@example.com",
        password="TestPassword123!",
    )

    rule_service = RuleService(test_session)
    rule = await rule_service.create_rule(
        user_id=user.id,
        name="Test Rule",
        priority=5,
    )
    assert rule is not None

    # Record executions
    await rule_service.record_execution(
        rule_id=rule.id,
        was_triggered=True,
        success=True,
    )
    await rule_service.record_execution(
        rule_id=rule.id,
        was_triggered=True,
        success=False,
    )

    # Get performance
    performance = await rule_service.get_rule_performance(rule.id, user.id)

    assert performance["rule_id"] == rule.id
    assert performance["name"] == "Test Rule"
    assert performance["priority"] == 5


@pytest.mark.asyncio
async def test_create_rule_via_api(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test creating a rule via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and get token
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register
        register_response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "password": "TestPassword123!",
            },
        )
        assert register_response.status_code == 201

        # Login to get token
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "test@example.com",
                "password": "TestPassword123!",
            },
        )
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]

        # Create rule
        create_response = await client.post(
            "/api/v1/rules",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "name": "API Test Rule",
                "rule_type": "entry",
                "description": "Created via API",
                "priority": 5,
                "status": "active",
            },
        )

        assert create_response.status_code == 201
        rule = create_response.json()
        assert rule["name"] == "API Test Rule"
        assert rule["rule_type"] == "entry"


@pytest.mark.asyncio
async def test_list_rules_via_api(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test listing rules via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register with unique email
        register_response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "listrules@example.com",
                "password": "TestPassword123!",
            },
        )
        assert register_response.status_code == 201

        # Login to get token
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "listrules@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        # Create multiple rules
        for i in range(3):
            await client.post(
                "/api/v1/rules",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "name": f"Rule {i}",
                    "rule_type": "general",
                },
            )

        # List rules
        list_response = await client.get(
            "/api/v1/rules",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert list_response.status_code == 200
        data = list_response.json()
        assert len(data["rules"]) == 3
