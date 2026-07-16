"""Tests for persisting per-user signal pass rate preference and its effect on order placement."""

import pytest
from httpx import AsyncClient
from backend.app import app
from models.broker import BrokerType
from models.rule import TradingRule, RuleCondition, OperatorType
from models.signal import SignalType
from services.broker_service import BrokerService
from services.signal_service import SignalService


@pytest.mark.asyncio
async def test_user_preference_affects_order_placement(test_session, override_get_session) -> None:
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register and login
        register_response = await client.post("/api/v1/auth/register", json={"email": "prefuser@example.com", "password": "StrongPass123!"})
        assert register_response.status_code == 201
        user_id = register_response.json()["id"]

        login_response = await client.post("/api/v1/auth/login", json={"email": "prefuser@example.com", "password": "StrongPass123!"})
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]

        # Update user preference to require only 40% pass rate
        put_resp = await client.put(
            "/api/v1/users/me/preferences",
            headers={"Authorization": f"Bearer {token}"},
            json={"signal_pass_rate_threshold": 40.0},
        )
        assert put_resp.status_code == 200
        assert put_resp.json()["signal_pass_rate_threshold"] == 40.0

        # Setup broker and signal with 50% pass rate as in previous test
        # Create broker connection via service
        from services.broker_service import BrokerService
        from services.signal_service import SignalService

        # Use test_session fixture via override_get_session
        broker_service = BrokerService(test_session)
        signal_service = SignalService(test_session)

        connection = await broker_service.create_broker_connection(
            user_id=user_id,
            broker_type=BrokerType.SIMULATED,
            connection_name="Simulated Pref",
            api_key="sim",
            api_secret="sim",
            account_id="sim-pref",
        )
        assert connection is not None

        signal = await signal_service.create_signal(
            user_id=user_id,
            signal_type=SignalType.BUY,
            entry_price=2000.0,
            stop_loss=1998.0,
            take_profit=2010.0,
            confidence_score=88.0,
            reasoning="Signal for pref test",
        )
        assert signal is not None

        # Create rules to produce 50% pass_rate
        rule1 = TradingRule(user_id=user_id, name="Rule Pass", condition_logic="AND", priority=1, is_enabled=True)
        test_session.add(rule1)
        await test_session.flush()
        cond1 = RuleCondition(rule_id=rule1.id, field_name="entry_price", operator=OperatorType.GREATER_THAN, value="1000", order=0)
        test_session.add(cond1)

        rule2 = TradingRule(user_id=user_id, name="Rule Fail", condition_logic="AND", priority=1, is_enabled=True)
        test_session.add(rule2)
        await test_session.flush()
        cond2 = RuleCondition(rule_id=rule2.id, field_name="confidence_score", operator=OperatorType.GREATER_THAN, value="90", order=0)
        test_session.add(cond2)

        await test_session.flush()

        # Place order without passing per-request threshold (should use user's 40% and succeed)
        place_resp = await client.post(
            f"/api/v1/signals/{signal.id}/orders",
            headers={"Authorization": f"Bearer {token}"},
            json={"broker_connection_id": connection.id, "quantity": 1.0},
        )
        assert place_resp.status_code == 201

        # Now update user preference to 60% and expect placement to fail
        put_resp2 = await client.put(
            "/api/v1/users/me/preferences",
            headers={"Authorization": f"Bearer {token}"},
            json={"signal_pass_rate_threshold": 60.0},
        )
        assert put_resp2.status_code == 200

        place_resp2 = await client.post(
            f"/api/v1/signals/{signal.id}/orders",
            headers={"Authorization": f"Bearer {token}"},
            json={"broker_connection_id": connection.id, "quantity": 1.0},
        )
        assert place_resp2.status_code == 400
