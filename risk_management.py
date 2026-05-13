"""
Risk management utilities for position sizing, correlation checks, and daily limits.
"""

from __future__ import annotations

import pandas as pd
import MetaTrader5 as mt5
from datetime import datetime, timezone
from dataclasses import dataclass, field
# from scanner import get_symbol_group, symbol_matches_list
from scanner import get_symbol_group, symbol_matches_list, _base_symbol as base_symbol
from config import VOLATILITY_ADJUSTMENT_FACTOR, WIN_STREAK_MULTIPLIER, LOSS_STREAK_DIVIDER

def adaptive_position_size(base_volume: float, volatility_ratio: float, 
                        consecutive_wins: int, consecutive_losses: int) -> float:
    """
    Adaptive position sizing based on volatility and recent performance.
    """
    adjusted_volume = base_volume
    
    # Volatility adjustment
    if volatility_ratio > 1.5:  # High volatility
        adjusted_volume *= VOLATILITY_ADJUSTMENT_FACTOR
    elif volatility_ratio < 0.7:  # Low volatility
        adjusted_volume *= 1.2
    
    # Performance adjustment
    if consecutive_wins >= 3:
        adjusted_volume *= min(WIN_STREAK_MULTIPLIER, 1.5)  # Cap at 1.5x
    elif consecutive_losses >= 2:
        adjusted_volume *= LOSS_STREAK_DIVIDER
    
    return max(adjusted_volume, 0.01)  # Minimum volume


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


def normalize_lot_to_constraints(volume: float, info) -> float:
    vmin = float(getattr(info, "volume_min", 0.01) or 0.01)
    vmax = float(getattr(info, "volume_max", 100.0) or 100.0)
    vstep = float(getattr(info, "volume_step", 0.01) or 0.01)
    if volume <= 0:
        return 0.0
    if vstep > 0:
        volume = round(volume / vstep) * vstep  # Use round instead of math.floor for better precision
    return max(vmin, min(vmax, volume))


def recalc_tp_from_sl(entry_price: float, sl_price: float, direction: str, rr: float, symbol: str) -> float | None:
    """
    Recalculate take profit price from new stop loss to maintain risk-reward ratio.
    """
    try:
        risk = abs(entry_price - sl_price)
        if direction.lower() == "buy":
            tp = entry_price + (risk * rr)
        else:
            tp = entry_price - (risk * rr)
        
        # Round to symbol digits
        info = mt5.symbol_info(symbol)
        if info:
            digits = int(getattr(info, "digits", 5))
            tp = round(tp, digits)
        
        return tp
    except Exception:
        return None
    info = mt5.symbol_info(symbol)
    ai = mt5.account_info()
    if info is None or ai is None:
        print(f"[{symbol}] ❌ volume_for_account_risk: missing symbol or account info")
        return None
    tick_size = float(getattr(info, "trade_tick_size", 0) or 0)
    tick_value = float(getattr(info, "trade_tick_value", 0) or 0)
    if tick_size <= 0 or tick_value <= 0:
        print(f"[{symbol}] ❌ volume_for_account_risk: invalid tick_size/tick_value")
        return None
    risk_dist = abs(float(entry_price) - float(sl_price))
    ticks = risk_dist / tick_size
    loss_per_lot = ticks * tick_value
    if loss_per_lot <= 0:
        return None
    equity = float(getattr(ai, "equity", 0) or getattr(ai, "balance", 0) or 0)
    if equity <= 0:
        return None
    risk_money = equity * (float(risk_pct) / 100.0)
    vol = risk_money / loss_per_lot
    vol = normalize_lot_to_constraints(vol, info)
    vmin = float(getattr(info, "volume_min", 0.01) or 0.01)
    if vol + 1e-12 < vmin:
        print(f"[{symbol}] ❌ volume_for_account_risk: below volume_min after rounding ({vol})")
        return None
    return vol


def sl_tp_fib_extreme(
    entry: float,
    direction: str,
    symbol: str,
    setup,  # FibPullbackSetup
    rr: float,
    buffer_points: int,
) -> tuple[float | None, float | None]:
    """SL just beyond 100% retracement (swing origin); TP at rr * risk."""
    info = mt5.symbol_info(symbol)
    if info is None:
        return None, None
    point = float(getattr(info, "point", 0.0) or 0.0)
    digits = int(getattr(info, "digits", 5))
    if point <= 0:
        return None, None
    buf = max(1, int(buffer_points)) * point
    direction = str(direction).lower()
    if direction == "buy":
        sl = float(setup.swing_low) - buf
        risk = float(entry) - sl
        if risk <= 0:
            return None, None
        tp = float(entry) + abs(risk) * float(rr)
    else:
        sl = float(setup.swing_high) + buf
        risk = sl - float(entry)
        if risk <= 0:
            return None, None
        tp = float(entry) - abs(risk) * float(rr)
    return round(sl, digits), round(tp, digits)


def clamp_sl_tp_to_stops_level(
    symbol: str,
    direction: str,
    entry: float,
    sl: float,
    tp: float,
    rr: float,
) -> tuple[float, float] | None:
    """
    Enforce SYMBOL_TRADE_STOPS_LEVEL / TRADE_FREEZE_LEVEL minimum distance from entry.
    Widens SL if needed, then recomputes TP at `rr` from the adjusted risk.
    """
    info = mt5.symbol_info(symbol)
    if info is None:
        return None
    point = float(getattr(info, "point", 0) or 0)
    digits = int(getattr(info, "digits", 5))
    if point <= 0:
        return round(float(sl), digits), round(float(tp), digits)
    stops = int(getattr(info, "trade_stops_level", 0) or 0)
    freeze = int(getattr(info, "trade_freeze_level", 0) or 0)
    min_dist = max(stops, freeze, 0) * point
    direction = str(direction).lower()
    entry = float(entry)
    sl = float(sl)
    tp = float(tp)
    rr = float(rr)

    if min_dist <= 0:
        return round(sl, digits), round(tp, digits)

    if direction == "buy":
        if entry - sl < min_dist:
            sl = entry - min_dist
        risk = entry - sl
        if risk <= 0:
            return None
        tp = entry + risk * rr
        if tp - entry < min_dist:
            tp = entry + min_dist
    else:
        if sl - entry < min_dist:
            sl = entry + min_dist
        risk = sl - entry
        if risk <= 0:
            return None
        tp = entry - risk * rr
        if entry - tp < min_dist:
            tp = entry - min_dist
    return round(sl, digits), round(tp, digits)


def validate_sl_tp_levels(symbol: str,
                           direction: str,
                           entry: float,
                           sl: float,
                           tp: float,
                           rr_expected: float = 3.0,
                           max_sl_pips: float = 30.0,
                           rr_tolerance: float = 0.15) -> tuple[bool, str]:
    """
    Validate SL/TP are coherent:
    - correct ordering vs direction (buy: sl < entry < tp, sell: tp < entry < sl)
    - risk > 0 and reward > 0
    - SL width <= max_sl_pips
    - TP distance ~= rr_expected * risk (tolerant to rounding)
    """
    try:
        if rr_expected is None or float(rr_expected) <= 0:
            return False, f"Invalid rr_expected={rr_expected}"
    except Exception:
        return False, f"Invalid rr_expected type: {type(rr_expected)}"

    if sl is None or tp is None:
        return False, "sl/tp is None"

    try:
        entry = float(entry)
        sl = float(sl)
        tp = float(tp)
    except Exception:
        return False, "entry/sl/tp not numeric"

    if any(pd.isna(x) for x in (entry, sl, tp)):
        return False, "entry/sl/tp contains NaN"

    direction = str(direction).lower()
    pip = get_pip_size(symbol)
    if pip is None or pip <= 0:
        return False, "pip size invalid"

    if direction == "buy":
        if not (sl < entry < tp):
            return False, f"buy ordering violated (sl={sl}, entry={entry}, tp={tp})"
        risk = entry - sl
        reward = tp - entry
    elif direction == "sell":
        if not (tp < entry < sl):
            return False, f"sell ordering violated (tp={tp}, entry={entry}, sl={sl})"
        risk = sl - entry
        reward = entry - tp
    else:
        return False, f"unknown direction={direction}"

    if risk <= 0 or reward <= 0:
        return False, f"non-positive risk/reward (risk={risk}, reward={reward})"

    sl_pips = abs(entry - sl) / pip
    if sl_pips > float(max_sl_pips) + 1e-9:
        return False, f"sl too wide: {sl_pips:.2f} pips > max_sl_pips={max_sl_pips}"

    rr_realized = reward / risk
    if rr_realized <= 0:
        return False, "rr_realized <= 0"

    # If rr_expected >= 1, also ensure TP isn't "inside" SL (your 'sl wider than tp' concern)
    if float(rr_expected) >= 1.0 and rr_realized < 1.0 - 1e-6:
        return False, f"RR implies TP too close (rr_realized={rr_realized:.3f} < 1.0)"

    if rr_expected and rr_realized:
        rel_err = abs(rr_realized - float(rr_expected)) / float(rr_expected)
        if rel_err > float(rr_tolerance):
            return False, f"RR mismatch: realized={rr_realized:.3f}, expected={rr_expected:.3f}, rel_err={rel_err:.3f}"

    return True, f"ok (rr_realized={rr_realized:.3f}, sl_pips={sl_pips:.2f})"


def get_pip_size(info_or_symbol):
    """
    Return the pip/point size (price unit) for the symbol.
    Accepts either a mt5.SymbolInfo object or a symbol string.
    """
    info = None
    if isinstance(info_or_symbol, str):
        info = mt5.symbol_info(info_or_symbol)
    else:
        info = info_or_symbol

    if info is not None and getattr(info, "point", None):
        return float(info.point)

    # fallback heuristics:
    sym = ""
    try:
        sym = info.name if info else (info_or_symbol or "")
    except Exception:
        sym = info_or_symbol or ""
    sym = str(sym).upper()
    if "JPY" in sym:
        return 0.01
    if sym.startswith(("XAU", "XAG")):
        return 0.01
    # default forex (4-decimal) fallback
    return 0.0001


def recalc_tp_from_sl(entry_price: float, sl_price: float, direction: str, rr: float, symbol: str):
    """
    Recalculate TP if SL is changed (preserve RR).
    Returns new_tp or None on error.
    """
    info = mt5.symbol_info(symbol)
    if not info:
        return None
    point = float(getattr(info, "point", 0.00001))
    digits = int(getattr(info, "digits", 5))

    if direction.lower() == "buy":
        risk = entry_price - sl_price
        tp = entry_price + abs(risk) * rr
    else:
        risk = sl_price - entry_price
        tp = entry_price - abs(risk) * rr
    return round(tp, digits)