"""Dashboard API routes for the web/mobile UI.

Provides all endpoints needed to power the dashboard:
- Live chart data
- Trading stats
- Rule performance
- Alert status
- Trade history
- Performance metrics
- Settings
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from models.user import User
from routes.dependencies import get_current_user
from services.dashboard_service import DashboardService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/chart-data", status_code=status.HTTP_200_OK)
async def get_live_chart_data(
    limit: int = 100,
    interval: str = "1h",
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get live candlestick chart data for the dashboard.
    
    Returns OHLCV data for rendering trading charts.
    """
    svc = DashboardService(session)
    chart_data = await svc.get_chart_data(current_user.id, limit=limit, interval=interval)
    return {"data": chart_data, "interval": interval, "count": len(chart_data)}


@router.get("/stats", status_code=status.HTTP_200_OK)
async def get_trading_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get aggregated trading statistics.
    
    Returns counts by signal status, open/closed positions, P&L summary.
    """
    svc = DashboardService(session)
    stats = await svc.get_trading_stats(current_user.id)
    return stats


@router.get("/rules/performance", status_code=status.HTTP_200_OK)
async def get_rule_performance(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get performance metrics for each active trading rule.
    
    Returns pass rate, usage count, accuracy per rule.
    """
    svc = DashboardService(session)
    performance = await svc.get_rule_performance(current_user.id)
    return {"rules": performance}


@router.get("/alerts/status", status_code=status.HTTP_200_OK)
async def get_alert_status(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get alert rule status and recent deliveries.
    
    Returns enabled/disabled rule counts and recent alert logs.
    """
    svc = DashboardService(session)
    status_data = await svc.get_alert_status(current_user.id)
    return status_data


@router.get("/trade-history", status_code=status.HTTP_200_OK)
async def get_trade_history(
    limit: int = 50,
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get historical trades/signals.
    
    Query params:
    - limit: Max records to return (default 50)
    - status_filter: Filter by status (open, closed, rejected)
    """
    svc = DashboardService(session)
    history = await svc.get_trade_history(current_user.id, limit=limit, status=status_filter)
    return {"trades": history, "count": len(history)}


@router.get("/performance", status_code=status.HTTP_200_OK)
async def get_performance_metrics(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get comprehensive performance metrics.
    
    Returns: win rate, ROI, profit factor, max drawdown, consecutive wins/losses.
    """
    svc = DashboardService(session)
    metrics = await svc.get_performance_metrics(current_user.id)
    return metrics


@router.get("/settings", status_code=status.HTTP_200_OK)
async def get_user_settings(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get user's settings and preferences.
    
    Returns email, username, trading preferences, thresholds.
    """
    svc = DashboardService(session)
    settings = await svc.get_user_settings(current_user.id)
    return settings


@router.get("/overview", status_code=status.HTTP_200_OK)
async def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get complete dashboard overview (all sections at once).
    
    Comprehensive endpoint combining stats, performance, alerts, rules.
    """
    svc = DashboardService(session)
    
    # Gather all dashboard data in parallel would be more efficient in production
    stats = await svc.get_trading_stats(current_user.id)
    performance = await svc.get_performance_metrics(current_user.id)
    alerts = await svc.get_alert_status(current_user.id)
    rules = await svc.get_rule_performance(current_user.id)
    recent_trades = await svc.get_trade_history(current_user.id, limit=10)
    
    return {
        "stats": stats,
        "performance": performance,
        "alerts": alerts,
        "rules": rules,
        "recent_trades": recent_trades,
        "user_id": current_user.id,
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }
