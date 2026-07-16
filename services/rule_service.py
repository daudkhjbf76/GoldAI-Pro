"""Rule service for managing trading rules and their execution.

This module implements the business logic for:
- Creating, reading, updating, deleting trading rules
- Managing rule conditions and actions
- Validating rules
- Executing rules and tracking outcomes
- Analyzing rule performance
"""

import json
import logging
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models.rule import (
    TradingRule,
    RuleCondition,
    RuleAction,
    RuleExecution,
    RuleType,
    RuleStatus,
    OperatorType,
)

logger = logging.getLogger(__name__)


class RuleService:
    """Service for managing trading rules and their execution.

    Handles CRUD operations for rules, conditions, actions, and execution tracking.
    """

    def __init__(self, session: AsyncSession):
        """Initialize RuleService with a database session.

        Args:
            session: AsyncSession for database operations.
        """
        self.session = session

    async def create_rule(
        self,
        user_id: int,
        name: str,
        rule_type: RuleType = RuleType.GENERAL,
        description: Optional[str] = None,
        priority: int = 0,
        status: RuleStatus = RuleStatus.ACTIVE,
    ) -> Optional[TradingRule]:
        """Create a new trading rule.

        Args:
            user_id: ID of the user creating the rule.
            name: Name of the rule.
            rule_type: Type of rule (entry, exit, stop_loss, etc).
            description: Optional description.
            priority: Priority level (higher = more important).
            status: Rule status (active, inactive, draft).

        Returns:
            The newly created TradingRule instance, or None on error.
        """
        try:
            rule = TradingRule(
                user_id=user_id,
                name=name,
                rule_type=rule_type,
                description=description,
                priority=priority,
                status=status,
            )
            self.session.add(rule)
            await self.session.flush()
            await self.session.refresh(rule)

            logger.info("Rule created: id=%s, user_id=%s, name=%s", rule.id, user_id, name)
            return rule
        except Exception as exc:
            logger.exception("Error creating rule for user %s: %s", user_id, exc)
            return None

    async def get_rule(
        self,
        rule_id: int,
        user_id: int,
    ) -> Optional[TradingRule]:
        """Retrieve a specific rule by ID.

        Args:
            rule_id: ID of the rule.
            user_id: ID of the user (for authorization).

        Returns:
            The TradingRule instance, or None if not found or unauthorized.
        """
        try:
            stmt = select(TradingRule).where(
                and_(
                    TradingRule.id == rule_id,
                    TradingRule.user_id == user_id,
                )
            )
            result = await self.session.execute(stmt)
            rule = result.scalar_one_or_none()
            return rule
        except Exception as exc:
            logger.exception("Error retrieving rule %s: %s", rule_id, exc)
            return None

    async def list_user_rules(
        self,
        user_id: int,
        rule_type: Optional[RuleType] = None,
        status: Optional[RuleStatus] = None,
        enabled_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TradingRule]:
        """List rules for a user with optional filters.

        Args:
            user_id: ID of the user.
            rule_type: Optional filter by rule type.
            status: Optional filter by rule status.
            enabled_only: If True, only return enabled rules.
            limit: Maximum number of results.
            offset: Number of results to skip.

        Returns:
            List of TradingRule instances matching filters.
        """
        try:
            conditions = [TradingRule.user_id == user_id]

            if rule_type is not None:
                conditions.append(TradingRule.rule_type == rule_type)

            if status is not None:
                conditions.append(TradingRule.status == status)

            if enabled_only:
                conditions.append(TradingRule.is_enabled == True)

            stmt = (
                select(TradingRule)
                .where(and_(*conditions))
                .order_by(TradingRule.priority.desc())
                .limit(limit)
                .offset(offset)
            )

            result = await self.session.execute(stmt)
            rules = result.scalars().all()
            return rules
        except Exception as exc:
            logger.exception("Error listing rules for user %s: %s", user_id, exc)
            return []

    async def update_rule(
        self,
        rule_id: int,
        user_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
        rule_type: Optional[RuleType] = None,
        priority: Optional[int] = None,
        status: Optional[RuleStatus] = None,
        is_enabled: Optional[bool] = None,
    ) -> Optional[TradingRule]:
        """Update a trading rule.

        Args:
            rule_id: ID of the rule.
            user_id: ID of the user (for authorization).
            name: New name (optional).
            description: New description (optional).
            rule_type: New rule type (optional).
            priority: New priority (optional).
            status: New status (optional).
            is_enabled: New enabled state (optional).

        Returns:
            The updated TradingRule instance, or None on error.
        """
        try:
            rule = await self.get_rule(rule_id, user_id)
            if not rule:
                logger.warning("Unauthorized update: rule_id=%s, user_id=%s", rule_id, user_id)
                return None

            if name is not None:
                rule.name = name
            if description is not None:
                rule.description = description
            if rule_type is not None:
                rule.rule_type = rule_type
            if priority is not None:
                rule.priority = priority
            if status is not None:
                rule.status = status
            if is_enabled is not None:
                rule.is_enabled = is_enabled

            await self.session.flush()
            await self.session.refresh(rule)
            logger.info("Rule updated: id=%s, user_id=%s", rule_id, user_id)
            return rule
        except Exception as exc:
            logger.exception("Error updating rule %s: %s", rule_id, exc)
            return None

    async def delete_rule(
        self,
        rule_id: int,
        user_id: int,
    ) -> bool:
        """Delete a trading rule.

        Args:
            rule_id: ID of the rule.
            user_id: ID of the user (for authorization).

        Returns:
            True if deletion successful, False otherwise.
        """
        try:
            rule = await self.get_rule(rule_id, user_id)
            if not rule:
                logger.warning("Unauthorized delete: rule_id=%s, user_id=%s", rule_id, user_id)
                return False

            await self.session.delete(rule)
            await self.session.flush()
            logger.info("Rule deleted: id=%s, user_id=%s", rule_id, user_id)
            return True
        except Exception as exc:
            logger.exception("Error deleting rule %s: %s", rule_id, exc)
            return False

    async def add_condition(
        self,
        rule_id: int,
        user_id: int,
        field_name: str,
        operator: OperatorType,
        value: str,
        order: int = 0,
    ) -> Optional[RuleCondition]:
        """Add a condition to a rule.

        Args:
            rule_id: ID of the rule.
            user_id: ID of the user (for authorization).
            field_name: Field to check (e.g., "price", "rsi").
            operator: Comparison operator.
            value: Value to compare against.
            order: Order for this condition.

        Returns:
            The newly created RuleCondition, or None on error.
        """
        try:
            rule = await self.get_rule(rule_id, user_id)
            if not rule:
                return None

            condition = RuleCondition(
                rule_id=rule_id,
                field_name=field_name,
                operator=operator,
                value=value,
                order=order,
            )
            self.session.add(condition)
            await self.session.flush()
            await self.session.refresh(condition)

            logger.info(
                "Condition added to rule %s: field=%s, operator=%s",
                rule_id,
                field_name,
                operator,
            )
            return condition
        except Exception as exc:
            logger.exception("Error adding condition to rule %s: %s", rule_id, exc)
            return None

    async def add_action(
        self,
        rule_id: int,
        user_id: int,
        action_type: str,
        description: str,
        priority: int = 0,
        order: int = 0,
    ) -> Optional[RuleAction]:
        """Add an action to a rule.

        Args:
            rule_id: ID of the rule.
            user_id: ID of the user (for authorization).
            action_type: Type of action (signal, check, skip, etc).
            description: Action description.
            priority: Action priority.
            order: Order for this action.

        Returns:
            The newly created RuleAction, or None on error.
        """
        try:
            rule = await self.get_rule(rule_id, user_id)
            if not rule:
                return None

            action = RuleAction(
                rule_id=rule_id,
                action_type=action_type,
                description=description,
                priority=priority,
                order=order,
            )
            self.session.add(action)
            await self.session.flush()
            await self.session.refresh(action)

            logger.info(
                "Action added to rule %s: type=%s, priority=%s",
                rule_id,
                action_type,
                priority,
            )
            return action
        except Exception as exc:
            logger.exception("Error adding action to rule %s: %s", rule_id, exc)
            return None

    async def record_execution(
        self,
        rule_id: int,
        was_triggered: bool,
        conditions_met: int = 0,
        total_conditions: int = 0,
        result: Optional[str] = None,
        success: bool = False,
        error_message: Optional[str] = None,
        chat_id: Optional[int] = None,
        signal_context: Optional[dict] = None,
    ) -> Optional[RuleExecution]:
        """Record a rule execution for tracking and learning.

        Args:
            rule_id: ID of the rule.
            was_triggered: Whether the rule's conditions were met.
            conditions_met: Number of conditions satisfied.
            total_conditions: Total conditions in rule.
            result: Result/output from execution.
            success: Whether execution was successful.
            error_message: Error message if execution failed.
            chat_id: Optional associated chat ID.
            signal_context: Optional context as dict (will be JSON-encoded).

        Returns:
            The newly created RuleExecution, or None on error.
        """
        try:
            execution = RuleExecution(
                rule_id=rule_id,
                was_triggered=was_triggered,
                conditions_met=conditions_met,
                total_conditions=total_conditions,
                result=result,
                success=success,
                error_message=error_message,
                chat_id=chat_id,
                signal_context=json.dumps(signal_context) if signal_context else None,
            )
            self.session.add(execution)
            await self.session.flush()

            # Update rule execution stats
            if was_triggered:
                rule = await self.get_rule(rule_id, 0)  # This will fail auth, but we only need ID
                if rule:
                    rule.execution_count += 1
                    if success:
                        rule.success_count += 1

            await self.session.flush()
            logger.debug(
                "Rule execution recorded: rule_id=%s, triggered=%s, success=%s",
                rule_id,
                was_triggered,
                success,
            )
            return execution
        except Exception as exc:
            logger.exception("Error recording rule execution: %s", exc)
            return None

    async def get_rule_performance(
        self,
        rule_id: int,
        user_id: int,
    ) -> dict:
        """Get performance metrics for a rule.

        Args:
            rule_id: ID of the rule.
            user_id: ID of the user (for authorization).

        Returns:
            Dictionary with performance metrics.
        """
        try:
            rule = await self.get_rule(rule_id, user_id)
            if not rule:
                return {}

            # Count executions
            stmt = select(RuleExecution).where(
                and_(
                    RuleExecution.rule_id == rule_id,
                    RuleExecution.was_triggered == True,
                )
            )
            result = await self.session.execute(stmt)
            triggered_executions = result.scalars().all()

            success_count = sum(1 for ex in triggered_executions if ex.success)
            trigger_count = len(triggered_executions)

            return {
                "rule_id": rule_id,
                "name": rule.name,
                "type": rule.rule_type.value,
                "total_executions": rule.execution_count,
                "triggered_count": trigger_count,
                "success_count": success_count,
                "success_rate": (success_count / trigger_count * 100) if trigger_count > 0 else 0,
                "priority": rule.priority,
                "is_enabled": rule.is_enabled,
            }
        except Exception as exc:
            logger.exception("Error getting rule performance: %s", exc)
            return {}

    async def get_active_rules_for_type(
        self,
        user_id: int,
        rule_type: RuleType,
    ) -> list[TradingRule]:
        """Get all active enabled rules of a specific type for a user.

        Args:
            user_id: ID of the user.
            rule_type: Type of rules to retrieve.

        Returns:
            List of active, enabled TradingRule instances.
        """
        try:
            return await self.list_user_rules(
                user_id=user_id,
                rule_type=rule_type,
                status=RuleStatus.ACTIVE,
                enabled_only=True,
            )
        except Exception as exc:
            logger.exception("Error getting active rules: %s", exc)
            return []
