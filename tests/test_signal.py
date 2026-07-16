"""Tests for the signal generation and validation system.

Tests signal creation, validation against rules, execution tracking,
and performance metrics.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app import app
from models.signal import SignalType, SignalStatus, SignalValidation
from services.auth_service import AuthService
from services.rule_service import RuleService
from services.signal_service import SignalService
from models.rule import RuleType, RuleStatus, OperatorType


@pytest.mark.asyncio
async def test_create_signal(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test creating a new trading signal.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_test@example.com",
        password="TestPassword123!",
    )
    assert user is not None

    # Create signal
    signal_service = SignalService(test_session)
    signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="Price broke above resistance with high volume",
    )

    assert signal is not None
    assert signal.signal_type == SignalType.BUY
    assert signal.confidence_score == 85.0
    assert signal.entry_price == 2000.0
    assert signal.risk_reward_ratio > 0  # Calculate automatically


@pytest.mark.asyncio
async def test_get_signal(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test retrieving a specific signal.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and signal
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_get@example.com",
        password="TestPassword123!",
    )

    signal_service = SignalService(test_session)
    created_signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.SELL,
        entry_price=2100.0,
        stop_loss=2150.0,
        take_profit=2050.0,
        confidence_score=75.0,
        reasoning="Short signal at resistance",
    )
    assert created_signal is not None

    # Retrieve signal
    retrieved_signal = await signal_service.get_signal(created_signal.id, user.id)

    assert retrieved_signal is not None
    assert retrieved_signal.signal_type == SignalType.SELL


@pytest.mark.asyncio
async def test_list_user_signals(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test listing signals with filters.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_list@example.com",
        password="TestPassword123!",
    )

    # Create multiple signals
    signal_service = SignalService(test_session)
    signal1 = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=80.0,
        reasoning="BUY signal 1",
    )
    signal2 = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.SELL,
        entry_price=2100.0,
        stop_loss=2150.0,
        take_profit=2050.0,
        confidence_score=70.0,
        reasoning="SELL signal 1",
    )

    # List all signals
    all_signals = await signal_service.list_user_signals(user.id)
    assert len(all_signals) == 2

    # List only BUY signals
    buy_signals = await signal_service.list_user_signals(
        user.id,
        signal_type=SignalType.BUY,
    )
    assert len(buy_signals) == 1


@pytest.mark.asyncio
async def test_update_signal_status(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test updating signal status.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and signal
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_update@example.com",
        password="TestPassword123!",
    )

    signal_service = SignalService(test_session)
    signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="Update test signal",
    )
    assert signal.status == SignalStatus.PENDING

    # Update status to TRIGGERED
    updated = await signal_service.update_signal_status(
        signal.id,
        user.id,
        SignalStatus.TRIGGERED,
    )

    assert updated is not None
    assert updated.status == SignalStatus.TRIGGERED
    assert updated.triggered_at is not None


@pytest.mark.asyncio
async def test_validate_signal(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test validating a signal against rules.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and signal
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_validate@example.com",
        password="TestPassword123!",
    )

    signal_service = SignalService(test_session)
    signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="Validation test signal",
    )
    assert signal is not None

    # Validate signal (no rules provided, so uses empty list)
    result = await signal_service.validate_signal(signal.id, user.id, rules=[])

    assert result is not None
    assert "rules_passed" in result
    assert result["signal_id"] == signal.id


@pytest.mark.asyncio
async def test_validate_signal_with_active_rules(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test validation of a signal against active rule conditions."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_rule_validate@example.com",
        password="TestPassword!234",
    )

    signal_service = SignalService(test_session)
    rule_service = RuleService(test_session)

    signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="Validation with active rules",
    )
    assert signal is not None

    rule_pass = await rule_service.create_rule(
        user_id=user.id,
        name="Buy only rule",
        rule_type=RuleType.ENTRY,
        status=RuleStatus.ACTIVE,
    )
    assert rule_pass is not None
    await rule_service.add_condition(
        rule_id=rule_pass.id,
        user_id=user.id,
        field_name="signal_type",
        operator=OperatorType.EQUALS,
        value="buy",
    )

    rule_fail = await rule_service.create_rule(
        user_id=user.id,
        name="Stop loss should be lower",
        rule_type=RuleType.ENTRY,
        status=RuleStatus.ACTIVE,
    )
    assert rule_fail is not None
    await rule_service.add_condition(
        rule_id=rule_fail.id,
        user_id=user.id,
        field_name="stop_loss",
        operator=OperatorType.LESS_THAN,
        value="1900",
    )

    result = await signal_service.validate_signal(signal.id, user.id)

    assert result is not None
    assert result["total_rules"] == 2
    assert result["rules_passed"] == 1
    assert result["pass_rate"] == 50.0

    validation_result = await test_session.execute(
        select(SignalValidation).where(SignalValidation.signal_id == signal.id)
    )
    validations = validation_result.scalars().all()
    assert len(validations) == 2
    assert sum(1 for validation in validations if validation.passed) == 1


@pytest.mark.asyncio
async def test_get_signal_stats_performance(test_session: AsyncSession, override_get_session) -> None:
    """Test that signal statistics include execution performance metrics."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_stats@example.com",
        password="StrongPass123!",
    )

    signal_service = SignalService(test_session)
    signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="Performance metrics test signal",
    )
    assert signal is not None

    execution = await signal_service.record_execution(
        signal_id=signal.id,
        user_id=user.id,
        filled_price=2005.0,
        filled_quantity=1.0,
        pnl=5.0,
        notes="Test execution",
    )
    assert execution is not None

    stats = await signal_service.get_signal_stats(user.id)

    assert stats["total_signals"] == 1
    assert stats["total_executions"] == 1
    assert stats["profitable_executions"] == 1
    assert stats["losing_executions"] == 0
    assert stats["win_rate"] == 100.0
    assert stats["total_pnl"] == 5.0
    assert stats["average_pnl"] == 5.0
    assert stats["average_confidence"] == 85.0



