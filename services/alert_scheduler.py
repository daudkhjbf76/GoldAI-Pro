"""Background scheduler for alert rules.

Monitors alert rules and triggers them on schedule.
"""
import logging
import asyncio
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from models.alert import AlertRule
from services.alert_service import AlertService
from config.settings import DATABASE_URL

logger = logging.getLogger(__name__)


class AlertScheduler:
    """Background task scheduler for alert rules with schedule_at."""

    def __init__(self, db_url: str = DATABASE_URL, poll_interval: int = 60) -> None:
        """Initialize scheduler with DB connection and poll interval.
        
        Args:
            db_url: Database URL for async SQLAlchemy
            poll_interval: Seconds between scheduler polls (default 60)
        """
        self.db_url = db_url
        self.poll_interval = poll_interval
        self.engine = None
        self.session_maker = None
        self.running = False

    async def start(self) -> None:
        """Start the background scheduler."""
        self.engine = create_async_engine(self.db_url, echo=False)
        self.session_maker = sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)
        self.running = True
        logger.info("Alert scheduler started with %d second poll interval", self.poll_interval)
        await self._run()

    async def stop(self) -> None:
        """Stop the background scheduler."""
        self.running = False
        if self.engine:
            await self.engine.dispose()
        logger.info("Alert scheduler stopped")

    async def _run(self) -> None:
        """Main scheduler loop."""
        while self.running:
            try:
                async with self.session_maker() as session:
                    await self._check_scheduled_rules(session)
            except Exception as exc:
                logger.exception("Error in alert scheduler loop: %s", exc)
            
            await asyncio.sleep(self.poll_interval)

    async def _check_scheduled_rules(self, session: AsyncSession) -> None:
        """Check for rules that should trigger now."""
        now = datetime.utcnow()
        
        # Find enabled rules with schedule_at in the past (not yet triggered)
        stmt = select(AlertRule).where(
            AlertRule.enabled == True,
            AlertRule.schedule_at != None,
            AlertRule.schedule_at <= now,
        )
        result = await session.execute(stmt)
        rules = result.scalars().all()
        
        for rule in rules:
            try:
                svc = AlertService(session)
                message = f"Scheduled alert: {rule.name}"
                result = await svc.trigger_rule(rule, message=message, user_id=rule.user_id)
                logger.info("Triggered scheduled rule %s: %s", rule.id, result.get("success", False))
                
                # Clear schedule_at to prevent re-triggering
                rule.schedule_at = None
                await session.flush()
            except Exception as exc:
                logger.exception("Failed to trigger scheduled rule %s: %s", rule.id, exc)


# Global scheduler instance
_scheduler: Optional[AlertScheduler] = None


async def get_scheduler() -> AlertScheduler:
    """Get or create global scheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AlertScheduler()
    return _scheduler


async def start_alert_scheduler() -> None:
    """Start the global alert scheduler (call during app startup)."""
    scheduler = await get_scheduler()
    # Run in background task without await
    asyncio.create_task(scheduler.start())
    logger.info("Alert scheduler background task created")


async def stop_alert_scheduler() -> None:
    """Stop the global alert scheduler (call during app shutdown)."""
    global _scheduler
    if _scheduler:
        await _scheduler.stop()
        _scheduler = None
