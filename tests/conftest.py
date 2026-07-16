"""Pytest configuration and fixtures for GoldAI tests."""
import asyncio
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models.base import Base
from models.user import User
from models.chat import Chat, ChatMessage
from models.memory import ConversationMemory, MemoryEmbedding, MemoryContext
from models.rule import TradingRule, RuleCondition, RuleAction, RuleExecution
from models.signal import TradingSignal, SignalValidation, SignalExecution
from models.market import MarketPrice, Candlestick, MarketUpdate
from models.broker import BrokerConnection, Order, OrderExecution, Position
from models.market_structure import MarketStructureEvent, LiquidityZone, OrderBlock, FairValueGap
from database.connection import get_session
from backend.app import app


# Use in-memory SQLite database for tests
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = None
test_session_factory = None


@pytest_asyncio.fixture(scope="function")
async def setup_test_db():
    """Initialize test database once per session."""
    global test_engine, test_session_factory

    test_engine = create_async_engine(TEST_DATABASE_URL, echo=False, future=True)

    # Create all tables
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    test_session_factory = sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    yield

    # Cleanup
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await test_engine.dispose()


@pytest_asyncio.fixture
async def test_session(setup_test_db) -> AsyncGenerator[AsyncSession, None]:
    """Provide a fresh test database session for each test."""
    async with test_session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
def override_get_session(test_session: AsyncSession) -> None:
    """Override FastAPI dependency to use test session."""
    async def _get_session():
        yield test_session

    app.dependency_overrides[get_session] = _get_session
    yield
    # Cleanup dependency override
    app.dependency_overrides.clear()

