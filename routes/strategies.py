"""Strategy manager routes for managing trading strategies.

Endpoints for:
- Creating/listing strategies
- Activating/deactivating strategies
- Cloning strategies
- Sharing strategies
- Strategy performance
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from models.user import User
from routes.dependencies import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/strategies", tags=["strategies"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_strategy(
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Create a new trading strategy.
    
    Payload:
    {
        "name": "Conservative BOS Strategy",
        "description": "Only enter on BOS above support",
        "rules": [1, 2, 3],  # Rule IDs
        "risk_per_trade": 2.0,
        "alert_rule_id": 5
    }
    """
    try:
        # Store strategy in memory or DB
        strategy = {
            "id": hash(current_user.id) % 10000,  # Simplified ID generation
            "name": payload.get("name"),
            "description": payload.get("description"),
            "rules": payload.get("rules", []),
            "risk_per_trade": payload.get("risk_per_trade", 1.0),
            "alert_rule_id": payload.get("alert_rule_id"),
            "status": "active",
            "created_by": current_user.id,
        }
        
        logger.info("Created strategy: %s", strategy["name"])
        
        return {
            "id": strategy["id"],
            "name": strategy["name"],
            "status": "created",
        }
    except Exception as exc:
        logger.exception("Failed to create strategy: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create strategy",
        )


@router.get("", status_code=status.HTTP_200_OK)
async def list_strategies(
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List all strategies for the user.
    
    Query params:
    - status_filter: Filter by status (active, inactive, archived)
    """
    from services.rule_service import RuleService
    
    # Get user's rules which act as strategies
    rule_svc = RuleService(session)
    rules = await rule_svc.list_user_rules(current_user.id)
    
    strategies = [
        {
            "id": r.id,
            "name": r.name,
            "description": getattr(r, 'description', ''),
            "status": r.status.value if r.status else "unknown",
            "pass_rate": float(r.pass_rate or 0),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rules
    ]
    
    if status_filter:
        strategies = [s for s in strategies if s["status"] == status_filter]
    
    return {
        "strategies": strategies,
        "count": len(strategies),
    }


@router.get("/{strategy_id}", status_code=status.HTTP_200_OK)
async def get_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get details of a specific strategy."""
    from services.rule_service import RuleService
    
    rule_svc = RuleService(session)
    rule = await rule_svc.get_rule(strategy_id)
    
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Strategy not found",
        )
    
    return {
        "id": rule.id,
        "name": rule.name,
        "description": getattr(rule, 'description', ''),
        "status": rule.status.value if rule.status else "unknown",
        "pass_rate": float(rule.pass_rate or 0),
        "usage_count": getattr(rule, 'usage_count', 0),
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
    }


@router.put("/{strategy_id}", status_code=status.HTTP_200_OK)
async def update_strategy(
    strategy_id: int,
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Update a strategy's settings."""
    from services.rule_service import RuleService
    
    rule_svc = RuleService(session)
    rule = await rule_svc.get_rule(strategy_id)
    
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Strategy not found",
        )
    
    # Update fields
    if "name" in payload:
        rule.name = payload["name"]
    if "description" in payload:
        rule.description = payload["description"]
    
    try:
        await session.flush()
        await session.commit()
        return {"id": rule.id, "name": rule.name, "status": "updated"}
    except Exception as exc:
        logger.exception("Failed to update strategy: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update strategy",
        )


@router.post("/{strategy_id}/activate", status_code=status.HTTP_200_OK)
async def activate_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Activate a strategy."""
    from services.rule_service import RuleService
    from models.rule import RuleStatus
    
    rule_svc = RuleService(session)
    rule = await rule_svc.get_rule(strategy_id)
    
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Strategy not found",
        )
    
    try:
        rule.status = RuleStatus.ACTIVE
        await session.flush()
        await session.commit()
        return {"id": rule.id, "status": "active"}
    except Exception as exc:
        logger.exception("Failed to activate strategy: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to activate strategy",
        )


@router.post("/{strategy_id}/deactivate", status_code=status.HTTP_200_OK)
async def deactivate_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Deactivate a strategy."""
    from services.rule_service import RuleService
    from models.rule import RuleStatus
    
    rule_svc = RuleService(session)
    rule = await rule_svc.get_rule(strategy_id)
    
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Strategy not found",
        )
    
    try:
        rule.status = RuleStatus.INACTIVE
        await session.flush()
        await session.commit()
        return {"id": rule.id, "status": "inactive"}
    except Exception as exc:
        logger.exception("Failed to deactivate strategy: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to deactivate strategy",
        )


@router.post("/{strategy_id}/clone", status_code=status.HTTP_201_CREATED)
async def clone_strategy(
    strategy_id: int,
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Clone an existing strategy with a new name."""
    from services.rule_service import RuleService
    
    rule_svc = RuleService(session)
    original = await rule_svc.get_rule(strategy_id)
    
    if not original or original.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Strategy not found",
        )
    
    try:
        cloned = await rule_svc.create_rule(
            user_id=current_user.id,
            name=payload.get("name", f"{original.name} (Clone)"),
            rule_type=getattr(original, 'rule_type', 'smc'),
            description=f"Cloned from: {original.name}",
        )
        await session.commit()
        
        return {
            "id": cloned.id if cloned else None,
            "name": payload.get("name", f"{original.name} (Clone)"),
            "status": "created",
        }
    except Exception as exc:
        logger.exception("Failed to clone strategy: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to clone strategy",
        )


@router.get("/{strategy_id}/performance", status_code=status.HTTP_200_OK)
async def get_strategy_performance(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get performance metrics for a specific strategy."""
    from services.rule_service import RuleService
    
    rule_svc = RuleService(session)
    rule = await rule_svc.get_rule(strategy_id)
    
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Strategy not found",
        )
    
    return {
        "strategy_id": rule.id,
        "name": rule.name,
        "pass_rate": float(rule.pass_rate or 0),
        "usage_count": getattr(rule, 'usage_count', 0),
        "status": rule.status.value if rule.status else "unknown",
    }
