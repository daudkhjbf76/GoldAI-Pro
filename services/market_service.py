"""Market data service for XAUUSD price feeds and candlestick management.

This module implements:
- Market price tracking and caching
- Candlestick generation and parsing
- Market event detection
- Historical data retrieval
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from models.market import (
    MarketPrice,
    Candlestick,
    MarketUpdate,
    Timeframe,
    PriceSource,
)

logger = logging.getLogger(__name__)


class MarketDataService:
    """Service for managing market data and candlestick analysis.

    Handles price updates, candlestick generation, and market event tracking.
    """

    def __init__(self, session: AsyncSession):
        """Initialize MarketDataService with a database session.

        Args:
            session: AsyncSession for database operations.
        """
        self.session = session

    async def record_price(
        self,
        bid: float,
        ask: float,
        bid_volume: Optional[float] = None,
        ask_volume: Optional[float] = None,
        source: PriceSource = PriceSource.LIVE,
        recorded_at: Optional[datetime] = None,
    ) -> Optional[MarketPrice]:
        """Record a market price snapshot.

        Args:
            bid: Bid price.
            ask: Ask price.
            bid_volume: Optional bid volume.
            ask_volume: Optional ask volume.
            source: Source of the price data.
            recorded_at: Optional timestamp (defaults to now).

        Returns:
            Created MarketPrice, or None on error.
        """
        try:
            if recorded_at is None:
                recorded_at = datetime.now(timezone.utc)

            mid = (bid + ask) / 2

            price = MarketPrice(
                bid=bid,
                ask=ask,
                mid=mid,
                bid_volume=bid_volume,
                ask_volume=ask_volume,
                source=source,
                recorded_at=recorded_at,
            )

            self.session.add(price)
            await self.session.flush()
            await self.session.refresh(price)

            logger.debug("Price recorded: bid=%s, ask=%s, mid=%s", bid, ask, mid)
            return price
        except Exception as exc:
            logger.exception("Error recording price: %s", exc)
            return None

    async def get_latest_price(self) -> Optional[MarketPrice]:
        """Get the most recent market price.

        Returns:
            Latest MarketPrice, or None if no prices recorded.
        """
        try:
            stmt = select(MarketPrice).order_by(desc(MarketPrice.recorded_at)).limit(1)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as exc:
            logger.exception("Error getting latest price: %s", exc)
            return None

    async def create_candlestick(
        self,
        timeframe: Timeframe,
        open_price: float,
        high_price: float,
        low_price: float,
        close_price: float,
        candle_time: datetime,
        volume: Optional[float] = None,
    ) -> Optional[Candlestick]:
        """Create a candlestick.

        Args:
            timeframe: Candlestick timeframe.
            open_price: Opening price.
            high_price: Highest price.
            low_price: Lowest price.
            close_price: Closing price.
            candle_time: Time of candlestick open.
            volume: Optional trading volume.

        Returns:
            Created Candlestick, or None on error.
        """
        try:
            # Calculate metrics
            pip_range = high_price - low_price
            body_size = abs(close_price - open_price)
            upper_wick = high_price - max(open_price, close_price)
            lower_wick = min(open_price, close_price) - low_price

            candlestick = Candlestick(
                timeframe=timeframe,
                open_price=open_price,
                high_price=high_price,
                low_price=low_price,
                close_price=close_price,
                volume=volume,
                pip_range=pip_range,
                body_size=body_size,
                upper_wick=upper_wick,
                lower_wick=lower_wick,
                candle_time=candle_time,
            )

            self.session.add(candlestick)
            await self.session.flush()
            await self.session.refresh(candlestick)

            logger.debug(
                "Candlestick created: %s O=%s H=%s L=%s C=%s",
                timeframe,
                open_price,
                high_price,
                low_price,
                close_price,
            )
            return candlestick
        except Exception as exc:
            logger.exception("Error creating candlestick: %s", exc)
            return None

    async def get_candlesticks(
        self,
        timeframe: Timeframe,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Candlestick]:
        """Retrieve candlesticks for a timeframe.

        Args:
            timeframe: Candlestick timeframe.
            limit: Maximum number of results.
            offset: Number of results to skip.

        Returns:
            List of Candlestick instances, ordered by time (newest first).
        """
        try:
            stmt = (
                select(Candlestick)
                .where(Candlestick.timeframe == timeframe)
                .order_by(desc(Candlestick.candle_time))
                .limit(limit)
                .offset(offset)
            )

            result = await self.session.execute(stmt)
            return result.scalars().all()
        except Exception as exc:
            logger.exception("Error retrieving candlesticks: %s", exc)
            return []

    async def get_candlesticks_since(
        self,
        timeframe: Timeframe,
        since: datetime,
    ) -> list[Candlestick]:
        """Get candlesticks since a specific time.

        Args:
            timeframe: Candlestick timeframe.
            since: Start time (inclusive).

        Returns:
            List of Candlestick instances ordered by time.
        """
        try:
            stmt = (
                select(Candlestick)
                .where(
                    and_(
                        Candlestick.timeframe == timeframe,
                        Candlestick.candle_time >= since,
                    )
                )
                .order_by(Candlestick.candle_time)
            )

            result = await self.session.execute(stmt)
            return result.scalars().all()
        except Exception as exc:
            logger.exception("Error retrieving candlesticks since %s: %s", since, exc)
            return []

    async def get_latest_candlestick(
        self,
        timeframe: Timeframe,
    ) -> Optional[Candlestick]:
        """Get the most recent candlestick for a timeframe.

        Args:
            timeframe: Candlestick timeframe.

        Returns:
            Latest Candlestick, or None if none exist.
        """
        try:
            stmt = (
                select(Candlestick)
                .where(Candlestick.timeframe == timeframe)
                .order_by(desc(Candlestick.candle_time))
                .limit(1)
            )

            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as exc:
            logger.exception("Error getting latest candlestick for %s: %s", timeframe, exc)
            return None

    async def record_market_update(
        self,
        event_type: str,
        description: str,
        price_at_event: float,
        reference_price: float,
        severity: int = 5,
        occurred_at: Optional[datetime] = None,
        related_candlestick_id: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> Optional[MarketUpdate]:
        """Record a market event or update.

        Args:
            event_type: Type of event (e.g., "gap_open", "spike_high").
            description: Event description.
            price_at_event: Price when event occurred.
            reference_price: Reference price for comparison.
            severity: Severity level (1-10).
            occurred_at: When event occurred (defaults to now).
            related_candlestick_id: Optional related candlestick.
            notes: Optional notes.

        Returns:
            Created MarketUpdate, or None on error.
        """
        try:
            if occurred_at is None:
                occurred_at = datetime.now(timezone.utc)

            price_change = price_at_event - reference_price
            price_change_percent = (price_change / reference_price * 100) if reference_price != 0 else 0

            update = MarketUpdate(
                event_type=event_type,
                description=description,
                price_at_event=price_at_event,
                reference_price=reference_price,
                price_change=price_change,
                price_change_percent=price_change_percent,
                severity=severity,
                related_candlestick_id=related_candlestick_id,
                notes=notes,
                occurred_at=occurred_at,
            )

            self.session.add(update)
            await self.session.flush()
            await self.session.refresh(update)

            logger.info(
                "Market update recorded: type=%s, price=%s, change=%s%%",
                event_type,
                price_at_event,
                price_change_percent,
            )
            return update
        except Exception as exc:
            logger.exception("Error recording market update: %s", exc)
            return None

    async def get_market_updates(
        self,
        event_type: Optional[str] = None,
        since: Optional[datetime] = None,
        limit: int = 100,
    ) -> list[MarketUpdate]:
        """Get market updates with optional filters.

        Args:
            event_type: Optional event type filter.
            since: Optional start time filter.
            limit: Maximum results.

        Returns:
            List of MarketUpdate instances.
        """
        try:
            conditions = []

            if event_type is not None:
                conditions.append(MarketUpdate.event_type == event_type)

            if since is not None:
                conditions.append(MarketUpdate.occurred_at >= since)

            stmt = select(MarketUpdate)
            if conditions:
                stmt = stmt.where(and_(*conditions))

            stmt = stmt.order_by(desc(MarketUpdate.occurred_at)).limit(limit)

            result = await self.session.execute(stmt)
            return result.scalars().all()
        except Exception as exc:
            logger.exception("Error getting market updates: %s", exc)
            return []

    async def get_price_statistics(
        self,
        timeframe: Timeframe,
        limit: int = 20,
    ) -> dict:
        """Get statistics for recent candlesticks.

        Args:
            timeframe: Candlestick timeframe.
            limit: Number of recent candlesticks to analyze.

        Returns:
            Dictionary with price statistics.
        """
        try:
            candlesticks = await self.get_candlesticks(timeframe, limit=limit)

            if not candlesticks:
                return {
                    "timeframe": timeframe.value,
                    "total_candles": 0,
                    "error": "No candlesticks found",
                }

            closes = [c.close_price for c in candlesticks]
            highs = [c.high_price for c in candlesticks]
            lows = [c.low_price for c in candlesticks]

            return {
                "timeframe": timeframe.value,
                "total_candles": len(candlesticks),
                "highest_price": max(highs),
                "lowest_price": min(lows),
                "latest_close": closes[0],
                "average_close": sum(closes) / len(closes),
                "average_range": sum([h - l for h, l in zip(highs, lows)]) / len(highs),
                "latest_candlestick": {
                    "open": candlesticks[0].open_price,
                    "high": candlesticks[0].high_price,
                    "low": candlesticks[0].low_price,
                    "close": candlesticks[0].close_price,
                    "time": candlesticks[0].candle_time.isoformat(),
                },
            }
        except Exception as exc:
            logger.exception("Error calculating price statistics: %s", exc)
            return {"error": str(exc)}
