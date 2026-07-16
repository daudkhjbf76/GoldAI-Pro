"""Tests for Phase 7 Alert features: rules, templates, delivery tracking, stats."""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User
from models.alert import AlertRule, AlertLog
from services.auth_service import AuthService
from backend.app import app


@pytest.mark.asyncio
async def test_create_alert_rule(test_session: AsyncSession, override_get_session) -> None:
    """Test creating an alert rule."""
    # Create user
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alerttest@example.com",
        password="password123",
    )
    assert user is not None
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    rule = await svc.create_rule(
        user_id=user.id,
        name="High Confidence",
        channel="telegram",
        enabled=True,
        min_confidence=0.85,
    )
    assert rule is not None
    assert rule.name == "High Confidence"
    assert rule.channel == "telegram"
    assert rule.min_confidence == 0.85


@pytest.mark.asyncio
async def test_list_alert_rules(test_session: AsyncSession, override_get_session) -> None:
    """Test listing user's alert rules."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alertlist@example.com",
        password="password123",
    )
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    # Create two rules
    for i in range(2):
        await svc.create_rule(
            user_id=user.id,
            name=f"Rule {i}",
            channel="email",
            enabled=True,
            min_confidence=0.5 + i * 0.1,
        )
    
    rules = await svc.list_rules(user_id=user.id)
    assert len(rules) == 2
    assert all(r.channel == "email" for r in rules)


@pytest.mark.asyncio
async def test_get_single_alert_rule(test_session: AsyncSession, override_get_session) -> None:
    """Test retrieving a single alert rule."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alertget@example.com",
        password="password123",
    )
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    rule = await svc.create_rule(
        user_id=user.id,
        name="Test Rule",
        channel="telegram",
        enabled=True,
        min_confidence=0.75,
    )
    
    retrieved = await svc.get_rule(rule.id)
    assert retrieved.id == rule.id
    assert retrieved.name == "Test Rule"
    assert retrieved.min_confidence == 0.75


@pytest.mark.asyncio
async def test_update_alert_rule(test_session: AsyncSession, override_get_session) -> None:
    """Test updating an alert rule."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alertupdate@example.com",
        password="password123",
    )
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    rule = await svc.create_rule(
        user_id=user.id,
        name="Original Name",
        channel="telegram",
        enabled=True,
    )
    
    updated = await svc.update_rule(
        rule.id,
        name="Updated Name",
        channel="email",
        min_confidence=0.9,
        min_pass_rate=0.8,
    )
    assert updated.name == "Updated Name"
    assert updated.channel == "email"
    assert updated.min_confidence == 0.9


@pytest.mark.asyncio
async def test_trigger_alert_rule(test_session: AsyncSession, override_get_session) -> None:
    """Test triggering an alert rule manually."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alerttrigger@example.com",
        password="password123",
    )
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    rule = await svc.create_rule(
        user_id=user.id,
        name="Test Rule",
        channel="telegram",
        enabled=True,
    )
    
    result = await svc.trigger_rule(
        rule,
        message="Test alert message",
        subject="Test Subject",
        target="test@example.com",
        user_id=user.id,
    )
    assert "channel" in result
    assert "success" in result


@pytest.mark.asyncio
async def test_delete_alert_rule(test_session: AsyncSession, override_get_session) -> None:
    """Test deleting an alert rule."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alertdelete@example.com",
        password="password123",
    )
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    rule = await svc.create_rule(
        user_id=user.id,
        name="To Delete",
        channel="telegram",
        enabled=True,
    )
    
    deleted = await svc.delete_rule(rule.id)
    assert deleted is True
    
    # Verify it's deleted
    retrieved = await svc.get_rule(rule.id)
    assert retrieved is None


@pytest.mark.asyncio
async def test_get_rule_delivery_history(test_session: AsyncSession, override_get_session) -> None:
    """Test retrieving delivery history for a rule."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alerthistory@example.com",
        password="password123",
    )
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    rule = await svc.create_rule(
        user_id=user.id,
        name="Test Rule",
        channel="telegram",
        enabled=True,
    )
    
    # Create a delivery log
    log = AlertLog(
        user_id=user.id,
        channel="telegram",
        target="test_chat_id",
        message="Test message",
        status="success",
    )
    test_session.add(log)
    await test_session.commit()
    
    history = await svc.get_delivery_history(rule.id)
    assert isinstance(history, list)


