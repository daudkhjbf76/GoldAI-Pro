"""Market structure analysis service.

Provides detection utilities for:
- Break of Structure (BOS)
- Change of Character (CHOCH)
- Liquidity zones (simple detection)
- Fair Value Gaps (FVG)
- Order Blocks (simple heuristics)

The algorithms are intentionally conservative and deterministic so they can
be extended and replaced with user-trained rules later in the AI Trainer.
"""
import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from utils.sessions import get_session_label, get_session_windows_for_date

from models.market import Candlestick, Timeframe
from models.market_structure import (
    MarketStructureEvent,
    LiquidityZone,
    OrderBlock,
    FairValueGap,
)

logger = logging.getLogger(__name__)


class MarketStructureService:
    """Service responsible for detecting and storing market structure events."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize the service with a database session.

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
        """Return an existing market structure event for the same type, timeframe, and start time."""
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

    async def _existing_fvg(
        self,
        timeframe: Timeframe,
        start_time,
        top: float,
        bottom: float,
    ) -> Optional[FairValueGap]:
        """Return an existing Fair Value Gap with the same timeframe, start time, and gap bounds."""
        stmt = (
            select(FairValueGap)
            .where(
                FairValueGap.timeframe == timeframe.value,
                FairValueGap.start_time == start_time,
                FairValueGap.top == top,
                FairValueGap.bottom == bottom,
            )
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _fetch_recent_candles(self, timeframe: Timeframe, limit: int = 100) -> List[Candlestick]:
        """Fetch recent candlesticks for a timeframe ordered newest first.

        Args:
            timeframe: Timeframe enum.
            limit: Number of candles to fetch.

        Returns:
            List of Candlestick ORM objects (newest first).
        """
        stmt = (
            select(Candlestick)
            .where(Candlestick.timeframe == timeframe)
            .order_by(desc(Candlestick.candle_time))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def detect_bos(self, timeframe: Timeframe, lookback: int = 30, session: str | None = None) -> Optional[MarketStructureEvent]:
        """Detect a simple Break of Structure (BOS).

        Simple heuristic:
        - For bullish BOS: latest close > max(high of previous lookback candles)
        - For bearish BOS: latest close < min(low of previous lookback candles)

        Stores event in DB and returns the created event object.
        """
        # Fetch a window of recent candles and attempt to find any candle within
        # the window that breaks previous highs/lows. This is more robust when
        # the database contains other recent candles (tests or background data).
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 5)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]

        if len(candles) < 2:
            return None

        # Iterate through recent candles (newest first) and test each as a candidate
        # for a Break of Structure against the candles that are older than it.
        for idx, candidate in enumerate(candles[:-1]):
            prev_candles = candles[idx + 1 : idx + 1 + lookback]
            if not prev_candles:
                continue

            prev_highs = [c.high_price for c in prev_candles]
            prev_lows = [c.low_price for c in prev_candles]

            bullish_bos = candidate.close_price > max(prev_highs)
            bearish_bos = candidate.close_price < min(prev_lows)

            if bullish_bos:
                event = MarketStructureEvent(
                    event_type="BOS_BULL",
                    timeframe=timeframe.value,
                    start_time=candidate.candle_time,
                    high=candidate.high_price,
                    low=candidate.low_price,
                    confidence=0.7,
                    notes=f"Candle at {candidate.candle_time} closed {candidate.close_price} broke previous highs {max(prev_highs)}",
                )
                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                if existing:
                    return existing
                self.session.add(event)
                await self.session.flush()
                logger.info("Detected bullish BOS at %s (%s)", candidate.candle_time, timeframe.value)
                return event

            if bearish_bos:
                event = MarketStructureEvent(
                    event_type="BOS_BEAR",
                    timeframe=timeframe.value,
                    start_time=candidate.candle_time,
                    high=candidate.high_price,
                    low=candidate.low_price,
                    confidence=0.7,
                    notes=f"Candle at {candidate.candle_time} closed {candidate.close_price} broke previous lows {min(prev_lows)}",
                )
                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                if existing:
                    return existing
                self.session.add(event)
                await self.session.flush()
                logger.info("Detected bearish BOS at %s (%s)", candidate.candle_time, timeframe.value)
                return event

        return None

    async def detect_fvg(self, timeframe: Timeframe, lookback: int = 50, session: str | None = None) -> List[FairValueGap]:
        """Detect simple Fair Value Gaps (FVG) between 3-candle patterns.
 
        Heuristic:
        - For bullish FVG: Middle candle's high < next candle's low -> gap
        - For bearish FVG: Middle candle's low > next candle's high -> gap
 
        Returns list of created FVG records.
        """
        created: List[FairValueGap] = []
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 2)
        if session:
            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        # iterate from newest to older, need at least 3 candles
        for i in range(len(candles) - 2):
            c0 = candles[i + 2]  # older
            c1 = candles[i + 1]
            c2 = candles[i]  # latest in this trio
 
            # bullish gap (upward): middle high < newest low
            if c1.high_price < c2.low_price:
                top = c2.low_price
                bottom = c1.high_price
                existing = await self._existing_fvg(timeframe, c1.candle_time, top, bottom)
                if existing:
                    created.append(existing)
                else:
                    fvg = FairValueGap(
                        timeframe=timeframe.value,
                        start_time=c1.candle_time,
                        top=top,
                        bottom=bottom,
                    )
                    self.session.add(fvg)
                    created.append(fvg)
 
            # bearish gap (downward): middle low > newest high
            if c1.low_price > c2.high_price:
                top = c1.low_price
                bottom = c2.high_price
                existing = await self._existing_fvg(timeframe, c1.candle_time, top, bottom)
                if existing:
                    created.append(existing)
                else:
                    fvg = FairValueGap(
                        timeframe=timeframe.value,
                        start_time=c1.candle_time,
                        top=top,
                        bottom=bottom,
                    )
                    self.session.add(fvg)
                    created.append(fvg)
 
        if created:
            await self.session.flush()
            logger.info("Detected %d FVG(s) on %s", len(created), timeframe.value)
        return created

    async def detect_premium_discount(
        self,
        timeframe: Timeframe,
        lookback: int = 50,
        threshold_ratio: float = 0.25,
        session: str | None = None,
    ) -> Optional[MarketStructureEvent]:
        """Detect premium or discount price conditions relative to recent range.
 
        Heuristic:
        - Build a reference range from previous candle closes.
        - If the latest close is materially above the recent mean, it is tagged as PREMIUM.
        - If the latest close is materially below the recent mean, it is tagged as DISCOUNT.
 
        Returns a persisted MarketStructureEvent if a pricing condition is detected.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 2)
        if session:
           candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if len(candles) < 6:
           return None
 
        latest = candles[0]
        reference_closes = [c.close_price for c in candles[1 : lookback + 1]]
        if not reference_closes:
           return None
 
        avg_close = sum(reference_closes) / len(reference_closes)
        range_size = max(reference_closes) - min(reference_closes)
        threshold = max(range_size * threshold_ratio, avg_close * 0.002)
 
        if latest.close_price >= avg_close + threshold:
           event_type = "PREMIUM"
           notes = (
               f"Price at {latest.close_price} is above recent average {avg_close:.2f} by threshold {threshold:.2f}."
           )
        elif latest.close_price <= avg_close - threshold:
           event_type = "DISCOUNT"
           notes = (
               f"Price at {latest.close_price} is below recent average {avg_close:.2f} by threshold {threshold:.2f}."
           )
        else:
           return None
 
        event = MarketStructureEvent(
           event_type=event_type,
           timeframe=timeframe.value,
           start_time=latest.candle_time,
           high=latest.high_price,
           low=latest.low_price,
           confidence=0.5,
           notes=notes,
        )
        existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
        if existing:
            return existing
        self.session.add(event)
        await self.session.flush()
        logger.info("Detected %s condition at %s on %s", event_type, latest.candle_time, timeframe.value)
        return event

    async def detect_choch(self, timeframe: Timeframe, lookback: int = 50, session: str | None = None) -> Optional[MarketStructureEvent]:
        """Detect a simple Change of Character (CHOCH).

        Heuristic (triad pattern):
        - Consider triples of candles (older, middle, latest).
        - Bullish CHOCH: middle.high < older.high and latest.high > older.high
        - Bearish CHOCH: middle.low > older.low and latest.low < older.low

        This is a conservative pattern detector meant to flag changes in
        directional character that can later be refined by user training.

        Returns the first detected MarketStructureEvent or None.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 2)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]

        # need at least 3 candles to evaluate the triad
        if len(candles) < 3:
            return None

        # Work with oldest-first ordering for clearer triad evaluation.
        rev = list(reversed(candles))  # now oldest -> newest
        n = len(rev)
        # More robust approach: allow non-adjacent middle candles between an older and latest.
        for i in range(n - 2):
            older = rev[i]
            for k in range(i + 2, n):
                latest = rev[k]
                # find any middle between i and k
                middles = rev[i + 1 : k]
                if not middles:
                    continue

                # Bullish CHOCH: any middle with high < older.high and latest.high > older.high
                if latest.high_price > older.high_price:
                    found_middle = any(m.high_price < older.high_price for m in middles)
                    if found_middle:
                        # pick the most recent middle for notes
                        recent_mid = middles[-1]
                        event = MarketStructureEvent(
                            event_type="CHOCH_BULL",
                            timeframe=timeframe.value,
                            start_time=latest.candle_time,
                            high=latest.high_price,
                            low=latest.low_price,
                            confidence=0.6,
                            notes=(
                                f"Bullish CHOCH pattern: older.high={older.high_price}, "
                                f"middle.high={recent_mid.high_price}, latest.high={latest.high_price}"
                            ),
                        )
                        existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                        if existing:
                            return existing
                        self.session.add(event)
                        await self.session.flush()
                        logger.info("Detected bullish CHOCH at %s (%s)", latest.candle_time, timeframe.value)
                        return event

                # Bearish CHOCH: any middle with low > older.low and latest.low < older.low
                if latest.low_price < older.low_price:
                    found_middle = any(m.low_price > older.low_price for m in middles)
                    if found_middle:
                        recent_mid = middles[-1]
                        event = MarketStructureEvent(
                            event_type="CHOCH_BEAR",
                            timeframe=timeframe.value,
                            start_time=latest.candle_time,
                            high=latest.high_price,
                            low=latest.low_price,
                            confidence=0.6,
                            notes=(
                                f"Bearish CHOCH pattern: older.low={older.low_price}, "
                                f"middle.low={recent_mid.low_price}, latest.low={latest.low_price}"
                            ),
                        )
                        existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                        if existing:
                            return existing
                        self.session.add(event)
                        await self.session.flush()
                        logger.info("Detected bearish CHOCH at %s (%s)", latest.candle_time, timeframe.value)
                        return event

        return None

    async def detect_liquidity_zones(self, timeframe: Timeframe, lookback: int = 200, session: str | None = None) -> List[LiquidityZone]:
        """Detect very simple liquidity zones based on cluster of highs/lows.

        Heuristic:
        - Compute histogram bins of highs and lows; pick top bins as zones.
        - For simplicity, pick zones around highest-frequency price levels.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if not candles:
            return []

        highs = [c.high_price for c in candles]
        lows = [c.low_price for c in candles]
        prices = highs + lows
        # naive approach: pick 2 zones centered at median +/- std
        import statistics

        med = statistics.median(prices)
        std = statistics.pstdev(prices) if len(prices) > 1 else 0.0

        zones: List[LiquidityZone] = []
        zone1_top = med + std * 0.5
        zone1_bottom = med + std * 0.1
        zone2_top = med - std * 0.1
        zone2_bottom = med - std * 0.5

        z1 = LiquidityZone(timeframe=timeframe.value, top=zone1_top, bottom=zone1_bottom, strength=0.5)
        z2 = LiquidityZone(timeframe=timeframe.value, top=zone2_top, bottom=zone2_bottom, strength=0.5)
        self.session.add_all([z1, z2])
        await self.session.flush()
        logger.info("Detected 2 liquidity zones on %s", timeframe.value)
        return [z1, z2]

    async def detect_order_blocks(self, timeframe: Timeframe, lookback: int = 200, session: str | None = None) -> List[OrderBlock]:
        """Detect simple order blocks using candlestick body heuristics.

        Heuristic (conservative):
        - Compute average body size over lookback.
        - A candidate order block is a candle with body_size >= 1.5 * avg_body
          and small wicks (relative to body), indicating a strong directional
          move potentially originating from an institutional order cluster.
        - For bullish order blocks: candidate is bullish and followed by at least
          one candle that confirms upside follow-through (higher close).
        - For bearish order blocks: candidate is bearish and followed by at least
          one candle that confirms downside follow-through (lower close).

        Returns created OrderBlock records.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if not candles:
            return []

        # Work oldest -> newest for detection clarity
        rev = list(reversed(candles))

        body_sizes = [c.body_size for c in rev if c.body_size is not None]
        avg_body = sum(body_sizes) / len(body_sizes) if body_sizes else 0.0

        created: List[OrderBlock] = []

        for i in range(len(rev) - 1):
            cand = rev[i]
            follow = rev[i + 1]

            # basic confirmation checks
            if avg_body <= 0:
                continue

            strong_body = cand.body_size >= avg_body * 1.5
            small_wicks = (cand.upper_wick <= cand.body_size * 0.5) and (cand.lower_wick <= cand.body_size * 0.5)

            # bullish candidate
            if cand.close_price > cand.open_price and strong_body and small_wicks:
                if follow.close_price > cand.close_price:
                    ob = OrderBlock(
                        timeframe=timeframe.value,
                        top=cand.high_price,
                        bottom=cand.low_price,
                        bullish=True,
                        notes=f"Bullish order block candidate at {cand.candle_time}",
                    )
                    self.session.add(ob)
                    created.append(ob)

            # bearish candidate
            if cand.close_price < cand.open_price and strong_body and small_wicks:
                if follow.close_price < cand.close_price:
                    ob = OrderBlock(
                        timeframe=timeframe.value,
                        top=cand.high_price,
                        bottom=cand.low_price,
                        bullish=False,
                        notes=f"Bearish order block candidate at {cand.candle_time}",
                    )
                    self.session.add(ob)
                    created.append(ob)

        if created:
            await self.session.flush()
            logger.info("Detected %d order block(s) on %s", len(created), timeframe.value)
        return created

    async def detect_mitigation(self, timeframe: Timeframe, lookback: int = 200, session: str | None = None) -> List[MarketStructureEvent]:
        """Detect mitigation moves into previously identified order blocks.

        Heuristic:
        - Identify candidate order blocks using the same conservative body heuristic.
        - Look for later candles that retrace into the order block bounds and have
          a small body relative to recent average body size (sign of mitigation).

        Returns a list of MarketStructureEvent records representing mitigation
        occurrences. These are persisted to the DB and returned.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback)
        if session:
            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if not candles:
            return []
 
        rev = list(reversed(candles))  # oldest -> newest
        body_sizes = [c.body_size for c in rev if c.body_size is not None]
        avg_body = sum(body_sizes) / len(body_sizes) if body_sizes else 0.0

        mitigations: List[MarketStructureEvent] = []

        # First, collect candidate order blocks in the window (index in rev)
        candidates = []
        for i in range(len(rev) - 1):
            cand = rev[i]
            if avg_body <= 0:
                continue
            strong_body = cand.body_size >= avg_body * 1.5
            small_wicks = (cand.upper_wick <= cand.body_size * 0.5) and (cand.lower_wick <= cand.body_size * 0.5)
            if (cand.close_price > cand.open_price and strong_body and small_wicks) or (
                cand.close_price < cand.open_price and strong_body and small_wicks
            ):
                candidates.append((i, cand))

        # For each candidate OB, scan forward for a mitigation candle
        for idx, ob_cand in candidates:
            ob_top = ob_cand.high_price
            ob_bottom = ob_cand.low_price
            bullish = ob_cand.close_price > ob_cand.open_price
            # scan for retrace into OB (later candles overlapping OB) with small body
            for j in range(idx + 1, len(rev)):
                later = rev[j]
                # overlap check
                overlaps = not (later.high_price < ob_bottom or later.low_price > ob_top)
                # Consider mitigation when the later candle has a relatively small body
                # compared to the order block candle (more robust than comparing to avg_body).
                small_body = False
                if ob_cand.body_size and ob_cand.body_size > 0:
                    small_body = later.body_size <= ob_cand.body_size * 0.6
                elif avg_body > 0:
                    small_body = later.body_size <= avg_body * 0.7

                if overlaps and small_body:
                    event_type = "MITIGATION_BULL" if bullish else "MITIGATION_BEAR"
                    event = MarketStructureEvent(
                        event_type=event_type,
                        timeframe=timeframe.value,
                        start_time=later.candle_time,
                        high=later.high_price,
                        low=later.low_price,
                        confidence=0.45,
                        notes=(f"Mitigation into OB at {ob_cand.candle_time}: ob_top={ob_top}, ob_bottom={ob_bottom}, "
                               f"mit_candle={later.candle_time}, mit_body={later.body_size}"),
                    )
                    existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                    if existing:
                        mitigations.append(existing)
                    else:
                        self.session.add(event)
                        mitigations.append(event)
                    # do not create multiple mitigations for same OB candidate
                    break

        if mitigations:
            await self.session.flush()
            logger.info("Detected %d mitigation(s) on %s", len(mitigations), timeframe.value)
        return mitigations

    async def detect_breaker_blocks(self, timeframe: Timeframe, lookback: int = 200, session: str | None = None) -> List[MarketStructureEvent]:
        """Detect breaker blocks.

        Heuristic:
        - Find a breakout candle that breaches previous highs/lows (BOS-like).
        - Locate earlier order block candidates that overlap the breakout zone.
        - If price returns to that block area after breakout and then resumes in
          breakout direction, mark a breaker block event.

        Returns persisted MarketStructureEvent records.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback + 5)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if len(candles) < 3:
            return []

        rev = list(reversed(candles))  # oldest -> newest
        events: List[MarketStructureEvent] = []

        # Simple breakout scan: for each candidate latest, compare to previous window highs/lows
        for k in range(len(rev) - 1, 0, -1):
            latest = rev[k]
            prev_window = rev[:k]
            prev_high = max((c.high_price for c in prev_window), default=None)
            prev_low = min((c.low_price for c in prev_window), default=None)
            if prev_high is None or prev_low is None:
                continue
            # bullish breakout
            if latest.close_price > prev_high:
                # find earlier OB that overlaps prev_high area
                for i, cand in enumerate(prev_window):
                    if cand.high_price >= prev_high * 0.98 and cand.low_price <= prev_high * 1.02:
                        # check for a return into that cand range after breakout
                        for later in rev[k + 1 :] if k + 1 < len(rev) else []:
                            overlaps = not (later.high_price < cand.low_price or later.low_price > cand.high_price)
                            if overlaps and later.close_price > latest.close_price:
                                event = MarketStructureEvent(
                                    event_type="BREAKER_BLOCK_BULL",
                                    timeframe=timeframe.value,
                                    start_time=later.candle_time,
                                    high=later.high_price,
                                    low=later.low_price,
                                    confidence=0.5,
                                    notes=(f"Breaker block candidate: ob_cand={cand.candle_time}, breakout={latest.candle_time}, "
                                           f"return={later.candle_time}"),
                                )
                                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                                if existing:
                                    events.append(existing)
                                else:
                                    self.session.add(event)
                                    events.append(event)
                                break
                        if events:
                            break
            # bearish breakout
            if latest.close_price < prev_low:
                for i, cand in enumerate(prev_window):
                    if cand.low_price <= prev_low * 1.02 and cand.high_price >= prev_low * 0.98:
                        for later in rev[k + 1 :] if k + 1 < len(rev) else []:
                            overlaps = not (later.high_price < cand.low_price or later.low_price > cand.high_price)
                            if overlaps and later.close_price < latest.close_price:
                                event = MarketStructureEvent(
                                    event_type="BREAKER_BLOCK_BEAR",
                                    timeframe=timeframe.value,
                                    start_time=later.candle_time,
                                    high=later.high_price,
                                    low=later.low_price,
                                    confidence=0.5,
                                    notes=(f"Breaker block candidate: ob_cand={cand.candle_time}, breakout={latest.candle_time}, "
                                           f"return={later.candle_time}"),
                                )
                                existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                                if existing:
                                    events.append(existing)
                                else:
                                    self.session.add(event)
                                    events.append(event)
                                break
                        if events:
                            break
            if events:
                break

        if events:
            await self.session.flush()
            logger.info("Detected %d breaker block(s) on %s", len(events), timeframe.value)
        return events

    async def detect_equal_levels(self, timeframe: Timeframe, lookback: int = 200, tolerance: float = 0.2, session: str | None = None) -> List[MarketStructureEvent]:
        """Detect equal highs and equal lows within a tolerance (absolute price).

        Heuristic:
        - Scan highs for pairs within `tolerance` and record EQUAL_HIGH events.
        - Scan lows for pairs within `tolerance` and record EQUAL_LOW events.

        Returns persisted events.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback)
        if session:
            from utils.sessions import get_session_label

            candles = [c for c in candles if get_session_label(c.candle_time) == session]
        if not candles:
            return []

        rev = list(reversed(candles))  # oldest -> newest
        events: List[MarketStructureEvent] = []

        highs = [(i, c.high_price, c.candle_time) for i, c in enumerate(rev)]
        lows = [(i, c.low_price, c.candle_time) for i, c in enumerate(rev)]

        # find equal highs
        for i in range(len(highs)):
            for j in range(i + 1, len(highs)):
                if abs(highs[i][1] - highs[j][1]) <= tolerance:
                    event = MarketStructureEvent(
                        event_type="EQUAL_HIGH",
                        timeframe=timeframe.value,
                        start_time=highs[j][2],
                        high=max(highs[i][1], highs[j][1]),
                        low=min(highs[i][1], highs[j][1]),
                        confidence=0.4,
                        notes=(f"Equal highs at {highs[i][2]} and {highs[j][2]} values {highs[i][1]} ~ {highs[j][1]}"),
                    )
                    existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                    if existing:
                        events.append(existing)
                    else:
                        self.session.add(event)
                        events.append(event)
                    break

        # find equal lows
        for i in range(len(lows)):
            for j in range(i + 1, len(lows)):
                if abs(lows[i][1] - lows[j][1]) <= tolerance:
                    event = MarketStructureEvent(
                        event_type="EQUAL_LOW",
                        timeframe=timeframe.value,
                        start_time=lows[j][2],
                        high=max(lows[i][1], lows[j][1]),
                        low=min(lows[i][1], lows[j][1]),
                        confidence=0.4,
                        notes=(f"Equal lows at {lows[i][2]} and {lows[j][2]} values {lows[i][1]} ~ {lows[j][1]}"),
                    )
                    existing = await self._existing_structure_event(event.event_type, timeframe, event.start_time)
                    if existing:
                        events.append(existing)
                    else:
                        self.session.add(event)
                        events.append(event)
                    break

        if events:
            await self.session.flush()
            logger.info("Detected %d equal-level(s) on %s", len(events), timeframe.value)
        return events

    async def list_structure_events(self, timeframe: Optional[Timeframe] = None, limit: int = 100) -> List[MarketStructureEvent]:
        """List stored market structure events, optional timeframe filter."""
        stmt = select(MarketStructureEvent).order_by(MarketStructureEvent.created_at.desc()).limit(limit)
        if timeframe:
            stmt = stmt.where(MarketStructureEvent.timeframe == timeframe.value)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def detect_sessions(self, timeframe: Timeframe, lookback: int = 200) -> List[dict]:
        """Detect which market sessions recent candles fall into.
 
        Returns a list of dicts with session name, candle count, and session window.
        """
        candles = await self._fetch_recent_candles(timeframe, limit=lookback)
        if not candles:
            return []
 
        counts: dict[str, int] = {}
        for c in candles:
            label = get_session_label(c.candle_time)
            counts[label] = counts.get(label, 0) + 1
 
        latest = candles[0]
        windows = {name: (start, end) for name, start, end in get_session_windows_for_date(latest.candle_time)}
        result = []
        for session_name, count in counts.items():
            window = windows.get(session_name)
            result.append(
                {
                    "name": session_name,
                    "count": count,
                    "start_time": window[0] if window else latest.candle_time,
                    "end_time": window[1] if window else latest.candle_time,
                }
            )
 
        logger.info("Detected session distribution on %s: %s", timeframe.value, result)
        return result

    async def clear_old_events(self, older_than_days: int = 30) -> int:
        """Delete events older than given days (maintenance).

        Returns number of deleted rows.
        """
        cutoff = datetime.now(timezone.utc).timestamp() - older_than_days * 24 * 3600
        # Note: for simplicity, use created_at comparison via SQL func
        stmt = select(MarketStructureEvent).where(func.strftime('%s', MarketStructureEvent.created_at) < str(int(cutoff)))
        result = await self.session.execute(stmt)
        events = result.scalars().all()
        count = len(events)
        for e in events:
            await self.session.delete(e)
        await self.session.flush()
        logger.info("Cleared %d old market structure events", count)
        return count
