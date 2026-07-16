"""SMC Trainer service for persisting user-labeled examples.

This service provides methods to save, list, delete, tag, version and export
training examples that users create when labeling price action.
"""
from __future__ import annotations

import csv
import io
import json
import logging
from typing import List, Optional

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from models.smc_example import SMCExample
from models.market import Timeframe
from models.rule import RuleType, OperatorType
from services.rule_service import RuleService

logger = logging.getLogger(__name__)


class SMCTrainerService:
    """Service to manage SMC training examples.

    Responsibilities:
    - Persist user-labeled examples
    - Retrieve recent examples for review or export
    - Delete examples when needed
    - Manage simple tagging and versioning
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initialize with an async DB session.

        Args:
            session: Async SQLAlchemy AsyncSession
        """
        self.session = session

    async def save_example(self, timeframe: Timeframe, label: str, candlestick_id: Optional[int] = None, user_id: Optional[int] = None, notes: Optional[str] = None) -> SMCExample:
        """Save a new SMCExample to the database.

        The first saved version starts at version=1.

        Args:
            timeframe: timeframe enum representing the candle's timeframe
            label: user-provided label string
            candlestick_id: optional reference to the candlestick
            user_id: optional user id who created the label
            notes: optional notes

        Returns:
            The persisted SMCExample instance.
        """
        example = SMCExample(
            timeframe=timeframe.value,
            label=label,
            candlestick_id=candlestick_id,
            user_id=user_id,
            notes=notes,
            version=1,
        )
        self.session.add(example)
        await self.session.flush()
        logger.info("Saved SMC example: %s (candle=%s)", label, candlestick_id)
        return example

    async def list_examples(self, timeframe: Optional[Timeframe] = None, limit: int = 100) -> List[SMCExample]:
        """Return recent SMC examples, optionally filtered by timeframe.

        Args:
            timeframe: optional timeframe filter
            limit: maximum number of examples to return
        """
        stmt = select(SMCExample).order_by(desc(SMCExample.created_at)).limit(limit)
        if timeframe:
            stmt = stmt.where(SMCExample.timeframe == timeframe.value)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def delete_example(self, example_id: int) -> bool:
        """Delete an example by ID. Returns True if deleted, False if not found."""
        stmt = select(SMCExample).where(SMCExample.id == example_id)
        res = await self.session.execute(stmt)
        ex = res.scalar_one_or_none()
        if not ex:
            return False
        await self.session.delete(ex)
        await self.session.flush()
        logger.info("Deleted SMC example %d", example_id)
        return True

    async def add_tag(self, example_id: int, tag: str) -> Optional[SMCExample]:
        """Add a tag to an example. Tags are stored as comma-separated values.

        Args:
            example_id: the example id to tag
            tag: the tag string to add

        Returns:
            The updated SMCExample or None if not found.
        """
        stmt = select(SMCExample).where(SMCExample.id == example_id)
        res = await self.session.execute(stmt)
        ex = res.scalar_one_or_none()
        if not ex:
            return None
        existing = {t for t in (ex.tags or "").split(',') if t}
        existing.add(tag.strip())
        ex.tags = ','.join(sorted(existing))
        await self.session.flush()
        logger.info("Added tag '%s' to example %d", tag, example_id)
        return ex

    async def remove_tag(self, example_id: int, tag: str) -> Optional[SMCExample]:
        """Remove a tag from an example.

        Args:
            example_id: the example id
            tag: the tag to remove

        Returns:
            The updated SMCExample or None if not found.
        """
        stmt = select(SMCExample).where(SMCExample.id == example_id)
        res = await self.session.execute(stmt)
        ex = res.scalar_one_or_none()
        if not ex:
            return None
        existing = [t for t in (ex.tags or "").split(',') if t]
        existing = [t for t in existing if t != tag]
        ex.tags = ','.join(existing) if existing else None
        await self.session.flush()
        logger.info("Removed tag '%s' from example %d", tag, example_id)
        return ex

    async def create_new_version(self, example_id: int, notes: Optional[str] = None) -> Optional[SMCExample]:
        """Create a new version of an existing example.

        This creates a new SMCExample row that copies the original data,
        increments the version number, and links to the original via parent_id.

        Args:
            example_id: the id of the example to version
            notes: optional version note

        Returns:
            The newly created SMCExample version or None if original not found.
        """
        stmt = select(SMCExample).where(SMCExample.id == example_id)
        res = await self.session.execute(stmt)
        ex = res.scalar_one_or_none()
        if not ex:
            return None
        new_ex = SMCExample(
            user_id=ex.user_id,
            candlestick_id=ex.candlestick_id,
            timeframe=ex.timeframe,
            label=ex.label,
            notes=ex.notes,
            tags=ex.tags,
            version=(ex.version or 1) + 1,
            parent_id=ex.id,
            version_notes=notes,
        )
        self.session.add(new_ex)
        await self.session.flush()
        logger.info("Created new version %d for example %d", new_ex.version, ex.id)
        return new_ex

    def _map_label_to_rule_definition(self, label: str) -> dict[str, Any]:
        """Map a training example label to a rule definition.

        The mapping is intentionally simple and preserves the user's training
        intent through a named rule, type, and human-readable description.
        """
        label_key = (label or "").strip().upper()
        if label_key == "BOS":
            return {
                "name": "BOS Pattern",
                "rule_type": RuleType.ENTRY,
                "description": "User labeled this setup as a Break of Structure (BOS).",
                "condition_field": "smc_label",
                "action_type": "highlight",
                "action_description": "Treat this candle as a BOS setup for model refinement.",
            }
        if label_key == "VALID_ENTRY":
            return {
                "name": "Valid Entry",
                "rule_type": RuleType.ENTRY,
                "description": "User labeled this example as a valid entry.",
                "condition_field": "smc_label",
                "action_type": "confirm_entry",
                "action_description": "This setup should be considered a valid entry when similar structure arises.",
            }
        if label_key == "LIQUIDITY":
            return {
                "name": "Liquidity Zone",
                "rule_type": RuleType.MARKET_FILTER,
                "description": "User labeled this area as liquidity.",
                "condition_field": "smc_label",
                "action_type": "mark_liquidity",
                "action_description": "Treat this candle as a liquidity zone candidate.",
            }
        if label_key in ("FAKE_BOS", "INVALID", "IGNORE"):
            return {
                "name": f"Ignore {label_key}",
                "rule_type": RuleType.MARKET_FILTER,
                "description": f"User instructed the AI to ignore setups labeled {label_key}.",
                "condition_field": "smc_label",
                "action_type": "ignore",
                "action_description": "Ignore this type of setup in future signal reasoning.",
            }
        return {
            "name": f"SMC Example: {label_key}",
            "rule_type": RuleType.GENERAL,
            "description": "User-provided SMC training example.",
            "condition_field": "smc_label",
            "action_type": "note",
            "action_description": "Preserve the user's label as a permanent AI rule.",
        }

    async def promote_example_to_rule(self, example_id: int, target_user_id: Optional[int] = None) -> Optional[object]:
        """Promote a training example into a persistent TradingRule."""
        stmt = select(SMCExample).where(SMCExample.id == example_id)
        result = await self.session.execute(stmt)
        example = result.scalar_one_or_none()
        if not example:
            return None

        user_id = target_user_id or example.user_id
        if user_id is None:
            logger.warning("Cannot promote example %s without a target user_id", example_id)
            return None

        rule_def = self._map_label_to_rule_definition(example.label)
        rule_service = RuleService(self.session)
        rule = await rule_service.create_rule(
            user_id=user_id,
            name=rule_def["name"],
            rule_type=rule_def["rule_type"],
            description=rule_def["description"],
        )
        if not rule:
            return None

        await rule_service.add_condition(
            rule_id=rule.id,
            user_id=user_id,
            field_name=rule_def["condition_field"],
            operator=OperatorType.EQUALS,
            value=example.label.upper(),
            order=0,
        )
        await rule_service.add_action(
            rule_id=rule.id,
            user_id=user_id,
            action_type=rule_def["action_type"],
            description=rule_def["action_description"],
            priority=1,
            order=0,
        )
        await self.session.flush()
        logger.info("Promoted SMC example %s to persistent rule %s", example_id, rule.id)
        return rule

    async def export_examples(self, fmt: str = "json", timeframe: Optional[Timeframe] = None, limit: int = 100):
        """Export examples as JSON or CSV.

        Args:
            fmt: 'json' or 'csv'
            timeframe: optional timeframe filter
            limit: maximum examples to export
        
        Returns:
            For 'json' returns a Python list (serializable). For 'csv' returns a CSV string.
        """
        exs = await self.list_examples(timeframe=timeframe, limit=limit)
        rows = []
        for e in exs:
            rows.append({
                "id": e.id,
                "user_id": e.user_id,
                "candlestick_id": e.candlestick_id,
                "timeframe": e.timeframe,
                "label": e.label,
                "notes": e.notes,
                "tags": e.tags,
                "version": e.version,
                "parent_id": e.parent_id,
                "version_notes": e.version_notes,
                "created_at": e.created_at.isoformat() if e.created_at else None,
                "updated_at": e.updated_at.isoformat() if e.updated_at else None,
            })

        if fmt.lower() == "json":
            return rows
        if fmt.lower() == "csv":
            output = io.StringIO()
            if not rows:
                return "id,user_id,candlestick_id,timeframe,label,notes,tags,version,parent_id,version_notes,created_at,updated_at\n"
            writer = csv.DictWriter(output, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            for r in rows:
                writer.writerow(r)
            return output.getvalue()
        raise ValueError("Unsupported export format: %s" % fmt)

    async def get_example(self, example_id: int) -> Optional[SMCExample]:
        """Retrieve a specific SMC example by ID."""
        stmt = select(SMCExample).where(SMCExample.id == example_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_example(
        self,
        example_id: int,
        timeframe: Optional[Timeframe] = None,
        label: Optional[str] = None,
        notes: Optional[str] = None,
        candlestick_id: Optional[int] = None,
        tags: Optional[str] = None,
    ) -> Optional[SMCExample]:
        """Update an existing SMC example with new metadata."""
        example = await self.get_example(example_id)
        if not example:
            return None

        if timeframe is not None:
            example.timeframe = timeframe.value
        if label is not None:
            example.label = label
        if notes is not None:
            example.notes = notes
        if candlestick_id is not None:
            example.candlestick_id = candlestick_id
        if tags is not None:
            example.tags = tags

        await self.session.flush()
        await self.session.refresh(example)
        logger.info("Updated SMC example %s", example_id)
        return example

    async def search_examples(
        self,
        label: Optional[str] = None,
        timeframe: Optional[Timeframe] = None,
        user_id: Optional[int] = None,
        limit: int = 100,
    ) -> List[SMCExample]:
        """Search SMC examples by label, timeframe, or user."""
        stmt = select(SMCExample)
        filters = []

        if label is not None:
            filters.append(SMCExample.label.ilike(f"%{label}%"))
        if timeframe is not None:
            filters.append(SMCExample.timeframe == timeframe.value)
        if user_id is not None:
            filters.append(SMCExample.user_id == user_id)

        if filters:
            stmt = stmt.where(*filters)

        stmt = stmt.order_by(desc(SMCExample.created_at)).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()
