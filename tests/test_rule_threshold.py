"""Tests for rule pass rate threshold behavior when placing orders from signals.

Verifies that a configurable pass_rate_threshold allows placing orders when
pass_rate >= threshold and rejects when pass_rate < threshold.
"""

import pytest
from models.broker import BrokerType
from models.rule import TradingRule, RuleCondition, OperatorType
from models.signal import SignalType
from services.broker_service import BrokerService
from services.signal_service import SignalService
from services.trade_service import TradingService


@pytest.mark.asyncio
async def test_place_order_with_custom_pass_rate_threshold(test_session, override_get_session) -> None:
    broker_service = BrokerService(test_session)
    signal_service = SignalService(test_session)
    trading_service = TradingService(test_session)

    # Create broker connection
    connection = await broker_service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated Threshold",
        api_key="sim",
        api_secret="sim",
        account_id="sim-threshold",
    )
    assert connection is not None

    # Create a signal with confidence 88
    signal = await signal_service.create_signal(
        user_id=1,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1998.0,
        take_profit=2010.0,
        confidence_score=88.0,
        reasoning="Signal for threshold test",
    )
    assert signal is not None

    # Create two rules: one that passes and one that fails -> pass_rate = 50%
    rule1 = TradingRule(
        user_id=1,
        name="Rule Pass",
        condition_logic="AND",
        priority=1,
        is_enabled=True,
    )
    test_session.add(rule1)
    await test_session.flush()

    cond1 = RuleCondition(
        rule_id=rule1.id,
        field_name="entry_price",
        operator=OperatorType.GREATER_THAN,
        value=str(1000),
        order=0,
    )
    test_session.add(cond1)

    rule2 = TradingRule(
        user_id=1,
        name="Rule Fail",
        condition_logic="AND",
        priority=1,
        is_enabled=True,
    )
    test_session.add(rule2)
    await test_session.flush()

    cond2 = RuleCondition(
        rule_id=rule2.id,
        field_name="confidence_score",
        operator=OperatorType.GREATER_THAN,
        value=str(90),
        order=0,
    )
    test_session.add(cond2)

    await test_session.flush()

    # Try placing with threshold 40 -> pass (pass_rate 50% >= 40)
    order = await trading_service.place_order_for_signal(
        signal_id=signal.id,
        user_id=1,
        broker_connection_id=connection.id,
        quantity=1.0,
        pass_rate_threshold=40.0,
    )
    assert order is not None

    # Try placing with threshold 60 -> should fail (pass_rate 50% < 60)
    order2 = await trading_service.place_order_for_signal(
        signal_id=signal.id,
        user_id=1,
        broker_connection_id=connection.id,
        quantity=1.0,
        pass_rate_threshold=60.0,
    )
    assert order2 is None
