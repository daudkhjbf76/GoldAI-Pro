"""Smart Money Concepts (SMC) foundation service.

Provides refined detectors for BOS and CHOCH and SMC primitives such as
order-block validation, fair-value-gap confirmation, and liquidity sweep
hooks. The implementations are conservative and deterministic so they
can be improved later via the AI Trainer.
"""
from __future__ import annotations

import logging
from datetime import timezone
from typing import List, Optional

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from models.market import Candlestick, Timeframe
from models.market_structure import MarketStructureEvent, OrderBlock, FairValueGap, LiquidityZone

logger = logging.getLogger(__name__)


class SMCService:
    """Service implementing Smart Money Concepts primitives.

    Responsibilities:
    - Refined BOS detection that requires a minimum break magnitude.
    - Refined CHOCH detection requiring follow-through and confirmation.
    - Order Block validation helper to validate candidate OBs.
    - Fair Value Gap confirmation that requires subsequent price reaction.
    - Liquidity sweep detection hook (simple heuristic).
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initialize with an async DB session.

        Args:
            session: Async SQLAlchemy session.
        """
        self.session = session

    async def _existing_structure_event(
        self,
        event_type: str,
        timeframe: Timeframe,
        start_time,
    ) -> Optional[MarketStructureEvent]:
        """Return an existing structure event if one already exists for the same type and time."""
        stmt = (
            select(MarketStructureEvent)
            .where(
                MarketStructureEvent.event_type == event_type,
                MarketStructureEvent.timeframe == timeframe.value,
                MarketStructureEvent.start_time == start_time,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _fetch_recent_candles(self, timeframe: Timeframe, limit: int = 200) -> List[Candlestick]:
        """Fetch recent candlesticks for a timeframe, newest first.

        Args:
            timeframe: Timeframe enum value.
            limit: maximum number of candles to fetch.

        Returns:
            List of Candlestick ORM objects, newest first.
        """
        stmt = (
            select(Candlestick)
            .where(Candlestick.timeframe == timeframe)
            .order_by(desc(Candlestick.candle_time))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def refined_bos(self, timeframe: Timeframe, lookback: int = 50, min_break_abs: float = 0.5, session: Optional[str] = None) -> Optional[MarketStructureEvent]:
        """Detect a refined Break of Structure (BOS).

        Refinements over simple BOS:
        - Require the breaking candle to exceed prior high/low by at least
          `min_break_abs` (absolute price amount) to avoid micro-breaks.
        - Require follow-through: at least one subsequent candle confirming
          the direction (higher close for bullish, lower close for bearish).

        Persists and returns the created MarketStructureEvent or None.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 5)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]

        if len(candles) < 3:
            return None

        # newest-first iteration: candidate is candidate candle, prev_window older
        for idx, candidate in enumerate(candles[:-1]):
            prev_window = candles[idx + 1 : idx + 1 + lookback]
            if not prev_window:
                continue
            prev_high = max(c.high_price for c in prev_window)
            prev_low = min(c.low_price for c in prev_window)

            # Bullish refined BOS
            if candidate.close_price > prev_high and (candidate.close_price - prev_high) >= min_break_abs:
                # require follow-through: any later (newer) candle after candidate with close > candidate.close_price
                newer_candles = candles[:idx]
                follow_through = any(n.close_price > candidate.close_price for n in newer_candles)
                if not follow_through:
                    logger.debug("Candidate bullish BOS at %s lacked follow-through", candidate.candle_time)
                    continue

                event = MarketStructureEvent(
                    event_type="REFINED_BOS_BULL",
                    timeframe=timeframe.value,
                    start_time=candidate.candle_time,
                    high=candidate.high_price,
                    low=candidate.low_price,
                    confidence=0.8,
                    notes=(f"Refined bullish BOS: break={candidate.close_price} prev_high={prev_high} diff={candidate.close_price - prev_high}"),
                )
                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                if existing:
                    return existing
                self.session.add(event)
                await self.session.flush()
                logger.info("Detected refined bullish BOS at %s", candidate.candle_time)
                return event

            # Bearish refined BOS
            if candidate.close_price < prev_low and (prev_low - candidate.close_price) >= min_break_abs:
                newer_candles = candles[:idx]
                follow_through = any(n.close_price < candidate.close_price for n in newer_candles)
                if not follow_through:
                    logger.debug("Candidate bearish BOS at %s lacked follow-through", candidate.candle_time)
                    continue

                event = MarketStructureEvent(
                    event_type="REFINED_BOS_BEAR",
                    timeframe=timeframe.value,
                    start_time=candidate.candle_time,
                    high=candidate.high_price,
                    low=candidate.low_price,
                    confidence=0.8,
                    notes=(f"Refined bearish BOS: break={candidate.close_price} prev_low={prev_low} diff={prev_low - candidate.close_price}"),
                )
                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                if existing:
                    return existing
                self.session.add(event)
                await self.session.flush()
                logger.info("Detected refined bearish BOS at %s", candidate.candle_time)
                return event

        return None

    async def refined_choch(self, timeframe: Timeframe, lookback: int = 60, min_confirmation_candles: int = 1, session: Optional[str] = None) -> Optional[MarketStructureEvent]:
        """Detect a refined Change of Character (CHOCH).

        Refinements:
        - Require an identified structural pivot (older) and a later price that
          breaks that pivot (like refined BOS) to consider a CHOCH.
        - Require `min_confirmation_candles` subsequent confirming candles after
          the break to increase robustness.

        Returns a persisted MarketStructureEvent or None.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 10)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]

        if len(candles) < 4:
            return None

        # use oldest-first ordering for pivot discovery
        rev = list(reversed(candles))
        n = len(rev)

        for i in range(n - 3):
            pivot = rev[i]
            # look for a later candle that breaks pivot high/low
            for j in range(i + 2, n):
                breaker = rev[j]
                # bullish scenario: breaker.close > pivot.high
                if breaker.close_price > pivot.high_price:
                    # ensure existence of at least one middle with lower highs (character change)
                    middles = rev[i + 1 : j]
                    if not any(m.high_price < pivot.high_price for m in middles):
                        continue
                    # require follow-through confirmation after breaker
                    confirmations = rev[j + 1 : j + 1 + min_confirmation_candles]
                    if len(confirmations) < min_confirmation_candles or not all(c.close_price > breaker.close_price for c in confirmations):
                        continue
                    event = MarketStructureEvent(
                        event_type="REFINED_CHOCH_BULL",
                        timeframe=timeframe.value,
                        start_time=breaker.candle_time,
                        high=breaker.high_price,
                        low=breaker.low_price,
                        confidence=0.75,
                        notes=(f"Refined bullish CHOCH: pivot={pivot.candle_time}, breaker={breaker.candle_time}"),
                    )
                    existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                    if existing:
                        return existing
                    self.session.add(event)
                    await self.session.flush()
                    logger.info("Detected refined bullish CHOCH at %s", breaker.candle_time)
                    return event

                # bearish scenario: breaker.close < pivot.low
                if breaker.close_price < pivot.low_price:
                    middles = rev[i + 1 : j]
                    if not any(m.low_price > pivot.low_price for m in middles):
                        continue
                    confirmations = rev[j + 1 : j + 1 + min_confirmation_candles]
                    if len(confirmations) < min_confirmation_candles or not all(c.close_price < breaker.close_price for c in confirmations):
                        continue
                    event = MarketStructureEvent(
                        event_type="REFINED_CHOCH_BEAR",
                        timeframe=timeframe.value,
                        start_time=breaker.candle_time,
                        high=breaker.high_price,
                        low=breaker.low_price,
                        confidence=0.75,
                        notes=(f"Refined bearish CHOCH: pivot={pivot.candle_time}, breaker={breaker.candle_time}"),
                    )
                    existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                    if existing:
                        return existing
                    self.session.add(event)
                    await self.session.flush()
                    logger.info("Detected refined bearish CHOCH at %s", breaker.candle_time)
                    return event

        return None

    async def validate_order_block(self, cand_index: int, timeframe: Timeframe, lookback: int = 200) -> Optional[OrderBlock]:
        """Validate an order-block candidate by index in recent candles.

        Behavior:
        - If cand_index == 0, automatically scan recent candles (newest->oldest)
          and validate the first candidate that meets OB heuristics. This is a
          convenience mode used by tests and API clients.
        - If cand_index > 0, treat it as a newest-first index (0 is newest).

        Args:
            cand_index: index into newest-first array returned by _fetch_recent_candles (0-based). Use 0 to auto-find.
            timeframe: timeframe enum
            lookback: number of candles to fetch

        Returns:
            Persisted OrderBlock record if validated, otherwise None.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback)
        if not candles:
            return None

        # newest-first ordering
        body_sizes = [c.body_size for c in candles if c.body_size is not None]
        median_body = sorted(body_sizes)[len(body_sizes) // 2] if body_sizes else 0.0

        def is_candidate(cand: Candlestick) -> bool:
            if cand.body_size is None:
                return False
            strong = cand.body_size >= max(1.4 * median_body, 0.0)
            small_wicks = (cand.upper_wick <= cand.body_size * 0.6) and (cand.lower_wick <= cand.body_size * 0.6)
            return strong and small_wicks

        # auto-find mode
        if cand_index == 0:
            for idx, cand in enumerate(candles):
                if not is_candidate(cand):
                    continue
                # follow-through must be a newer candle (index < idx)
                follow = candles[idx - 1] if idx - 1 >= 0 else None
                follow_ok = False
                if follow:
                    if cand.close_price > cand.open_price and follow.close_price > cand.close_price:
                        follow_ok = True
                    if cand.close_price < cand.open_price and follow.close_price < cand.close_price:
                        follow_ok = True
                if follow_ok:
                    ob = OrderBlock(
                        timeframe=timeframe.value,
                        top=cand.high_price,
                        bottom=cand.low_price,
                        bullish=(cand.close_price > cand.open_price),
                        notes=f"Validated order block at {cand.candle_time}",
                    )
                    self.session.add(ob)
                    await self.session.flush()
                    logger.info("Validated order block at auto-index %d (%s)", idx, cand.candle_time)
                    return ob
            logger.debug("No auto-validated order block found in recent candles")
            return None

        # explicit index mode (newest-first)
        if cand_index < 0 or cand_index >= len(candles):
            return None
        cand = candles[cand_index]
        if not is_candidate(cand):
            logger.debug("Explicit index candidate failed heuristics: %d", cand_index)
            return None

        follow = candles[cand_index - 1] if cand_index - 1 >= 0 else None
        follow_ok = False
        if follow:
            if cand.close_price > cand.open_price and follow.close_price > cand.close_price:
                follow_ok = True
            if cand.close_price < cand.open_price and follow.close_price < cand.close_price:
                follow_ok = True

        if follow_ok:
            ob = OrderBlock(
                timeframe=timeframe.value,
                top=cand.high_price,
                bottom=cand.low_price,
                bullish=(cand.close_price > cand.open_price),
                notes=f"Validated order block at {cand.candle_time}",
            )
            self.session.add(ob)
            await self.session.flush()
            logger.info("Validated order block at explicit index %d (%s)", cand_index, cand.candle_time)
            return ob

        logger.debug("Order block at explicit index %d lacked follow-through", cand_index)
        return None

    async def confirm_fvg(self, fvg: FairValueGap, lookforward: int = 20) -> bool:
        """Confirm a Fair Value Gap by looking forward for price reaction into the gap.

        Heuristic:
        - Look forward up to `lookforward` candles; if price re-enters the gap bounds
          and then shows a rejection (candle with opposite tail), mark confirmed.

        Returns True if confirmed else False. Does not create new DB rows.
        """
        candles = await self._fetch_recent_candles(Timeframe(fvg.timeframe), limit=lookforward)
        # newest-first, so reverse for chronological checks
        rev = list(reversed(candles))
        for c in rev:
            # enters gap
            if c.low_price <= fvg.top and c.high_price >= fvg.bottom:
                # look for rejection candle after entry (simple: opposite-direction body)
                # find next candles after c
                idx = rev.index(c)
                after = rev[idx + 1 : idx + 4]
                for a in after:
                    # bullish gap confirmation: rejection with bullish candle and wick into gap
                    if fvg.top > fvg.bottom and a.close_price > a.open_price and a.low_price < fvg.top:
                        logger.info("FVG at %s confirmed by candle at %s", fvg.start_time, a.candle_time)
                        return True
                    # bearish gap confirmation
                    if fvg.bottom < fvg.top and a.close_price < a.open_price and a.high_price > fvg.bottom:
                        logger.info("FVG at %s confirmed by candle at %s", fvg.start_time, a.candle_time)
                        return True
        return False

    async def detect_liquidity_sweep(self, timeframe: Timeframe, lookback: int = 200, session: Optional[str] = None) -> List[MarketStructureEvent]:
        """Detect simple liquidity sweeps (quick wick beyond prior extremes).

        Heuristic:
        - A candle whose wick extends beyond the prior N candles' highs or lows
          by a relative tolerance is considered a liquidity sweep.

        Returns list of persisted MarketStructureEvent records.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 5)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if len(candles) < 3:
            return []

        events: List[MarketStructureEvent] = []
        for idx, c in enumerate(candles[:-1]):
            prev = candles[idx + 1 : idx + 1 + 20]
            if not prev:
                continue
            prev_high = max(x.high_price for x in prev)
            prev_low = min(x.low_price for x in prev)
            # wick beyond previous extremes by a small relative threshold
            if c.high_price > prev_high and (c.high_price - prev_high) >= 0.3:
                event = MarketStructureEvent(
                    event_type="LIQUIDITY_SWEEP_HIGH",
                    timeframe=timeframe.value,
                    start_time=c.candle_time,
                    high=c.high_price,
                    low=c.low_price,
                    confidence=0.5,
                    notes=f"High wick swept previous high {prev_high}",
                )
                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                if not existing:
                    self.session.add(event)
                    events.append(event)
            if c.low_price < prev_low and (prev_low - c.low_price) >= 0.3:
                event = MarketStructureEvent(
                    event_type="LIQUIDITY_SWEEP_LOW",
                    timeframe=timeframe.value,
                    start_time=c.candle_time,
                    high=c.high_price,
                    low=c.low_price,
                    confidence=0.5,
                    notes=f"Low wick swept previous low {prev_low}",
                )
                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                if not existing:
                    self.session.add(event)
                    events.append(event)

        if events:
            await self.session.flush()
            logger.info("Detected %d liquidity sweep(s) on %s", len(events), timeframe.value)
        return events
