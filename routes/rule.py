"""API routes for rule management endpoints.

Provides HTTP endpoints for:
- Creating, reading, updating, deleting trading rules
- Managing rule conditions and actions
- Tracking rule executions and performance
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from database.connection import get_session
from routes.dependencies import get_current_user
from routes.rule_schemas import (
    TradingRuleCreate,
    TradingRuleUpdate,
    TradingRuleResponse,
    TradingRuleDetailResponse,
    RuleListResponse,
    RuleConditionCreate,
    RuleConditionResponse,
    RuleActionCreate,
    RuleActionResponse,
    RulePerformanceResponse,
    RuleExecutionResponse,
)
from services.rule_service import RuleService
from models.rule import RuleType, RuleStatus, OperatorType
from models.user import User
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/rules", tags=["rules"])


@router.post(
    "",
    response_model=TradingRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new trading rule",
)
async def create_rule(
    rule_data: TradingRuleCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TradingRuleResponse:
    """Create a new trading rule for the current user.

    Args:
        rule_data: Rule creation data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created TradingRuleResponse.

    Raises:
        HTTPException: If rule creation fails.
    """
    service = RuleService(session)

    rule = await service.create_rule(
        user_id=current_user.id,
        name=rule_data.name,
        rule_type=rule_data.rule_type,
        description=rule_data.description,
        priority=rule_data.priority,
        status=rule_data.status,
    )

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create rule",
        )

    await session.commit()
    return TradingRuleResponse.model_validate(rule)


@router.get(
    "/{rule_id}",
    response_model=TradingRuleDetailResponse,
    summary="Get a specific trading rule",
)
async def get_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TradingRuleDetailResponse:
    """Retrieve a specific trading rule by ID.

    Args:
        rule_id: ID of the rule.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        TradingRuleDetailResponse with conditions and actions.

    Raises:
        HTTPException: If rule not found or unauthorized.
    """
    service = RuleService(session)
    rule = await service.get_rule(rule_id, current_user.id)

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    return TradingRuleDetailResponse.model_validate(rule)


@router.get(
    "",
    response_model=RuleListResponse,
    summary="List user's trading rules",
)
async def list_rules(
    rule_type: Optional[RuleType] = None,
    status_filter: Optional[RuleStatus] = None,
    enabled_only: bool = False,
    limit: int = 100,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RuleListResponse:
    """List all trading rules for the current user.

    Args:
        rule_type: Optional filter by rule type.
        status_filter: Optional filter by status.
        enabled_only: If True, only return enabled rules.
        limit: Maximum number of results.
        offset: Number of results to skip.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        RuleListResponse with rules and pagination info.
    """
    service = RuleService(session)
    rules = await service.list_user_rules(
        user_id=current_user.id,
        rule_type=rule_type,
        status=status_filter,
        enabled_only=enabled_only,
        limit=limit,
        offset=offset,
    )

    return RuleListResponse(
        rules=[TradingRuleResponse.model_validate(r) for r in rules],
        total=len(rules),
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/{rule_id}",
    response_model=TradingRuleResponse,
    summary="Update a trading rule",
)
async def update_rule(
    rule_id: int,
    rule_data: TradingRuleUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TradingRuleResponse:
    """Update a trading rule.

    Args:
        rule_id: ID of the rule.
        rule_data: Update data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Updated TradingRuleResponse.

    Raises:
        HTTPException: If rule not found or unauthorized.
    """
    service = RuleService(session)
    rule = await service.update_rule(
        rule_id=rule_id,
        user_id=current_user.id,
        name=rule_data.name,
        description=rule_data.description,
        rule_type=rule_data.rule_type,
        priority=rule_data.priority,
        status=rule_data.status,
        is_enabled=rule_data.is_enabled,
    )

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    await session.commit()
    return TradingRuleResponse.model_validate(rule)


@router.delete(
    "/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a trading rule",
)
async def delete_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a trading rule.

    Args:
        rule_id: ID of the rule.
        current_user: Authenticated user.
        session: Database session.

    Raises:
        HTTPException: If rule not found or unauthorized.
    """
    service = RuleService(session)
    success = await service.delete_rule(rule_id, current_user.id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    await session.commit()


@router.post(
    "/{rule_id}/conditions",
    response_model=RuleConditionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a condition to a rule",
)
async def add_condition(
    rule_id: int,
    condition_data: RuleConditionCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RuleConditionResponse:
    """Add a condition to a trading rule.

    Args:
        rule_id: ID of the rule.
        condition_data: Condition data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created RuleConditionResponse.

    Raises:
        HTTPException: If rule not found or unauthorized.
    """
    service = RuleService(session)
    condition = await service.add_condition(
        rule_id=rule_id,
        user_id=current_user.id,
        field_name=condition_data.field_name,
        operator=condition_data.operator,
        value=condition_data.value,
        order=condition_data.order,
    )

    if not condition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    await session.commit()
    return RuleConditionResponse.model_validate(condition)


@router.post(
    "/{rule_id}/actions",
    response_model=RuleActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an action to a rule",
)
async def add_action(
    rule_id: int,
    action_data: RuleActionCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RuleActionResponse:
    """Add an action to a trading rule.

    Args:
        rule_id: ID of the rule.
        action_data: Action data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created RuleActionResponse.

    Raises:
        HTTPException: If rule not found or unauthorized.
    """
    service = RuleService(session)
    action = await service.add_action(
        rule_id=rule_id,
        user_id=current_user.id,
        action_type=action_data.action_type,
        description=action_data.description,
        priority=action_data.priority,
        order=action_data.order,
    )

    if not action:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    await session.commit()
    return RuleActionResponse.model_validate(action)


@router.get(
    "/{rule_id}/performance",
    response_model=RulePerformanceResponse,
    summary="Get rule performance metrics",
)
async def get_performance(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> RulePerformanceResponse:
    """Get performance metrics for a trading rule.

    Args:
        rule_id: ID of the rule.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        RulePerformanceResponse with metrics.

    Raises:
        HTTPException: If rule not found or unauthorized.
    """
    service = RuleService(session)
    performance = await service.get_rule_performance(rule_id, current_user.id)

    if not performance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rule not found",
        )

    return RulePerformanceResponse(**performance)
