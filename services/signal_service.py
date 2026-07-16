"""Signal generation and validation service.

This module implements the reasoning engine that:
- Validates signals against user rules
- Generates trading signals with confidence scores
- Tracks signal validation and execution
- Calculates risk metrics
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.signal import (
    TradingSignal,
    SignalValidation,
    SignalExecution,
    SignalType,
    SignalStatus,
    SignalConfidence,
)
from models.rule import TradingRule, RuleStatus, OperatorType

logger = logging.getLogger(__name__)


class SignalService:
    """Service for signal generation, validation, and tracking.

    Implements the reasoning engine that validates market conditions
    against user rules and generates trading signals.
    """

    def __init__(self, session: AsyncSession):
        """Initialize SignalService with a database session.

        Args:
            session: AsyncSession for database operations.
        """
        self.session = session

    def _calculate_confidence_level(self, confidence_score: float) -> SignalConfidence:
        """Convert confidence score to confidence level.

        Args:
            confidence_score: Score from 0 to 100.

        Returns:
            SignalConfidence level.
        """
        if confidence_score >= 90:
            return SignalConfidence.VERY_HIGH
        elif confidence_score >= 75:
            return SignalConfidence.HIGH
        elif confidence_score >= 50:
            return SignalConfidence.MEDIUM
        else:
            return SignalConfidence.LOW

    def _build_signal_context(self, signal: TradingSignal) -> dict:
        """Build a signal context map for rule evaluation.

        Args:
            signal: TradingSignal instance to inspect.

        Returns:
            A dictionary mapping condition field names to values.
        """
        return {
            "signal_type": signal.signal_type.value if hasattr(signal.signal_type, "value") else str(signal.signal_type),
            "entry_price": signal.entry_price,
            "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit,
            "confidence_score": signal.confidence_score,
            "confidence_level": signal.confidence_level.value if hasattr(signal.confidence_level, "value") else str(signal.confidence_level),
            "market_structure": signal.market_structure or "",
            "reasoning": signal.reasoning or "",
            "trend_direction": getattr(signal, "trend_direction", ""),
            "trend_strength": getattr(signal, "trend_strength", ""),
            "session_label": getattr(signal, "session_label", ""),
            "session_support": getattr(signal, "session_support", ""),
        }

    def _coerce_value(self, raw_value: str):
        """Coerce raw condition value strings into numeric or boolean values as needed."""
        if raw_value is None:
            return None

        trimmed = raw_value.strip()
        lowered = trimmed.lower()
        if lowered in ("true", "false"):
            return lowered == "true"

        try:
            if "." in trimmed:
                return float(trimmed)
            return int(trimmed)
        except ValueError:
            pass

        return trimmed

    def _parse_list_value(self, raw_value: str) -> list[str]:
        """Parse a comma-separated value string into a trimmed list."""
        return [item.strip() for item in raw_value.split(",") if item.strip()]

    def _compare_values(self, left: object, operator: OperatorType, right: object) -> bool:
        """Compare two values using the rule condition operator."""
        if operator == OperatorType.EQUALS:
            return left == right
        if operator == OperatorType.NOT_EQUALS:
            return left != right
        if operator == OperatorType.GREATER_THAN:
            try:
                return float(left) > float(right)
            except (TypeError, ValueError):
                return False
        if operator == OperatorType.LESS_THAN:
            try:
                return float(left) < float(right)
            except (TypeError, ValueError):
                return False
        if operator == OperatorType.GREATER_EQUAL:
            try:
                return float(left) >= float(right)
            except (TypeError, ValueError):
                return False
        if operator == OperatorType.LESS_EQUAL:
            try:
                return float(left) <= float(right)
            except (TypeError, ValueError):
                return False
        if operator == OperatorType.CONTAINS:
            return str(right).lower() in str(left).lower()
        if operator == OperatorType.NOT_CONTAINS:
            return str(right).lower() not in str(left).lower()
        if operator == OperatorType.IN_LIST:
            if isinstance(left, list):
                return right in left
            if isinstance(right, str):
                return str(left) in self._parse_list_value(right)
            return False
        if operator == OperatorType.NOT_IN_LIST:
            if isinstance(left, list):
                return right not in left
            if isinstance(right, str):
                return str(left) not in self._parse_list_value(right)
            return True

        return False

    def _evaluate_condition(self, context: dict, condition) -> bool:
        """Evaluate a single rule condition against the provided signal context."""
        field_name = (condition.field_name or "").strip().lower()
        operator = condition.operator
        raw_value = condition.value

        if not field_name:
            return False

        left_value = context.get(field_name)
        right_value = self._coerce_value(raw_value)

        if left_value is None:
            # Allow empty string comparisons when the signal field is missing
            left_value = "" if operator in (OperatorType.EQUALS, OperatorType.NOT_EQUALS, OperatorType.CONTAINS, OperatorType.NOT_CONTAINS) else None

        return self._compare_values(left_value, operator, right_value)

    def _evaluate_rule(self, signal: TradingSignal, rule: TradingRule) -> tuple[bool, int, int]:
        """Evaluate a trading rule against a signal and return execution result.

        Args:
            signal: TradingSignal to validate.
            rule: TradingRule with conditions.

        Returns:
            Tuple containing (passed, number_of_conditions_met, total_conditions).
        """
        context = self._build_signal_context(signal)
        conditions = sorted(rule.conditions, key=lambda condition: getattr(condition, "order", 0))
        total = len(conditions)

        if total == 0:
            return True, 0, 0

        passed_conditions = sum(1 for condition in conditions if self._evaluate_condition(context, condition))
        if rule.condition_logic.upper() == "OR":
            passed = passed_conditions > 0
        else:
            passed = passed_conditions == total

        return passed, passed_conditions, total

    async def create_signal(
        self,
        user_id: int,
        signal_type: SignalType,
        entry_price: float,
        stop_loss: float,
        take_profit: float,
        confidence_score: float,
        reasoning: str,
        chat_id: Optional[int] = None,
        market_structure: Optional[str] = None,
    ) -> Optional[TradingSignal]:
        """Create a new trading signal.

        Args:
            user_id: ID of the user who owns the signal.
            signal_type: Type of signal (buy or sell).
            entry_price: Entry price level.
            stop_loss: Stop loss level.
            take_profit: Take profit target.
            confidence_score: Confidence score (0-100).
            reasoning: Explanation of why signal was generated.
            chat_id: Optional associated chat.
            market_structure: Optional market structure context.

        Returns:
            Created TradingSignal, or None on error.
        """
        try:
            # Calculate risk/reward ratio
            if signal_type == SignalType.BUY:
                risk = abs(entry_price - stop_loss)
                reward = abs(take_profit - entry_price)
            else:  # SELL
                risk = abs(stop_loss - entry_price)
                reward = abs(entry_price - take_profit)

            risk_reward_ratio = reward / risk if risk > 0 else 0

            # Create signal
            signal = TradingSignal(
                user_id=user_id,
                chat_id=chat_id,
                signal_type=signal_type,
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                confidence_score=confidence_score,
                confidence_level=self._calculate_confidence_level(confidence_score),
                reasoning=reasoning,
                market_structure=market_structure,
                risk_reward_ratio=risk_reward_ratio,
            )

            self.session.add(signal)
            await self.session.flush()
            await self.session.refresh(signal)

            logger.info(
                "Signal created: id=%s, user_id=%s, type=%s, confidence=%s%%",
                signal.id,
                user_id,
                signal_type,
                confidence_score,
            )
            return signal
        except Exception as exc:
            logger.exception("Error creating signal: %s", exc)
            return None

    async def get_signal(
        self,
        signal_id: int,
        user_id: int,
    ) -> Optional[TradingSignal]:
        """Retrieve a specific signal.

        Args:
            signal_id: ID of the signal.
            user_id: ID of the user (for authorization).

        Returns:
            TradingSignal, or None if not found or unauthorized.
        """
        try:
            stmt = select(TradingSignal).where(
                and_(
                    TradingSignal.id == signal_id,
                    TradingSignal.user_id == user_id,
                )
            )
            result = await self.session.execute(stmt)
            signal = result.scalar_one_or_none()
            return signal
        except Exception as exc:
            logger.exception("Error retrieving signal %s: %s", signal_id, exc)
            return None

    async def list_user_signals(
        self,
        user_id: int,
        signal_type: Optional[SignalType] = None,
        status: Optional[SignalStatus] = None,
        limit: int = 100,
        offset: int = 0,
        include_relations: bool = False,
    ) -> list[TradingSignal]:
        """List signals for a user with optional filters.

        Args:
            user_id: ID of the user.
            signal_type: Optional filter by signal type.
            status: Optional filter by status.
            limit: Maximum number of results.
            offset: Number of results to skip.
            include_relations: Whether to eagerly load validations and executions.

        Returns:
            List of TradingSignal instances.
        """
        try:
            conditions = [TradingSignal.user_id == user_id]

            if signal_type is not None:
                conditions.append(TradingSignal.signal_type == signal_type)

            if status is not None:
                conditions.append(TradingSignal.status == status)

            stmt = (
                select(TradingSignal)
                .where(and_(*conditions))
                .order_by(TradingSignal.generated_at.desc())
                .limit(limit)
                .offset(offset)
            )

            if include_relations:
                stmt = stmt.options(
                    selectinload(TradingSignal.validations),
                    selectinload(TradingSignal.executions),
                )

            result = await self.session.execute(stmt)
            signals = result.scalars().all()
            return signals
        except Exception as exc:
            logger.exception("Error listing signals for user %s: %s", user_id, exc)
            return []

    async def evaluate_signal_rules(
        self,
        user_id: int,
        signal: TradingSignal,
        rules: Optional[list[TradingRule]] = None,
    ) -> dict:
        """Evaluate user rules against a candidate signal without persisting results.

        Args:
            user_id: ID of the user for rule scope.
            signal: Candidate TradingSignal instance.
            rules: Optional list of rules to evaluate.

        Returns:
            Evaluation summary with pass rates and rule details.
        """
        try:
            if rules is None:
                stmt = select(TradingRule).options(selectinload(TradingRule.conditions)).where(
                    and_(
                        TradingRule.user_id == user_id,
                        TradingRule.status == RuleStatus.ACTIVE,
                        TradingRule.is_enabled == True,
                    )
                )
                result = await self.session.execute(stmt)
                rules = result.scalars().all()

            rules_passed = 0
            total_rules = len(rules)
            rule_results = []

            for rule in rules:
                passed, conditions_met, total_conditions = self._evaluate_rule(signal, rule)
                rule_results.append(
                    {
                        "rule_id": rule.id,
                        "rule_name": rule.name,
                        "passed": passed,
                        "conditions_met": conditions_met,
                        "total_conditions": total_conditions,
                        "condition_logic": rule.condition_logic,
                    }
                )
                if passed:
                    rules_passed += 1

            pass_rate = 100.0 if total_rules == 0 else (rules_passed / total_rules * 100)
            return {
                "rules_passed": rules_passed,
                "total_rules": total_rules,
                "pass_rate": pass_rate,
                "rule_details": rule_results,
            }
        except Exception as exc:
            logger.exception("Error evaluating rules for signal candidate: %s", exc)
            return {"error": str(exc)}

    async def validate_signal(
        self,
        signal_id: int,
        user_id: int,
        rules: Optional[list[TradingRule]] = None,
    ) -> dict:
        """Validate a signal against user rules.

        Args:
            signal_id: ID of the signal.
            user_id: ID of the user.
            rules: Optional list of rules to validate against (if None, fetch from DB).

        Returns:
            Dictionary with validation results.
        """
        try:
            signal = await self.get_signal(signal_id, user_id)
            if not signal:
                return {"error": "Signal not found"}

            # Get active rules if not provided
            if rules is None:
                stmt = select(TradingRule).options(selectinload(TradingRule.conditions)).where(
                    and_(
                        TradingRule.user_id == user_id,
                        TradingRule.status == RuleStatus.ACTIVE,
                        TradingRule.is_enabled == True,
                    )
                )
                result = await self.session.execute(stmt)
                rules = result.scalars().all()

            # Validate against rules
            rules_passed = 0
            total_rules = len(rules)

            for rule in rules:
                passed, conditions_met, total_conditions = self._evaluate_rule(signal, rule)
                impact = float(rule.priority + 1) if passed else -float(rule.priority + 1) * 2
                message = (
                    f"Rule '{rule.name}' passed ({conditions_met}/{total_conditions})"
                    if passed
                    else f"Rule '{rule.name}' failed ({conditions_met}/{total_conditions})"
                )

                validation = SignalValidation(
                    signal_id=signal_id,
                    rule_id=rule.id,
                    rule_name=rule.name,
                    passed=passed,
                    message=message,
                    impact_on_confidence=impact,
                )
                self.session.add(validation)

                if passed:
                    rules_passed += 1

            # Update signal with validation results
            signal.rules_satisfied = rules_passed
            signal.total_rules_checked = total_rules

            await self.session.flush()

            return {
                "signal_id": signal_id,
                "rules_passed": rules_passed,
                "total_rules": total_rules,
                "pass_rate": 100.0 if total_rules == 0 else (rules_passed / total_rules * 100),
            }
        except Exception as exc:
            logger.exception("Error validating signal %s: %s", signal_id, exc)
            return {"error": str(exc)}

    async def update_signal_status(
        self,
        signal_id: int,
        user_id: int,
        status: SignalStatus,
    ) -> Optional[TradingSignal]:
        """Update the status of a signal.

        Args:
            signal_id: ID of the signal.
            user_id: ID of the user.
            status: New status.

        Returns:
            Updated TradingSignal, or None on error.
        """
        try:
            signal = await self.get_signal(signal_id, user_id)
            if not signal:
                return None

            signal.status = status

            # Set timestamp based on status
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)

            if status == SignalStatus.TRIGGERED:
                signal.triggered_at = now
            elif status == SignalStatus.CLOSED:
                signal.closed_at = now

            await self.session.flush()
            await self.session.refresh(signal)

            logger.info("Signal status updated: id=%s, status=%s", signal_id, status)
            return signal
        except Exception as exc:
            logger.exception("Error updating signal status: %s", exc)
            return None

    async def record_execution(
        self,
        signal_id: int,
        user_id: int,
        order_id: Optional[int] = None,
        filled_price: Optional[float] = None,
        filled_quantity: Optional[float] = None,
        pnl: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> Optional[SignalExecution]:
        """Record execution of a signal.

        Args:
            signal_id: ID of the signal.
            user_id: ID of the user.
            filled_price: Price at which order was filled.
            filled_quantity: Quantity filled.
            pnl: Profit or loss.
            notes: Optional notes.

        Returns:
            Created SignalExecution, or None on error.
        """
        try:
            signal = await self.get_signal(signal_id, user_id)
            if not signal:
                return None

            # Calculate PnL percentage if possible
            pnl_percent = None
            if pnl is not None and filled_price is not None and filled_price != 0:
                pnl_percent = (pnl / filled_price) * 100

            was_profitable = None
            if pnl is not None:
                was_profitable = pnl > 0

            execution = SignalExecution(
                signal_id=signal_id,
                order_id=str(order_id) if order_id is not None else None,
                filled_price=filled_price,
                filled_quantity=filled_quantity,
                pnl=pnl,
                pnl_percent=pnl_percent,
                was_profitable=was_profitable,
                notes=notes,
            )

            self.session.add(execution)

            if signal.status == SignalStatus.PENDING:
                signal.status = SignalStatus.TRIGGERED
                signal.triggered_at = datetime.now(timezone.utc)

            await self.session.flush()
            await self.session.refresh(execution)

            logger.info(
                "Signal execution recorded: signal_id=%s, pnl=%s, profitable=%s",
                signal_id,
                pnl,
                was_profitable,
            )
            return execution
        except Exception as exc:
            logger.exception("Error recording signal execution: %s", exc)
            return None

    async def get_signal_stats(self, user_id: int) -> dict:
        """Get trading signal statistics for a user.

        Args:
           user_id: ID of the user.

        Returns:
           Dictionary with signal statistics and performance metrics.
        """
        try:
           # Fetch signals once for metrics
           stmt_signals = select(TradingSignal).where(TradingSignal.user_id == user_id)
           result = await self.session.execute(stmt_signals)
           signals = result.scalars().all()

           total_signals = len(signals)
           buy_signals = len([s for s in signals if s.signal_type == SignalType.BUY])
           sell_signals = len([s for s in signals if s.signal_type == SignalType.SELL])
           triggered_signals = len([s for s in signals if s.status == SignalStatus.TRIGGERED])
           pending_signals = len([s for s in signals if s.status == SignalStatus.PENDING])

           average_confidence = (
               sum(s.confidence_score for s in signals) / total_signals if total_signals else 0.0
           )
           average_rr = (
               sum(s.risk_reward_ratio for s in signals) / total_signals if total_signals else 0.0
           )

           # Execution performance metrics
           stmt_executions = select(SignalExecution).join(TradingSignal).where(
               TradingSignal.user_id == user_id,
           )
           exec_result = await self.session.execute(stmt_executions)
           executions = exec_result.scalars().all()

           total_executions = len(executions)
           profitable_executions = len([e for e in executions if e.was_profitable is True])
           losing_executions = len([e for e in executions if e.was_profitable is False])
           total_pnl = sum(e.pnl or 0.0 for e in executions)
           average_pnl = total_pnl / total_executions if total_executions else 0.0
           average_pnl_percent = (
               sum(e.pnl_percent or 0.0 for e in executions) / total_executions
               if total_executions
               else 0.0
           )
           win_rate = (profitable_executions / total_executions * 100) if total_executions else 0.0

           return {
               "total_signals": total_signals,
               "buy_signals": buy_signals,
               "sell_signals": sell_signals,
               "triggered_signals": triggered_signals,
               "pending_signals": pending_signals,
               "average_confidence": average_confidence,
               "average_risk_reward_ratio": average_rr,
               "total_executions": total_executions,
               "profitable_executions": profitable_executions,
               "losing_executions": losing_executions,
               "win_rate": win_rate,
               "total_pnl": total_pnl,
               "average_pnl": average_pnl,
               "average_pnl_percent": average_pnl_percent,
           }
        except Exception as exc:
           logger.exception("Error getting signal stats: %s", exc)
           return {}
