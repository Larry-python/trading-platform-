from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import MetaTrader5 as mt5


def base_symbol(sym: str) -> str:
    return str(sym).upper().split(".")[0].strip()


def order_check_ok(request: dict) -> tuple[bool, str]:
    """
    Pre-flight margin / validity check (TRADE_ACTION_DEAL or TRADE_ACTION_PENDING).
    """
    try:
        r = mt5.order_check(request)
    except Exception as e:
        return False, str(e)
    if r is None:
        return False, f"order_check=None mt5_error={mt5.last_error()}"
    rc = int(getattr(r, "retcode", -1))
    ok_code = int(getattr(mt5, "TRADE_RETCODE_DONE", 10009))
    if rc != ok_code:
        return False, f"{getattr(r, 'comment', rc)} (retcode={rc})"
    return True, ""


@dataclass
class PortfolioRiskLimits:
    """Limit simultaneous magic-scoped positions per correlation cluster (base symbols)."""

    max_per_cluster: int = 1
    clusters: tuple[frozenset[str], ...] = (
        frozenset({"EURUSD", "GBPUSD", "EURGBP", "AUDUSD", "NZDUSD"}),
        frozenset({"USDJPY", "EURJPY", "GBPJPY", "CADJPY"}),
    )

    def cluster_for(self, symbol: str) -> frozenset[str] | None:
        b = base_symbol(symbol)
        for c in self.clusters:
            if b in c:
                return c
        return None

    def magic_positions_in_cluster(self, symbol: str, magic: int) -> int:
        c = self.cluster_for(symbol)
        if c is None:
            return 0
        try:
            positions = mt5.positions_get()
        except TypeError:
            positions = mt5.positions_get()
        if not positions:
            return 0
        n = 0
        for p in positions:
            if int(getattr(p, "magic", -1)) != int(magic):
                continue
            if base_symbol(getattr(p, "symbol", "")) in c:
                n += 1
        return n

    def allows_new_on_symbol(self, symbol: str, magic: int) -> tuple[bool, str]:
        if self.max_per_cluster <= 0:
            return True, ""
        c = self.cluster_for(symbol)
        if c is None:
            return True, ""
        n = self.magic_positions_in_cluster(symbol, magic)
        if n >= self.max_per_cluster:
            return False, f"cluster_cap {c} has {n}>={self.max_per_cluster}"
        return True, ""


@dataclass
class DailyLossGuard:
    """Block new entries if equity vs UTC-day anchor drops beyond max_daily_loss_pct."""

    max_daily_loss_pct: float = 0.0
    _anchor_equity: float | None = field(default=None, repr=False)
    _anchor_yday: int | None = field(default=None, repr=False)

    def _roll_anchor(self) -> None:
        yday = datetime.now(timezone.utc).timetuple().tm_yday
        if self._anchor_yday != yday:
            ai = mt5.account_info()
            if ai is not None:
                self._anchor_equity = float(getattr(ai, "equity", 0) or 0)
            self._anchor_yday = yday

    def allows_new_trade(self) -> tuple[bool, str]:
        if self.max_daily_loss_pct <= 0:
            return True, ""
        self._roll_anchor()
        ai = mt5.account_info()
        if ai is None or not self._anchor_equity or self._anchor_equity <= 0:
            return True, ""
        eq = float(getattr(ai, "equity", 0) or 0)
        dd_pct = (eq - self._anchor_equity) / self._anchor_equity * 100.0
        if dd_pct <= -abs(self.max_daily_loss_pct):
            return False, f"daily_dd {dd_pct:.2f}% vs anchor"
        return True, ""
