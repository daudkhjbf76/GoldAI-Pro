"""FastAPI application factory and app instance for GoldAI.

This module creates and configures the FastAPI application, including
logging, routes, and startup/shutdown events.
"""
from typing import Callable

from fastapi import FastAPI

from config.settings import settings
from utils.logger import configure_logging, get_logger
from routes.health import router as health_router
from routes.auth import router as auth_router
from routes.chat import router as chat_router
from routes.memory import router as memory_router
from routes.rule import router as rule_router
from routes.signal import router as signal_router
from routes.market import router as market_router
from routes.broker import router as broker_router
from models.user import User  # Ensure User model is imported for schema creation
from models.chat import Chat, ChatMessage  # Ensure Chat models are imported for schema creation
from models.memory import ConversationMemory, MemoryEmbedding, MemoryContext  # Ensure Memory models are imported
from models.rule import TradingRule, RuleCondition, RuleAction, RuleExecution  # Ensure Rule models are imported
from models.signal import TradingSignal, SignalValidation, SignalExecution  # Ensure Signal models are imported
from models.market import MarketPrice, Candlestick, MarketUpdate  # Ensure Market models are imported
from models.broker import BrokerConnection, Order, OrderExecution, Position  # Ensure Broker models are imported
from models.market_structure import MarketStructureEvent, LiquidityZone, OrderBlock, FairValueGap  # Ensure Market Structure models are imported
from models.alert import AlertLog  # Ensure Alert model is imported for schema creation
from routes.market_structure import router as market_structure_router
from routes.tradingview import router as tradingview_router
from routes.user import router as user_router

logger = get_logger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        FastAPI: Configured FastAPI application instance.
    """
    # Configure logging using application settings
    configure_logging(settings.LOG_LEVEL)

    app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG)

    # Include routers
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(chat_router)
    app.include_router(memory_router)
    app.include_router(rule_router)
    app.include_router(signal_router)
    app.include_router(market_router)
    app.include_router(broker_router)
    app.include_router(market_structure_router)
    app.include_router(tradingview_router)
    app.include_router(user_router)
    # Include SMC routes (Phase 3)
    try:
        from routes.smc import router as smc_router

        app.include_router(smc_router)
    except Exception:
        logger.warning("SMC router not available at startup; continue without it")

    # SMC Trainer routes (Phase 3 training)
    try:
        from routes.smc_trainer import router as smc_trainer_router

        app.include_router(smc_trainer_router)
    except Exception:
        logger.warning("SMC Trainer router not available at startup; continue without it")

    # Reasoning engine routes
    try:
        from routes.reasoning import router as reasoning_router

        app.include_router(reasoning_router)
    except Exception:
        logger.warning("Reasoning router not available at startup; continue without it")

    # Explainable reasoning route (dry-run explain)
    try:
        from routes.reasoning_explain import router as reasoning_explain_router

        app.include_router(reasoning_explain_router)
    except Exception:
        logger.warning("Reasoning explain router not available at startup; continue without it")

    # Real-time stream routes
    try:
        from routes.stream import router as stream_router

        app.include_router(stream_router)
    except Exception:
        logger.warning("Stream router not available at startup; continue without it")

    # Alerts routes
    try:
        from routes.alerts import router as alerts_router

        app.include_router(alerts_router)
    except Exception:
        logger.warning("Alerts router not available at startup; continue without it")

    # Phase 8 Dashboard routes
    try:
        from routes.dashboard import router as dashboard_router

        app.include_router(dashboard_router)
    except Exception:
        logger.warning("Dashboard router not available at startup; continue without it")

    # Phase 8 Training routes
    try:
        from routes.training import router as training_router

        app.include_router(training_router)
    except Exception:
        logger.warning("Training router not available at startup; continue without it")

    # Phase 8 Strategy Manager routes
    try:
        from routes.strategies import router as strategies_router

        app.include_router(strategies_router)
    except Exception:
        logger.warning("Strategies router not available at startup; continue without it")


    @app.on_event("startup")
    async def on_startup() -> None:
        """Application startup event handler.

        Currently logs startup and starts alert scheduler. Database initialization 
        is handled separately by database.init_db when invoked explicitly during 
        deployment or development.
        """
        logger.info("Starting %s (debug=%s)", settings.APP_NAME, settings.DEBUG)
        
        # Start alert scheduler for scheduled rules
        try:
            from services.alert_scheduler import start_alert_scheduler
            await start_alert_scheduler()
        except Exception as exc:
            logger.warning("Failed to start alert scheduler: %s", exc)

    @app.on_event("shutdown")
    async def on_shutdown() -> None:
        """Application shutdown event handler which logs shutdown event and stops scheduler."""
        logger.info("Shutting down %s", settings.APP_NAME)
        
        # Stop alert scheduler
        try:
            from services.alert_scheduler import stop_alert_scheduler
            await stop_alert_scheduler()
        except Exception as exc:
            logger.warning("Failed to stop alert scheduler: %s", exc)

    return app


# Singleton app used by test clients and uvicorn
app: FastAPI = create_app()
