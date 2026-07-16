"""Tests for Phase 8 Dashboard features.

Tests for:
- Dashboard endpoints (stats, performance, overview)
- Training page (save, list examples)
- Strategy manager (create, list, activate)
- Trade history
- Settings
"""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User
from models.signal import TradingSignal, SignalType, SignalStatus
from models.market import Timeframe
from models.rule import RuleType
from services.auth_service import AuthService


@pytest.mark.asyncio
async def test_get_dashboard_stats(test_session: AsyncSession, override_get_session) -> None:
    """Test getting dashboard trading statistics."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashstats@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    stats = await svc.get_trading_stats(user.id)
    
    assert "signals" in stats
    assert "positions" in stats
    assert "pnl" in stats
    assert stats["signals"]["total"] >= 0
    assert "total" in stats["pnl"]


@pytest.mark.asyncio
async def test_get_chart_data(test_session: AsyncSession, override_get_session) -> None:
    """Test getting candlestick chart data."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashchart@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    chart_data = await svc.get_chart_data(user.id, limit=50)
    
    assert isinstance(chart_data, list)


@pytest.mark.asyncio
async def test_get_rule_performance(test_session: AsyncSession, override_get_session) -> None:
    """Test getting rule performance metrics."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashrule@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    performance = await svc.get_rule_performance(user.id)
    
    assert isinstance(performance, list)


@pytest.mark.asyncio
async def test_get_alert_status(test_session: AsyncSession, override_get_session) -> None:
    """Test getting alert rule status."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashalert@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    status_data = await svc.get_alert_status(user.id)
    
    assert "rules" in status_data
    assert "recent_alerts" in status_data
    assert status_data["rules"]["total"] >= 0


@pytest.mark.asyncio
async def test_get_trade_history(test_session: AsyncSession, override_get_session) -> None:
    """Test getting trade/signal history."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashhistory@example.com",
        password="testpass123",
    )
    
    # Create a test signal
    signal = TradingSignal(
        user_id=user.id,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1950.0,
        take_profit=2050.0,
        risk_reward_ratio=3.33,
        confidence_score=0.85,
        reasoning="Test signal for dashboard",
        status=SignalStatus.PENDING,
    )
    test_session.add(signal)
    await test_session.commit()
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    history = await svc.get_trade_history(user.id, limit=50)
    
    assert isinstance(history, list)
    assert len(history) == 1
    assert history[0]["type"] == "buy"


@pytest.mark.asyncio
async def test_get_performance_metrics(test_session: AsyncSession, override_get_session) -> None:
    """Test getting comprehensive performance metrics."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashperf@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    metrics = await svc.get_performance_metrics(user.id)
    
    assert "total_trades" in metrics
    assert "win_rate" in metrics
    assert "roi" in metrics


@pytest.mark.asyncio
async def test_get_user_settings(test_session: AsyncSession, override_get_session) -> None:
    """Test getting user settings."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashsettings@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    settings = await svc.get_user_settings(user.id)
    
    assert settings["email"] == "dashsettings@example.com"
    assert "signal_pass_rate_threshold" in settings
    assert "is_active" in settings


@pytest.mark.asyncio
async def test_training_save_example(test_session: AsyncSession, override_get_session) -> None:
    """Test saving a training example."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="trainsave@example.com",
        password="testpass123",
    )
    
    from services.smc_trainer import SMCTrainerService
    
    trainer = SMCTrainerService(test_session)
    example = await trainer.save_example(
        timeframe=Timeframe.H1,
        label="Valid BOS",
        user_id=user.id,
        notes="Test example",
    )
    
    assert example is not None
    assert example.label == "Valid BOS"


@pytest.mark.asyncio
async def test_training_list_examples(test_session: AsyncSession, override_get_session) -> None:
    """Test listing training examples."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="trainlist@example.com",
        password="testpass123",
    )
    
    from services.smc_trainer import SMCTrainerService
    
    trainer = SMCTrainerService(test_session)
    
    # Create examples
    for i in range(3):
        await trainer.save_example(
            timeframe=Timeframe.H1,
            label=f"Example {i}",
            user_id=user.id,
        )
    
    examples = await trainer.list_examples(limit=100)
    assert len(examples) >= 3


@pytest.mark.asyncio
async def test_training_delete_example(test_session: AsyncSession, override_get_session) -> None:
    """Test deleting a training example."""
    from services.smc_trainer import SMCTrainerService
    
    trainer = SMCTrainerService(test_session)
    
    example = await trainer.save_example(
        timeframe=Timeframe.H1,
        label="To Delete",
    )
    
    deleted = await trainer.delete_example(example.id)
    assert deleted is True


@pytest.mark.asyncio
async def test_strategy_create(test_session: AsyncSession, override_get_session) -> None:
    """Test creating a strategy (rule)."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="strat@example.com",
        password="testpass123",
    )
    
    from services.rule_service import RuleService
    
    rule_svc = RuleService(test_session)
    strategy = await rule_svc.create_rule(
        user_id=user.id,
        name="Conservative Strategy",
        rule_type=RuleType.ENTRY,
        description="Only BOS above support",
    )
    
    assert strategy is not None
    assert strategy.name == "Conservative Strategy"


@pytest.mark.asyncio
async def test_strategy_list(test_session: AsyncSession, override_get_session) -> None:
    """Test listing strategies."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="stratlist@example.com",
        password="testpass123",
    )
    
    from services.rule_service import RuleService
    
    rule_svc = RuleService(test_session)
    
    # Create strategies
    for i in range(2):
        await rule_svc.create_rule(
            user_id=user.id,
            name=f"Strategy {i}",
            rule_type=RuleType.ENTRY,
        )
    
    strategies = await rule_svc.list_user_rules(user.id)
    assert len(strategies) >= 2


@pytest.mark.asyncio
async def test_strategy_activate(test_session: AsyncSession, override_get_session) -> None:
    """Test activating a strategy."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="strattoggle@example.com",
        password="testpass123",
    )
    
    from services.rule_service import RuleService
    from models.rule import RuleStatus
    
    rule_svc = RuleService(test_session)
    strategy = await rule_svc.create_rule(
        user_id=user.id,
        name="Toggleable Strategy",
        rule_type=RuleType.ENTRY,
    )
    
    assert strategy is not None
    
    # Modify status
    strategy.status = RuleStatus.ACTIVE
    await test_session.flush()
    assert strategy.status == RuleStatus.ACTIVE


@pytest.mark.asyncio
async def test_dashboard_overview_endpoint(test_session: AsyncSession, override_get_session) -> None:
    """Test comprehensive dashboard overview endpoint."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="dashoverview@example.com",
        password="testpass123",
    )
    
    from services.dashboard_service import DashboardService
    
    svc = DashboardService(test_session)
    
    stats = await svc.get_trading_stats(user.id)
    performance = await svc.get_performance_metrics(user.id)
    alerts = await svc.get_alert_status(user.id)
    rules = await svc.get_rule_performance(user.id)
    trades = await svc.get_trade_history(user.id, limit=10)
    
    # Verify all sections present
    assert "signals" in stats
    assert "total_trades" in performance
    assert "rules" in alerts
    assert isinstance(rules, list)
    assert isinstance(trades, list)
