from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PerformanceTracker:
    """
    Lightweight runtime performance tracker.
    Kept intentionally minimal to satisfy trading.py imports and future extension.
    """

    start_time: datetime
    initial_balance: float = 0.0
    current_balance: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    max_drawdown: float = 0.0
    consecutive_losses: int = 0
    consecutive_wins: int = 0
    daily_pnl: dict = field(default_factory=dict)

    def update_trade(self, pnl: float) -> None:
        self.total_trades += 1
        self.total_pnl += float(pnl)
        if pnl > 0:
            self.winning_trades += 1
            self.consecutive_wins += 1
            self.consecutive_losses = 0
        else:
            self.losing_trades += 1
            self.consecutive_losses += 1
            self.consecutive_wins = 0

    @property
    def win_rate(self) -> float:
        if self.total_trades <= 0:
            return 0.0
        return (self.winning_trades / self.total_trades) * 100.0

