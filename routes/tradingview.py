"""TradingView webhook endpoint to ingest external alerts and candles.

This route accepts TradingView-style webhook payloads and records candlesticks
or price updates into the system so the market services can consume them.
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.market_service import MarketDataService
from routes.market_structure_schemas import DetectRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["webhook"])


@router.post("/tradingview", status_code=status.HTTP_201_CREATED)
async def tradingview_webhook(payload: Dict[str, Any], session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    """Accept TradingView webhook JSON and record price or candlestick.

    Expected payload examples:
    - Candlestick: {"type":"candle","timeframe":"1m","open":...,"high":...,"low":...,"close":...,"time":"2026-07-15T12:00:00Z"}
    - Alert/price: {"type":"price","bid":...,"ask":...,"time":"2026-07-15T12:00:00Z"}
    """
    try:
        md = MarketDataService(session)

        ptype = payload.get("type")
        if ptype == "candle":
            tf = payload.get("timeframe")
            # Map timeframe strings to Timeframe enum handled by MarketDataService.create_candlestick caller
            # Parse fields
            o = float(payload["open"])
            h = float(payload["high"])
            l = float(payload["low"])
            c = float(payload["close"])
            t_str = payload.get("time")
            if t_str:
                t = datetime.fromisoformat(t_str.replace("Z", "+00:00")).astimezone(timezone.utc)
            else:
                t = datetime.now(timezone.utc)

            # Accept common timeframe strings like '1m','5m','1h'
            from models.market import Timeframe

            try:
                timeframe = Timeframe(tf)
            except Exception:
                # Fallback: default to M1
                timeframe = Timeframe.M1

            cs = await md.create_candlestick(
                timeframe=timeframe,
                open_price=o,
                high_price=h,
                low_price=l,
                close_price=c,
                candle_time=t,
            )
            if not cs:
                raise HTTPException(status_code=500, detail="Failed to create candlestick")
            await session.commit()
            return {"status": "ok", "candlestick_id": cs.id}

        elif ptype == "price":
            bid = float(payload.get("bid"))
            ask = float(payload.get("ask"))
            t_str = payload.get("time")
            if t_str:
                t = datetime.fromisoformat(t_str.replace("Z", "+00:00")).astimezone(timezone.utc)
            else:
                t = datetime.now(timezone.utc)

            price = await md.record_price(bid=bid, ask=ask, recorded_at=t)
            if not price:
                raise HTTPException(status_code=500, detail="Failed to record price")
            await session.commit()
            return {"status": "ok", "price_id": price.id}

        else:
            raise HTTPException(status_code=400, detail="Unsupported payload type")
    except KeyError as ke:
        raise HTTPException(status_code=400, detail=f"Missing field: {ke}")
    except Exception as exc:
        logger.exception("Error processing TradingView webhook: %s", exc)
        raise HTTPException(status_code=500, detail="Internal error")