@pytest.mark.asyncio
async def test_get_alert_stats(test_session: AsyncSession, override_get_session) -> None:
    """Test getting alert statistics."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alertstats@example.com",
        password="password123",
    )
    
    # Create some logs
    for i in range(3):
        log = AlertLog(
            user_id=user.id,
            channel="telegram" if i < 2 else "email",
            target=f"target_{i}",
            message=f"Message {i}",
            status="success" if i < 2 else "failed",
        )
        test_session.add(log)
    await test_session.commit()
    
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    stats = await svc.get_alert_stats(user_id=user.id)
    assert stats["total"] == 3
    assert stats["by_status"]["success"] == 2
    assert stats["by_status"]["failed"] == 1


@pytest.mark.asyncio
async def test_list_alert_templates() -> None:
    """Test listing available alert templates."""
    from services.alert_templates import list_templates
    
    templates = await list_templates()
    assert len(templates) > 0
    assert all(k in t for k in ["key", "name", "channel", "description"] for t in templates)


@pytest.mark.asyncio
async def test_get_template_info() -> None:
    """Test getting details about a specific template."""
    from services.alert_templates import get_template_info
    
    info = await get_template_info("high_confidence")
    assert info["key"] == "high_confidence"
    assert "name" in info
    assert "channel" in info
    assert "defaults" in info
    assert info["defaults"].get("min_confidence") == 0.85


@pytest.mark.asyncio
async def test_apply_template_creates_rule(test_session: AsyncSession, override_get_session) -> None:
    """Test applying a template creates a new rule."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alerttemplate@example.com",
        password="password123",
    )
    
    from services.alert_templates import apply_template
    
    rule = await apply_template("high_confidence", user.id, test_session, override_channel="email")
    assert rule is not None
    assert rule.channel == "email"  # Override applied
    assert rule.min_confidence == 0.85


@pytest.mark.asyncio
async def test_alert_service_crud_workflow(test_session: AsyncSession) -> None:
    """Test complete AlertService workflow: create, read, update, delete."""
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    
    # Create
    rule = await svc.create_rule(
        user_id=1,
        name="CRUD Test",
        channel="telegram",
        enabled=True,
        min_confidence=0.8,
    )
    assert rule is not None
    assert rule.name == "CRUD Test"
    
    # Read
    retrieved = await svc.get_rule(rule.id)
    assert retrieved.id == rule.id
    
    # Update
    updated = await svc.update_rule(rule.id, name="Updated CRUD", min_confidence=0.9)
    assert updated.name == "Updated CRUD"
    assert updated.min_confidence == 0.9
    
    # List
    rules = await svc.list_rules(user_id=1)
    assert len(rules) >= 1
    
    # Delete
    deleted = await svc.delete_rule(rule.id)
    assert deleted is True


@pytest.mark.asyncio
async def test_alert_service_delivery_tracking(test_session: AsyncSession) -> None:
    """Test AlertService delivery tracking and stats."""
    from services.alert_service import AlertService
    
    svc = AlertService(test_session)
    
    # Create multiple delivery logs
    for i in range(5):
        log = AlertLog(
            user_id=1,
            channel="telegram" if i % 2 == 0 else "email",
            message=f"Alert {i}",
            target=f"target_{i}",
            status="success" if i < 3 else "failed",
        )
        test_session.add(log)
    await test_session.commit()
    
    # Get stats
    stats = await svc.get_alert_stats(user_id=1)
    assert stats["total"] == 5
    assert stats["by_status"]["success"] == 3
    assert stats["by_status"]["failed"] == 2
    assert stats["by_channel"]["telegram"] == 3
    assert stats["by_channel"]["email"] == 2


