"""API routes for alert dispatch and alert log retrieval."""
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from alerts.notification_service import NotificationService
from database.connection import get_session
from models.alert import AlertLog, AlertRule
from models.user import User
from routes.alert_schemas import AlertResponse, AlertLogResponse, SendAlertRequest, AlertRuleCreate, AlertRuleResponse, AlertTriggerRequest
from routes.dependencies import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


@router.post("/send", response_model=AlertResponse, status_code=status.HTTP_200_OK)
async def send_alert(
    payload: SendAlertRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AlertResponse:
    """Send an alert through the configured notification channel."""
    service = NotificationService(session)
    result = await service.send_alert(
        channel=payload.channel.value,
        message=payload.message,
        subject=payload.subject,
        recipient=payload.recipient,
        chat_id=payload.chat_id,
        device_token=payload.device_token,
        user_id=current_user.id,
    )

    if not result.success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=result.message)

    return AlertResponse(
        success=result.success,
        channel=result.channel,
        message=result.message,
        metadata=result.metadata,
    )


# --- Alert Rule CRUD endpoints ---
@router.post("/rules", status_code=status.HTTP_201_CREATED, response_model=AlertRuleResponse)
async def create_alert_rule(
    payload: AlertRuleCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Create a user alert rule with optional confidence/pass_rate filters."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rule = await svc.create_rule(
        user_id=current_user.id,
        name=payload.name,
        channel=payload.channel,
        enabled=True,
        min_confidence=payload.min_confidence,
        min_pass_rate=payload.min_pass_rate,
    )

    if not rule:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create alert rule")
    await session.commit()
    return AlertRuleResponse.model_validate(rule)


@router.get("/rules", status_code=status.HTTP_200_OK)
async def list_alert_rules(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List user's alert rules."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rules = await svc.list_rules(user_id=current_user.id)
    return [{"id": r.id, "name": r.name, "channel": r.channel, "enabled": r.enabled, "min_confidence": r.min_confidence, "min_pass_rate": r.min_pass_rate} for r in rules]


@router.get("/rules/{rule_id}", status_code=status.HTTP_200_OK, response_model=AlertRuleResponse)
async def get_alert_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Retrieve a specific alert rule by ID."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rule = await svc.get_rule(rule_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    return AlertRuleResponse.model_validate(rule)


@router.put("/rules/{rule_id}", status_code=status.HTTP_200_OK, response_model=AlertRuleResponse)
async def update_alert_rule(
    rule_id: int,
    payload: AlertRuleCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Update an existing alert rule."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rule = await svc.get_rule(rule_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    updated = await svc.update_rule(
        rule_id,
        name=payload.name,
        channel=payload.channel,
        min_confidence=payload.min_confidence,
        min_pass_rate=payload.min_pass_rate,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to update rule")
    
    await session.commit()
    return AlertRuleResponse.model_validate(updated)


@router.post("/rules/{rule_id}/trigger", status_code=status.HTTP_200_OK)
async def trigger_alert_rule(
    rule_id: int,
    payload: AlertTriggerRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Trigger a specific rule immediately (manual trigger or scheduler)."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rule = await svc.get_rule(rule_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    result = await svc.trigger_rule(rule, message=payload.message, subject=payload.subject, target=payload.target, user_id=current_user.id)
    await session.commit()
    return result


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_alert_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Delete a user alert rule."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rule = await svc.get_rule(rule_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    ok = await svc.delete_rule(rule_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete rule")
    await session.commit()
    return {}


# --- Delivery tracking and history ---
@router.get("/rules/{rule_id}/history", status_code=status.HTTP_200_OK)
async def get_rule_delivery_history(
    rule_id: int,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get delivery history for a specific rule."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    rule = await svc.get_rule(rule_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    logs = await svc.get_delivery_history(rule_id, limit=limit)
    return [{"id": log.id, "status": log.status, "channel": log.channel, "target": log.target, "message": log.message, "created_at": log.created_at} for log in logs]


@router.get("/stats", status_code=status.HTTP_200_OK)
async def get_alert_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get alert statistics for the current user."""
    from services.alert_service import AlertService

    svc = AlertService(session)
    stats = await svc.get_alert_stats(user_id=current_user.id)
    return stats


# --- Alert templates ---
@router.get("/templates", status_code=status.HTTP_200_OK)
async def list_alert_templates():
    """List all available alert rule templates."""
    from services.alert_templates import list_templates

    templates = await list_templates()
    return templates


@router.get("/templates/{template_key}", status_code=status.HTTP_200_OK)
async def get_alert_template(template_key: str):
    """Get details about a specific alert template."""
    from services.alert_templates import get_template_info

    info = await get_template_info(template_key)
    if not info:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    return info


@router.post("/templates/{template_key}/apply", status_code=status.HTTP_201_CREATED, response_model=AlertRuleResponse)
async def apply_alert_template(
    template_key: str,
    channel_override: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Apply an alert template to create a new rule for the user."""
    from services.alert_templates import apply_template

    rule = await apply_template(template_key, current_user.id, session, override_channel=channel_override)
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    
    await session.commit()
    return AlertRuleResponse.model_validate(rule)


# --- Alert logs ---
@router.get("/logs", response_model=List[AlertLogResponse], status_code=status.HTTP_200_OK)
async def list_alert_logs(
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> List[AlertLogResponse]:
    """List alert logs for the current authenticated user."""
    stmt = select(AlertLog).where(AlertLog.user_id == current_user.id).order_by(AlertLog.created_at.desc()).limit(limit)
    result = await session.execute(stmt)
    logs = result.scalars().all()
    return [AlertLogResponse.model_validate(log) for log in logs]

