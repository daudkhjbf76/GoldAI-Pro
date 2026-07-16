"""Aggregates tick/price updates into candlesticks for supported timeframes.

This in-memory aggregator groups incoming price ticks into timeframe buckets and
creates candlesticks via MarketDataService.create_candlestick when a bucket
is closed (e.g., on flush or when time advances). It's suitable for testing
and can be wired to live feeds in production.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Tuple
import logging

from services.market_service import MarketDataService
from models.market import Timeframe

logger = logging.getLogger(__name__)


# Map Timeframe enum values to seconds
_TIMEFRAME_SECONDS = {
    Timeframe.M1: 60,
    Timeframe.M5: 300,
    Timeframe.H1: 3600,
}


@dataclass
class _Bucket:
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: float
    start_time: datetime


class CandlestickAggregator:
    """Aggregates ticks into candlesticks for multiple timeframes.

    Usage:
        agg = CandlestickAggregator(session)
        await agg.add_tick(timeframe, price, ts)
        await agg.flush_all()  # writes any open buckets as candlesticks
    """

    def __init__(self, session) -> None:
        """Initialize aggregator with a DB session for MarketDataService.

        Args:
            session: AsyncSession used to create MarketDataService.
        """
        self.session = session
        self.md_service = MarketDataService(session)
        # buckets: timeframe -> bucket_start_timestamp -> _Bucket
        self.buckets: Dict[Timeframe, Dict[int, _Bucket]] = defaultdict(dict)

    def _bucket_start(self, timeframe: Timeframe, ts: datetime) -> int:
        seconds = _TIMEFRAME_SECONDS.get(timeframe, 60)
        # Align timestamp to bucket start in UTC epoch seconds
        epoch = int(ts.replace(tzinfo=timezone.utc).timestamp())
        return epoch - (epoch % seconds)

    async def add_tick(self, timeframe: Timeframe, price: float, ts: datetime, volume: float = 0.0) -> None:
        """Add a tick to the aggregator for a given timeframe.

        Args:
            timeframe: Timeframe enum.
            price: Mid price.
            ts: timezone-aware timestamp of the tick.
            volume: optional volume for the tick.
        """
        start = self._bucket_start(timeframe, ts)
        bucket = self.buckets[timeframe].get(start)
        if bucket is None:
            # initialize new bucket
            bucket = _Bucket(open_price=price, high_price=price, low_price=price, close_price=price, volume=volume, start_time=datetime.fromtimestamp(start, tz=timezone.utc))
            self.buckets[timeframe][start] = bucket
            logger.debug("Created bucket for %s at %s", timeframe, bucket.start_time)
        else:
            bucket.high_price = max(bucket.high_price, price)
            bucket.low_price = min(bucket.low_price, price)
            bucket.close_price = price
            bucket.volume += volume

    async def flush_bucket(self, timeframe: Timeframe, bucket_start: int) -> Tuple[bool, int]:
        """Flush a single bucket as a candlestick. Returns (created, id).

        Returns:
            (True, candlestick_id) if created, (False, 0) otherwise.
        """
        bucket = self.buckets[timeframe].pop(bucket_start, None)
        if not bucket:
            return False, 0

        cs = await self.md_service.create_candlestick(
            timeframe=timeframe,
            open_price=bucket.open_price,
            high_price=bucket.high_price,
            low_price=bucket.low_price,
            close_price=bucket.close_price,
            candle_time=bucket.start_time,
            volume=bucket.volume,
        )
        if cs:
            logger.info("Flushed candlestick for %s at %s", timeframe, bucket.start_time)
            return True, cs.id
        return False, 0

    async def flush_all(self) -> List[int]:
        """Flush all existing buckets and return list of created candlestick ids."""
        created_ids: List[int] = []
        for timeframe, bucket_map in list(self.buckets.items()):
            for start in list(bucket_map.keys()):
                created, cid = await self.flush_bucket(timeframe, start)
                if created:
                    created_ids.append(cid)
        return created_ids
