"""Service for managing alert rules and triggering alerts.

This is a lightweight rules manager that delegates sending to NotificationService
and persists rule definitions. It keeps logic small and testable.
"""
from __future__ import annotations

import logging
from typing import Optional, List
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from alerts.notification_service import NotificationService
from models.alert import AlertRule, AlertLog

logger = logging.getLogger(__name__)


class AlertService:
    """Manage AlertRules and trigger alerts using NotificationService."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize with optional DB session."""
        self.session = session
        self.notifier = NotificationService(session)

    async def create_rule(
        self,
        user_id: Optional[int],
        name: str,
        channel: str,
        enabled: bool = True,
        min_confidence: Optional[float] = None,
        min_pass_rate: Optional[float] = None,
        schedule_at: Optional[datetime] = None,
    ) -> Optional[AlertRule]:
        """Create and persist a new AlertRule.

        Args:
            user_id: owner of the rule (nullable for global rules)
            name: short human name
            channel: delivery channel ("telegram", "email", "push")
            enabled: whether rule is active
            min_confidence: optional minimum confidence for signal alerts
            min_pass_rate: optional minimum rule pass rate for signal alerts
            schedule_at: optional datetime when rule should run once

        Returns:
            Persisted AlertRule or None on failure.
        """
        try:
            rule = AlertRule(
                user_id=user_id,
                name=name,
                channel=channel,
                enabled=enabled,
                min_confidence=min_confidence,
                min_pass_rate=min_pass_rate,
                schedule_at=schedule_at,
            )
            self.session.add(rule)
            await self.session.flush()
            logger.info("Created alert rule %s for user %s", name, user_id)
            return rule
        except Exception as exc:
            logger.exception("Failed to create alert rule: %s", exc)
            await self.session.rollback()
            return None

    async def list_rules(self, user_id: Optional[int] = None) -> List[AlertRule]:
        """List alert rules for a user (or global rules when user_id is None)."""
        stmt = select(AlertRule)
        if user_id is not None:
            stmt = stmt.where(AlertRule.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_rule(self, rule_id: int) -> Optional[AlertRule]:
        """Retrieve an alert rule by id."""
        stmt = select(AlertRule).where(AlertRule.id == rule_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_rule(self, rule_id: int, **updates) -> Optional[AlertRule]:
        """Apply updates to an existing rule."""
        rule = await self.get_rule(rule_id)
        if not rule:
            return None
        for k, v in updates.items():
            if hasattr(rule, k):
                setattr(rule, k, v)
        try:
            await self.session.flush()
            return rule
        except Exception as exc:
            logger.exception("Failed to update alert rule %s: %s", rule_id, exc)
            await self.session.rollback()
            return None

    async def delete_rule(self, rule_id: int) -> bool:
        """Delete a rule by id."""
        rule = await self.get_rule(rule_id)
        if not rule:
            return False
        try:
            await self.session.delete(rule)
            await self.session.flush()
            return True
        except Exception as exc:
            logger.exception("Failed to delete alert rule %s: %s", rule_id, exc)
            await self.session.rollback()
            return False

    async def trigger_rule(self, rule: AlertRule, message: str, subject: Optional[str] = None, target: Optional[str] = None, user_id: Optional[int] = None) -> dict:
        """Trigger a rule immediately by sending an alert via NotificationService.

        Returns a dict describing the result for audit and delivery tracking.
        """
        channel = (rule.channel or "").lower()
        res = await self.notifier.send_alert(channel=channel, message=message, subject=subject, recipient=target, chat_id=target, device_token=target, user_id=user_id)
        
        # Log delivery attempt
        log_entry = AlertLog(
            user_id=user_id or rule.user_id,
            channel=channel,
            target=target,
            subject=subject,
            message=message,
            status="success" if res.success else "failed",
            details=res.message,
        )
        self.session.add(log_entry)
        await self.session.flush()
        
        return {"channel": res.channel, "success": res.success, "message": res.message, "metadata": res.metadata, "log_id": log_entry.id}

    async def get_delivery_history(self, rule_id: int, limit: int = 50) -> List[AlertLog]:
        """Get recent delivery logs for a rule."""
        stmt = select(AlertLog).where(AlertLog.user_id == rule_id).order_by(AlertLog.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_alert_stats(self, user_id: Optional[int] = None) -> dict:
        """Get statistics on alerts sent/failed for a user."""
        stmt = select(AlertLog.channel, AlertLog.status).order_by()
        if user_id:
            stmt = stmt.where(AlertLog.user_id == user_id)
        result = await self.session.execute(stmt)
        logs = result.all()
        
        stats = {
            "total": len(logs),
            "by_status": {"success": 0, "failed": 0},
            "by_channel": {},
        }
        for log in logs:
            channel, status = log
            stats["by_status"][status] = stats["by_status"].get(status, 0) + 1
            stats["by_channel"][channel] = stats["by_channel"].get(channel, 0) + 1
        
        return stats