@pytest.mark.asyncio
async def test_record_signal_execution(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test recording signal execution.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and signal
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_execute@example.com",
        password="TestPassword123!",
    )

    signal_service = SignalService(test_session)
    signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="Execution test signal",
    )
    assert signal is not None

    # Record execution
    execution = await signal_service.record_execution(
        signal_id=signal.id,
        user_id=user.id,
        filled_price=2000.5,
        filled_quantity=1.0,
        pnl=50.0,
        notes="Successfully executed",
    )

    assert execution is not None
    assert execution.filled_price == 2000.5
    assert execution.pnl == 50.0
    assert execution.was_profitable is True

    updated_signal = await signal_service.get_signal(signal.id, user.id)
    assert updated_signal is not None
    assert updated_signal.status == SignalStatus.TRIGGERED
    assert updated_signal.triggered_at is not None


@pytest.mark.asyncio
async def test_signal_stats(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test getting signal statistics.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    # Create user and signals
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="signal_stats@example.com",
        password="TestPassword123!",
    )

    signal_service = SignalService(test_session)
    
    # Create BUY signal
    buy_signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        confidence_score=85.0,
        reasoning="BUY",
    )

    # Create SELL signal
    sell_signal = await signal_service.create_signal(
        user_id=user.id,
        signal_type=SignalType.SELL,
        entry_price=2100.0,
        stop_loss=2150.0,
        take_profit=2050.0,
        confidence_score=75.0,
        reasoning="SELL",
    )

    # Get stats
    stats = await signal_service.get_signal_stats(user.id)

    assert stats["total_signals"] == 2
    assert stats["buy_signals"] == 1
    assert stats["sell_signals"] == 1
    assert stats["pending_signals"] == 2


