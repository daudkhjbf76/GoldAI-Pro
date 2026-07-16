"""Pre-configured alert rule templates for common scenarios."""
import logging
from typing import List, Dict, Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from models.alert import AlertRule
from services.alert_service import AlertService

logger = logging.getLogger(__name__)



class AlertTemplate:
    """Base alert template with pre-configured settings."""
    
    def __init__(self, name: str, channel: str, description: str, **defaults):
        """Initialize template with name, channel, and default settings.
        
        Args:
            name: Template name
            channel: Delivery channel (telegram, email, push, webhook)
            description: Human-readable description
            **defaults: Default settings (min_confidence, min_pass_rate, etc.)
        """
        self.name = name
        self.channel = channel
        self.description = description
        self.defaults = defaults
    
    def to_rule_dict(self, user_id: int) -> Dict[str, Any]:
        """Convert template to AlertRule creation dict."""
        return {
            "user_id": user_id,
            "name": self.name,
            "channel": self.channel,
            "enabled": True,
            **self.defaults,
        }


# Pre-configured templates

HIGH_CONFIDENCE_ALERTS = AlertTemplate(
    name="High Confidence Alerts",
    channel="telegram",
    description="Only send alerts for high-confidence signals (>0.85)",
    min_confidence=0.85,
)

DAILY_DIGEST = AlertTemplate(
    name="Daily Digest",
    channel="email",
    description="Send daily summary of all signals to email",
)

TELEGRAM_REAL_TIME = AlertTemplate(
    name="Real-time Telegram Alerts",
    channel="telegram",
    description="Send all signals to Telegram in real-time",
)

EMAIL_WEEKLY = AlertTemplate(
    name="Weekly Email Summary",
    channel="email",
    description="Send weekly performance summary to email",
)

PUSH_NOTIFICATIONS = AlertTemplate(
    name="Mobile Push Notifications",
    channel="push",
    description="Send signals as mobile push notifications",
    min_confidence=0.75,
)

WEBHOOK_INTEGRATION = AlertTemplate(
    name="Webhook Integration",
    channel="webhook",
    description="Send signals to custom webhook for external integrations",
)

VALIDATED_RULES_ONLY = AlertTemplate(
    name="Validated Rules Only",
    channel="telegram",
    description="Only send alerts for rules with >70% pass rate",
    min_pass_rate=0.70,
)

PREMIUM_ALERTS = AlertTemplate(
    name="Premium Alerts (All Channels)",
    channel="telegram",
    description="Multi-channel alerts for high-confidence, validated signals",
    min_confidence=0.80,
    min_pass_rate=0.70,
)


# Template registry
TEMPLATES: Dict[str, AlertTemplate] = {
    "high_confidence": HIGH_CONFIDENCE_ALERTS,
    "daily_digest": DAILY_DIGEST,
    "real_time_telegram": TELEGRAM_REAL_TIME,
    "weekly_email": EMAIL_WEEKLY,
    "push_notifications": PUSH_NOTIFICATIONS,
    "webhook_integration": WEBHOOK_INTEGRATION,
    "validated_rules": VALIDATED_RULES_ONLY,
    "premium": PREMIUM_ALERTS,
}


async def apply_template(
    template_key: str,
    user_id: int,
    session: AsyncSession,
    override_channel: Optional[str] = None,
) -> Optional[AlertRule]:
    """Apply a template to create a new rule for a user.
    
    Args:
        template_key: Key in TEMPLATES dict
        user_id: User to create rule for
        session: Database session
        override_channel: Optional override for template's channel
    
    Returns:
        Created AlertRule or None on error
    """
    if template_key not in TEMPLATES:
        logger.error("Unknown template key: %s", template_key)
        return None
    
    template = TEMPLATES[template_key]
    rule_dict = template.to_rule_dict(user_id)
    
    if override_channel:
        rule_dict["channel"] = override_channel
    
    svc = AlertService(session)
    rule = await svc.create_rule(**rule_dict)
    return rule


async def list_templates() -> List[Dict[str, str]]:
    """List all available templates."""
    return [
        {
            "key": k,
            "name": v.name,
            "channel": v.channel,
            "description": v.description,
        }
        for k, v in TEMPLATES.items()
    ]


async def get_template_info(template_key: str) -> Dict[str, Any]:
    """Get detailed info about a template."""
    if template_key not in TEMPLATES:
        return {}
    
    template = TEMPLATES[template_key]
    return {
        "key": template_key,
        "name": template.name,
        "channel": template.channel,
        "description": template.description,
        "defaults": template.defaults,
    }
