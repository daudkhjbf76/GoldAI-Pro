"""Real-time streamer that ingests ticks, aggregates candlesticks, runs SMC detectors,
and creates signals automatically via the ReasoningService.

This service is designed for testing and local integration. In production it
would subscribe to a message bus or websocket feed and run as a background
worker. The implementation here is synchronous-friendly and uses dependency
injection via the AsyncSession.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, List
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from services.candlestick_aggregator import CandlestickAggregator
from services.smc_service import SMCService
from services.reasoning_service import ReasoningService
from models.market import Timeframe

logger = logging.getLogger(__name__)


class RealTimeStreamer:
    """Simple real-time streamer that accepts ticks and processes them.

    Responsibilities:
    - Accept price ticks and add to CandlestickAggregator
    - Flush completed buckets and trigger SMC detection on closed candles
    - When an SMC event of interest is found (e.g., REFINED_BOS), call
      ReasoningService to generate and validate a signal automatically.

    Note: This is intentionally simple and deterministic to make testing and
    integration straightforward. In production, replace with a robust
    event-driven pipeline.
    """

    def __init__(self, session: AsyncSession, default_user_id: int = 1) -> None:
        """Initialize streamer with DB session.

        Args:
            session: Async SQLAlchemy AsyncSession
            default_user_id: user id used when auto-generating signals
        """
        self.session = session
        self.aggregator = CandlestickAggregator(session)
        self.smc = SMCService(session)
        self.reasoning = ReasoningService(session)
        self.default_user_id = default_user_id

    async def process_tick(self, timeframe: Timeframe, price: float, ts: datetime) -> Optional[int]:
        """Process a single tick.

        Adds tick to aggregator, flushes any buckets that completed prior to this
        tick's bucket, runs detectors on newly created candlesticks, and may
        auto-generate a signal. Returns created signal id if any, else None.
        """
        # Ensure timestamp is timezone-aware UTC
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)

        # Compute current bucket start
        current_start = self.aggregator._bucket_start(timeframe, ts)

        # Add tick to aggregator
        await self.aggregator.add_tick(timeframe, price, ts)

        # Determine buckets to flush: any existing bucket start < current_start
        to_flush: List[int] = [s for s in list(self.aggregator.buckets.get(timeframe, {}).keys()) if s < current_start]

        created_signal_id: Optional[int] = None

        # Flush older buckets
        for start in to_flush:
            created, cid = await self.aggregator.flush_bucket(timeframe, start)
            if created:
                # For each created candlestick, run SMC detectors
                try:
                    # Attempt to detect refined BOS and CHOCH and other SMC events
                    bos = await self.smc.refined_bos(timeframe, lookback=50)
                    choch = await self.smc.refined_choch(timeframe, lookback=50)
                    sweeps = await self.smc.detect_liquidity_sweep(timeframe, lookback=50)

                    # If refined BOS detected, create a signal via reasoning
                    if bos:
                        # create a simple signal: buy if BOS_BULL, sell if BOS_BEAR
                        if bos.event_type.endswith("BULL"):
                            sig = await self.reasoning.generate_and_validate_signal(
                                user_id=self.default_user_id,
                                signal_type= "buy",
                                entry_price=bos.high,
                                stop_loss=bos.low - 0.5 if bos.low is not None else bos.high - 5,
                                take_profit=(bos.high + (bos.high - bos.low) * 3) if bos.low is not None else bos.high + 10,
                                timeframe=timeframe.value,
                            )
                            created_signal_id = sig.get("signal_id") if isinstance(sig, dict) else None
                        elif bos.event_type.endswith("BEAR"):
                            sig = await self.reasoning.generate_and_validate_signal(
                                user_id=self.default_user_id,
                                signal_type= "sell",
                                entry_price=bos.low,
                                stop_loss=bos.high + 0.5 if bos.high is not None else bos.low + 5,
                                take_profit=(bos.low - (bos.high - bos.low) * 3) if bos.high is not None else bos.low - 10,
                                timeframe=timeframe.value,
                            )
                            created_signal_id = sig.get("signal_id") if isinstance(sig, dict) else None
                except Exception as exc:
                    logger.exception("Error processing SMC detectors after bucket flush: %s", exc)
        return created_signal_id

    async def flush_all(self) -> None:
        """Flush all buckets and process created candles similarly to process_tick."""
        # Collect all timeframe/start pairs to flush
        pairs = []
        for tf, bucket_map in list(self.aggregator.buckets.items()):
            for start in list(bucket_map.keys()):
                pairs.append((tf, start))

        for tf, start in pairs:
            await self.aggregator.flush_bucket(tf, start)
            # process as if flushed via process_tick (simpler: call SMC detectors)
            try:
                await self.smc.refined_bos(tf, lookback=50)
                await self.smc.refined_choch(tf, lookback=50)
            except Exception as exc:
                logger.exception("Error during flush_all SMC processing: %s", exc)
