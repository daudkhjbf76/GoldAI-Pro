"""Notification service for sending alerts through multiple channels."""
from __future__ import annotations

import asyncio
import json
import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Dict, Optional

import httpx

from config.settings import settings
from models.alert import AlertLog
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


@dataclass
class AlertResult:
    """Result of an alert send operation."""

    success: bool
    channel: str
    message: str
    metadata: Dict[str, Any]


class NotificationService:
    """Service for sending alerts and logging them to the database."""

    def __init__(self, session: Optional[AsyncSession] = None) -> None:
        """Initialize NotificationService with an optional DB session."""
        self.session = session

    async def _log_alert(
        self,
        user_id: Optional[int],
        channel: str,
        target: Optional[str],
        subject: Optional[str],
        message: str,
        status: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[AlertLog]:
        """Persist an alert log record to the database."""
        if self.session is None:
            logger.debug("Skipping alert log because no DB session is provided")
            return None

        log = AlertLog(
            user_id=user_id,
            channel=channel,
            target=target,
            subject=subject,
            message=message,
            status=status,
            details=json.dumps(metadata or {}),
        )
        self.session.add(log)
        await self.session.flush()
        return log

    async def send_email(
        self,
        recipient: str,
        subject: str,
        message: str,
        user_id: Optional[int] = None,
    ) -> AlertResult:
        """Send an email alert using SMTP and log the request."""
        if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
            err = "SMTP configuration is missing"
            logger.error(err)
            return AlertResult(False, "email", err, {})

        email_message = EmailMessage()
        email_message["From"] = settings.SMTP_FROM_EMAIL
        email_message["To"] = recipient
        email_message["Subject"] = subject
        email_message.set_content(message)

        metadata: Dict[str, Any] = {
            "recipient": recipient,
            "subject": subject,
        }

        try:
            await asyncio.to_thread(self._send_smtp, email_message)
            result = AlertResult(True, "email", "Email sent successfully", metadata)
            status = "sent"
        except Exception as exc:
            logger.exception("Failed to send email alert: %s", exc)
            result = AlertResult(False, "email", str(exc), metadata)
            status = "failed"

        await self._log_alert(
            user_id=user_id,
            channel="email",
            target=recipient,
            subject=subject,
            message=message,
            status=status,
            metadata=metadata,
        )
        return result

    def _send_smtp(self, email_message: EmailMessage) -> None:
        """Send email using blocking smtplib in a thread."""
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(email_message)

    async def send_telegram(
        self,
        message: str,
        chat_id: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> AlertResult:
        """Send a Telegram alert using a bot token."""
        bot_token = settings.TELEGRAM_BOT_TOKEN
        target_chat = chat_id or settings.TELEGRAM_CHAT_ID

        metadata: Dict[str, Any] = {
            "chat_id": target_chat,
        }

        if not bot_token or not target_chat:
            err = "Telegram bot token or chat id is not configured"
            logger.error(err)
            return AlertResult(False, "telegram", err, metadata)

        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {"chat_id": target_chat, "text": message}

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, json=payload)
            response.raise_for_status()
            result = AlertResult(True, "telegram", "Telegram message sent", metadata)
            status = "sent"
        except Exception as exc:
            logger.exception("Failed to send Telegram alert: %s", exc)
            result = AlertResult(False, "telegram", str(exc), metadata)
            status = "failed"

        await self._log_alert(
            user_id=user_id,
            channel="telegram",
            target=target_chat,
            subject=None,
            message=message,
            status=status,
            metadata=metadata,
        )
        return result

    async def send_push_notification(
        self,
        title: str,
        body: str,
        device_token: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> AlertResult:
        """Send a push notification through Firebase Cloud Messaging."""
        server_key = settings.FIREBASE_SERVER_KEY
        target_token = device_token or settings.FIREBASE_DEVICE_TOKEN

        metadata: Dict[str, Any] = {
            "device_token": target_token,
        }

        if not server_key or not target_token:
            err = "Firebase server key or device token is not configured"
            logger.error(err)
            return AlertResult(False, "push", err, metadata)

        url = "https://fcm.googleapis.com/fcm/send"
        headers = {
            "Authorization": f"key={server_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "to": target_token,
            "notification": {
                "title": title,
                "body": body,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            result = AlertResult(True, "push", "Push notification sent", metadata)
            status = "sent"
        except Exception as exc:
            logger.exception("Failed to send push notification: %s", exc)
            result = AlertResult(False, "push", str(exc), metadata)
            status = "failed"

        await self._log_alert(
            user_id=user_id,
            channel="push",
            target=target_token,
            subject=title,
            message=body,
            status=status,
            metadata=metadata,
        )
        return result

    async def send_alert(
        self,
        channel: str,
        message: str,
        subject: Optional[str] = None,
        recipient: Optional[str] = None,
        chat_id: Optional[str] = None,
        device_token: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> AlertResult:
        """Dispatch an alert by channel name."""
        channel_lower = channel.lower()

        if channel_lower == "email":
            if not recipient or not subject:
                return AlertResult(False, "email", "Recipient and subject required for email", {})
            return await self.send_email(recipient, subject, message, user_id=user_id)

        if channel_lower == "telegram":
            return await self.send_telegram(message, chat_id=chat_id, user_id=user_id)

        if channel_lower == "push":
            if not subject:
                subject = "GoldAI Alert"
            return await self.send_push_notification(subject, message, device_token=device_token, user_id=user_id)

        err = f"Unsupported alert channel: {channel}"
        logger.error(err)
        return AlertResult(False, channel, err, {})
