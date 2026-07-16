"""Dashboard service for aggregating and serving dashboard data.

Provides unified access to chart data, trading stats, rule performance,
alert status, and user settings for the dashboard UI.
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models.signal import TradingSignal, SignalStatus
from models.broker import Position
from models.rule import TradingRule, RuleStatus
from models.market import Candlestick
from models.alert import AlertRule, AlertLog

logger = logging.getLogger(__name__)


class DashboardService:
    """Aggregate and serve dashboard data."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize with DB session."""
        self.session = session

    async def get_chart_data(
        self,
        user_id: int,
        limit: int = 100,
        interval: str = "1h",
    ) -> List[Dict[str, Any]]:
        """Get candlestick data for live chart.
        
        Args:
            user_id: User requesting data (for permissions, not filtering)
            limit: Number of candles to return
            interval: Candle interval (1m, 5m, 15m, 1h, 4h, 1d)
        
        Returns:
            List of candlestick dicts with OHLCV data
        """
        # Market data is global (XAUUSD), not per-user
        stmt = (
            select(Candlestick)
            .order_by(Candlestick.candle_time.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        candles = result.scalars().all()
        
        return [
            {
                "timestamp": c.candle_time.isoformat() if c.candle_time else None,
                "open": float(c.open_price or 0),
                "high": float(c.high_price or 0),
                "low": float(c.low_price or 0),
                "close": float(c.close_price or 0),
                "volume": float(c.volume) if c.volume else 0,
            }
            for c in reversed(candles)  # Return in chronological order
        ]

    async def get_trading_stats(self, user_id: int) -> Dict[str, Any]:
        """Get aggregated trading statistics.
        
        Returns stats on open/closed signals, P&L, win rate, etc.
        """
        # Count signals by status
        stmt = select(TradingSignal.status, func.count(TradingSignal.id)).where(
            TradingSignal.user_id == user_id
        ).group_by(TradingSignal.status)
        result = await self.session.execute(stmt)
        signal_counts = {str(status): count for status, count in result.all()}
        
        # Get open/closed positions
        open_pos_stmt = select(func.count(Position.id)).where(
            and_(Position.user_id == user_id, Position.is_active == True)
        )
        result = await self.session.execute(open_pos_stmt)
        open_positions = result.scalar() or 0
        
        # Get closed positions for PnL
        closed_pos_stmt = select(Position).where(
            and_(Position.user_id == user_id, Position.is_active == False)
        )
        result = await self.session.execute(closed_pos_stmt)
        closed_positions = result.scalars().all()
        
        total_pnl = sum(p.profit_loss or 0 for p in closed_positions)
        winning_trades = sum(1 for p in closed_positions if (p.profit_loss or 0) > 0)
        losing_trades = sum(1 for p in closed_positions if (p.profit_loss or 0) < 0)
        
        return {
            "signals": {
                "total": sum(signal_counts.values()),
                "by_status": signal_counts,
            },
            "positions": {
                "open": open_positions,
                "closed": len(closed_positions),
                "total": open_positions + len(closed_positions),
            },
            "pnl": {
                "total": float(total_pnl),
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "win_rate": (
                    winning_trades / (winning_trades + losing_trades) * 100
                    if (winning_trades + losing_trades) > 0
                    else 0
                ),
            },
        }

    async def get_rule_performance(self, user_id: int) -> List[Dict[str, Any]]:
        """Get performance stats for each active rule.
        
        Returns win rate, accuracy, usage count per rule.
        """
        stmt = select(TradingRule).where(
            and_(TradingRule.user_id == user_id, TradingRule.status == RuleStatus.ACTIVE)
        )
        result = await self.session.execute(stmt)
        rules = result.scalars().all()
        
        rule_stats = []
        for rule in rules:
            rule_stats.append({
                "rule_id": rule.id,
                "name": rule.name,
                "status": rule.status.value if rule.status else "unknown",
                "pass_rate": float(rule.pass_rate or 0),
                "created_at": rule.created_at.isoformat() if rule.created_at else None,
            })
        
        return rule_stats

    async def get_alert_status(self, user_id: int) -> Dict[str, Any]:
        """Get alert rule status and recent delivery logs.
        
        Returns enabled/disabled rules and recent alert activity.
        """
        stmt = select(AlertRule).where(AlertRule.user_id == user_id)
        result = await self.session.execute(stmt)
        rules = result.scalars().all()
        
        # Recent logs
        log_stmt = (
            select(AlertLog)
            .where(AlertLog.user_id == user_id)
            .order_by(AlertLog.created_at.desc())
            .limit(10)
        )
        result = await self.session.execute(log_stmt)
        logs = result.scalars().all()
        
        return {
            "rules": {
                "total": len(rules),
                "enabled": sum(1 for r in rules if r.enabled),
                "disabled": sum(1 for r in rules if not r.enabled),
            },
            "recent_alerts": [
                {
                    "id": log.id,
                    "channel": log.channel,
                    "status": log.status,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                }
                for log in logs
            ],
        }

    async def get_trade_history(
        self,
        user_id: int,
        limit: int = 50,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Get historical trades/signals.
        
        Args:
            user_id: User requesting data
            limit: Max records to return
            status: Filter by signal status (pending, triggered, closed, cancelled, rejected)
        
        Returns:
            List of trade/signal records
        """
        stmt = select(TradingSignal).where(TradingSignal.user_id == user_id)
        
        if status:
            stmt = stmt.where(TradingSignal.status == status)
        
        stmt = stmt.order_by(TradingSignal.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        signals = result.scalars().all()
        
        return [
            {
                "id": s.id,
                "type": s.signal_type.value if s.signal_type else "unknown",
                "status": s.status.value if s.status else "unknown",
                "entry_price": float(s.entry_price or 0),
                "stop_loss": float(s.stop_loss or 0),
                "take_profit": float(s.take_profit or 0),
                "confidence": float(s.confidence_score or 0),
                "risk_reward": float(s.risk_reward_ratio or 0),
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "closed_at": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s in signals
        ]

    async def get_performance_metrics(self, user_id: int) -> Dict[str, Any]:
        """Get comprehensive performance metrics.
        
        Returns: win rate, ROI, profit factor, max drawdown, etc.
        """
        stmt = select(Position).where(
            and_(Position.user_id == user_id, Position.is_active == False)
        )
        result = await self.session.execute(stmt)
        positions = result.scalars().all()
        
        if not positions:
            return {
                "total_trades": 0,
                "win_rate": 0,
                "avg_win": 0,
                "avg_loss": 0,
                "roi": 0,
                "max_consecutive_wins": 0,
                "max_consecutive_losses": 0,
            }
        
        pnls = [p.profit_loss or 0 for p in positions]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p < 0]
        
        consecutive_wins = 0
        consecutive_losses = 0
        max_consecutive_wins = 0
        max_consecutive_losses = 0
        
        for pnl in pnls:
            if pnl > 0:
                consecutive_wins += 1
                max_consecutive_wins = max(max_consecutive_wins, consecutive_wins)
                consecutive_losses = 0
            else:
                consecutive_losses += 1
                max_consecutive_losses = max(max_consecutive_losses, consecutive_losses)
                consecutive_wins = 0
        
        return {
            "total_trades": len(positions),
            "win_rate": len(wins) / len(positions) * 100 if positions else 0,
            "avg_win": sum(wins) / len(wins) if wins else 0,
            "avg_loss": sum(losses) / len(losses) if losses else 0,
            "profit_factor": (sum(wins) / abs(sum(losses))) if sum(losses) != 0 else 0,
            "roi": (sum(pnls) / len(positions)) if positions else 0,
            "total_pnl": sum(pnls),
            "max_consecutive_wins": max_consecutive_wins,
            "max_consecutive_losses": max_consecutive_losses,
        }

    async def get_user_settings(self, user_id: int) -> Dict[str, Any]:
        """Get user's dashboard and trading settings."""
        from models.user import User
        
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        user = result.scalars().first()
        
        if not user:
            return {}
        
        return {
            "email": user.email,
            "is_active": user.is_active,
            "signal_pass_rate_threshold": float(user.signal_pass_rate_threshold or 0.5),
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }

