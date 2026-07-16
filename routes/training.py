"""Training page routes for the AI trainer module.

Endpoints for:
- Saving training examples
- Listing training examples
- Tagging/categorizing examples
- Exporting training data
- Promoting examples to rules
"""
import logging
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from models.user import User
from routes.dependencies import get_current_user
from services.smc_trainer import SMCTrainerService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/training", tags=["training"])


@router.post("/examples", status_code=status.HTTP_201_CREATED)
async def save_training_example(
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Save a new training example from the chart.
    
    Example payload:
    {
        "name": "BOS above support",
        "type": "bos",
        "timestamp": "2024-07-16T12:00:00Z",
        "candle_data": {...},
        "market_structure": {...},
        "notes": "Confirmed with volume"
    }
    """
    trainer = SMCTrainerService(session)
    
    try:
        example = await trainer.save_example(
            user_id=current_user.id,
            name=payload.get("name"),
            example_type=payload.get("type"),
            data=payload,
        )
        await session.commit()
        
        return {
            "id": example.id if example else None,
            "name": example.name if example else None,
            "type": payload.get("type"),
            "created_at": example.created_at.isoformat() if example else None,
        }
    except Exception as exc:
        logger.exception("Failed to save training example: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save training example",
        )


@router.get("/examples", status_code=status.HTTP_200_OK)
async def list_training_examples(
    example_type: Optional[str] = None,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List all training examples for the current user.
    
    Query params:
    - example_type: Filter by type (bos, choch, liquidity, order_block, etc.)
    - limit: Max records to return
    """
    trainer = SMCTrainerService(session)
    examples = await trainer.list_examples(current_user.id, limit=limit)
    
    if example_type:
        examples = [e for e in examples if getattr(e, 'example_type', None) == example_type]
    
    return {
        "examples": [
            {
                "id": e.id,
                "name": e.name,
                "type": getattr(e, 'example_type', 'unknown'),
                "created_at": e.created_at.isoformat() if hasattr(e, 'created_at') else None,
            }
            for e in examples
        ],
        "count": len(examples),
        "filter": example_type,
    }


@router.get("/examples/{example_id}", status_code=status.HTTP_200_OK)
async def get_training_example(
    example_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get a specific training example with full details."""
    trainer = SMCTrainerService(session)
    example = await trainer.get_example(example_id, current_user.id)
    
    if not example:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Training example not found",
        )
    
    return {
        "id": example.id,
        "name": example.name,
        "type": getattr(example, 'example_type', 'unknown'),
        "data": getattr(example, 'example_data', {}),
        "created_at": example.created_at.isoformat() if hasattr(example, 'created_at') else None,
    }


@router.put("/examples/{example_id}", status_code=status.HTTP_200_OK)
async def update_training_example(
    example_id: int,
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Update an existing training example."""
    trainer = SMCTrainerService(session)
    example = await trainer.get_example(example_id, current_user.id)
    
    if not example:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Training example not found",
        )
    
    # Update fields
    if "name" in payload:
        example.name = payload["name"]
    if "type" in payload:
        example.example_type = payload["type"]
    
    try:
        await session.flush()
        await session.commit()
        return {"id": example.id, "name": example.name, "status": "updated"}
    except Exception as exc:
        logger.exception("Failed to update training example: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update training example",
        )


@router.delete("/examples/{example_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_training_example(
    example_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Delete a training example."""
    trainer = SMCTrainerService(session)
    example = await trainer.get_example(example_id, current_user.id)
    
    if not example:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Training example not found",
        )
    
    try:
        await session.delete(example)
        await session.commit()
        return {}
    except Exception as exc:
        logger.exception("Failed to delete training example: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete training example",
        )


@router.post("/examples/{example_id}/promote", status_code=status.HTTP_201_CREATED)
async def promote_example_to_rule(
    example_id: int,
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Promote a training example to a permanent trading rule.
    
    Payload:
    {
        "rule_name": "Valid BOS above support",
        "rule_type": "bos"
    }
    """
    from services.rule_service import RuleService
    
    trainer = SMCTrainerService(session)
    example = await trainer.get_example(example_id, current_user.id)
    
    if not example:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Training example not found",
        )
    
    # Create rule from example
    rule_svc = RuleService(session)
    try:
        rule = await rule_svc.create_rule(
            user_id=current_user.id,
            name=payload.get("rule_name", example.name),
            rule_type=payload.get("rule_type", getattr(example, 'example_type', 'smc')),
            description=f"Promoted from training example: {example.name}",
        )
        await session.commit()
        
        return {
            "rule_id": rule.id if rule else None,
            "name": payload.get("rule_name", example.name),
            "status": "created",
        }
    except Exception as exc:
        logger.exception("Failed to promote example to rule: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to promote example to rule",
        )


@router.get("/stats", status_code=status.HTTP_200_OK)
async def get_training_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get statistics on training examples."""
    trainer = SMCTrainerService(session)
    examples = await trainer.list_examples(current_user.id)
    
    # Group by type
    by_type = {}
    for example in examples:
        ex_type = getattr(example, 'example_type', 'unknown')
        by_type[ex_type] = by_type.get(ex_type, 0) + 1
    
    return {
        "total_examples": len(examples),
        "by_type": by_type,
        "last_example": (
            examples[0].created_at.isoformat() if examples else None
        ),
    }


@router.post("/export", status_code=status.HTTP_200_OK)
async def export_training_data(
    payload: dict,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Export training examples to file.
    
    Payload:
    {
        "format": "json",  # json, csv, excel
        "filters": {"type": "bos"}
    }
    """
    trainer = SMCTrainerService(session)
    examples = await trainer.list_examples(current_user.id)
    
    export_format = payload.get("format", "json")
    filters = payload.get("filters", {})
    
    # Apply filters
    for key, value in filters.items():
        examples = [e for e in examples if getattr(e, key, None) == value]
    
    # Prepare export data
    data = [
        {
            "id": e.id,
            "name": e.name,
            "type": getattr(e, 'example_type', 'unknown'),
            "created_at": e.created_at.isoformat() if hasattr(e, 'created_at') else None,
        }
        for e in examples
    ]
    
    if export_format == "json":
        import json
        return {
            "format": "json",
            "data": json.dumps(data, indent=2),
            "count": len(data),
        }
    else:
        return {
            "format": export_format,
            "status": "export format not yet implemented",
            "count": len(data),
        }