@pytest.mark.asyncio
async def test_create_signal_via_api(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test creating signal via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register
        register_response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "signal_api@example.com",
                "password": "TestPassword123!",
            },
        )
        assert register_response.status_code == 201

        # Login
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "signal_api@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        # Create signal
        create_response = await client.post(
            "/api/v1/signals",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "signal_type": "buy",
                "entry_price": 2000.0,
                "stop_loss": 1950.0,
                "take_profit": 2050.0,
                "confidence_score": 85.0,
                "reasoning": "API test signal with good reasoning",
            },
        )

        assert create_response.status_code == 201
        signal = create_response.json()
        assert signal["signal_type"] == "buy"
        assert signal["confidence_score"] == 85.0


@pytest.mark.asyncio
async def test_list_signals_via_api(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test listing signals via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register and login
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "signal_list_api@example.com",
                "password": "TestPassword123!",
            },
        )

        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "signal_list_api@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        # Create signals
        for i in range(2):
            await client.post(
                "/api/v1/signals",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "signal_type": "buy" if i == 0 else "sell",
                    "entry_price": 2000.0 + i * 100,
                    "stop_loss": 1950.0,
                    "take_profit": 2050.0,
                    "confidence_score": 80.0,
                    "reasoning": f"Signal {i} with good reasoning explanation",
                },
            )

        # List signals
        list_response = await client.get(
            "/api/v1/signals",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert list_response.status_code == 200
        data = list_response.json()
        assert len(data["signals"]) == 2


@pytest.mark.asyncio
async def test_signal_stats_via_api(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test getting signal stats via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register and login
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "signal_stats_api@example.com",
                "password": "TestPassword123!",
            },
        )

        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "signal_stats_api@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        # Get stats
        stats_response = await client.get(
            "/api/v1/signals/stats/user",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert stats_response.status_code == 200
        stats = stats_response.json()
        assert "total_signals" in stats
        assert "buy_signals" in stats
        assert "sell_signals" in stats


@pytest.mark.asyncio
async def test_dashboard_history_via_api(
    test_session: AsyncSession,
    override_get_session,
) -> None:
    """Test dashboard history retrieval via HTTP API."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        await client.post(
            "/api/v1/auth/register",
            json={
                "email": "dashboard_history@example.com",
                "password": "TestPassword123!",
            },
        )

        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "dashboard_history@example.com",
                "password": "TestPassword123!",
            },
        )
        token = login_response.json()["access_token"]

        first_signal_response = await client.post(
            "/api/v1/signals",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "signal_type": "buy",
                "entry_price": 2000.0,
                "stop_loss": 1950.0,
                "take_profit": 2050.0,
                "confidence_score": 85.0,
                "reasoning": "Dashboard history first signal",
            },
        )
        assert first_signal_response.status_code == 201

        second_signal_response = await client.post(
            "/api/v1/signals",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "signal_type": "sell",
                "entry_price": 2100.0,
                "stop_loss": 2150.0,
                "take_profit": 2050.0,
                "confidence_score": 78.0,
                "reasoning": "Dashboard history second signal",
            },
        )
        assert second_signal_response.status_code == 201

        signal_id = first_signal_response.json()["id"]
        execution_response = await client.post(
            f"/api/v1/signals/{signal_id}/executions",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "filled_price": 2005.0,
                "filled_quantity": 1.0,
                "pnl": 15.0,
                "notes": "Dashboard history execution",
            },
        )
        assert execution_response.status_code == 201

        dashboard_response = await client.get(
            "/api/v1/signals/dashboard/history",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert dashboard_response.status_code == 200
        payload = dashboard_response.json()
        assert payload["summary"]["total_signals"] == 2
        assert payload["summary"]["total_executions"] == 1
        assert payload["total"] == 2
        assert len(payload["history"]) == 2
        assert any(entry["id"] == signal_id for entry in payload["history"])
        assert any(entry["executions"] for entry in payload["history"])
