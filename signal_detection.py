"""
Signal detection logic for fib pullback and SMC confluence strategies.
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from datetime import datetime
from scanner import get_symbol_group, symbol_matches_list, is_weekday, is_weekend


class _TradingProxy:
    """Lazy accessor to avoid circular import at module load."""

    def __getattr__(self, name):
        import trading as _tr
        return getattr(_tr, name)


tr = _TradingProxy()


# Configuration constants (move to config later)
PULLBACK_LOOKBACK = 30
PULLBACK_FIB_LOW = 0.5
PULLBACK_FIB_HIGH = 0.618
FIB_SWING_TIMEFRAME = "M5"
FIB_SWING_LOOKBACK = None
FIB_FRACTAL_LEFT = 3  # MORE CONSERVATIVE: was 2
FIB_FRACTAL_RIGHT = 3  # MORE CONSERVATIVE: was 2
FIB_MIN_IMPULSE_ATR_MULT = 1.0  # HIGHER: require stronger impulse (was 0.75)
FIB_ENGINE_ADX_MIN = 18.0  # HIGHER: require stronger trend (was 14.0)
FIB_M15_SMA_PERIOD = 20
FIB_REQUIRE_M15_BIAS = True
FIB_REQUIRE_CLOSED_BAR_IN_ZONE = True
FIB_MOMENTUM_ON_CLOSED_BARS_ONLY = True
FIB_SL_BUFFER_POINTS = 5  # MORE BUFFER: was 3
FIB_ADX_REGIME_BOUNDARY = 22.0  # HIGHER: was 20.0
FIB_RANGE_MARKET_EXTRA_IMPULSE = 1.25  # HIGHER: was 1.12
RISK_REWARD = 3
ACCOUNT_RISK_PCT = 1.0
ORDER_MAGIC = 234000


@dataclass(frozen=True)
class FibPullbackSetup:
    """M5 swing context: trend from last opposite pivots and 50%–61.8% retracement band."""
    direction: str  # 'buy' | 'sell'
    swing_high: float
    swing_low: float
    zone_lo: float
    zone_hi: float


def _collect_fractal_pivots(
    window: pd.DataFrame,
    left: int = FIB_FRACTAL_LEFT,
    right: int = FIB_FRACTAL_RIGHT,
) -> list[tuple[int, str, float]]:
    """Fractal pivots: central bar must be extreme vs `left` bars left and `right` bars right (stricter pivots)."""
    if window is None or len(window) < left + right + 1:
        return []
    highs = window["high"].values
    lows = window["low"].values
    n = len(window)
    out: list[tuple[int, str, float]] = []
    for i in range(left, n - right):
        h = highs[i]
        if all(h > highs[i - j] for j in range(1, left + 1)) and all(h > highs[i + j] for j in range(1, right + 1)):
            out.append((i, "H", float(h)))
        lo = lows[i]
        if all(lo < lows[i - j] for j in range(1, left + 1)) and all(lo < lows[i + j] for j in range(1, right + 1)):
            out.append((i, "L", float(lo)))
    out.sort(key=lambda x: (x[0], x[1]))
    return out


def _last_opposite_pivot_pair(pivots: list[tuple[int, str, float]]):
    if len(pivots) < 2:
        return None
    p2 = pivots[-1]
    for k in range(len(pivots) - 2, -1, -1):
        if pivots[k][1] != p2[1]:
            return pivots[k], p2
    return None


def fib_pullback_setup_from_df(
    df_m5: pd.DataFrame,
    lookback: int,
    log_symbol: str | None = None,
    min_impulse_mult: float | None = None,
) -> FibPullbackSetup | None:
    """
    Fractal pivots on M5 window: bullish if Low pivot then High (impulse up); bearish if High then Low.
    Retracement zone between PULLBACK_FIB_LOW and PULLBACK_FIB_HIGH along the impulse leg.
    Drops weak legs: impulse must clear ATR(14) * FIB_MIN_IMPULSE_ATR_MULT on the same window.
    """
    if df_m5 is None or len(df_m5) < int(lookback) + 2:
        return None
    window = df_m5.tail(int(lookback))
    pivots = _collect_fractal_pivots(window, FIB_FRACTAL_LEFT, FIB_FRACTAL_RIGHT)
    pair = _last_opposite_pivot_pair(pivots)
    if pair is None:
        return None
    p1, p2 = pair
    fl = float(PULLBACK_FIB_LOW)
    fh = float(PULLBACK_FIB_HIGH)

    if p1[1] == "L" and p2[1] == "H":
        direction = "buy"
        swing_low, swing_high = p1[2], p2[2]
        if swing_high <= swing_low + 1e-15:
            return None
        r_leg = swing_high - swing_low
        z_lo = swing_high - fh * r_leg
        z_hi = swing_high - fl * r_leg
    elif p1[1] == "H" and p2[1] == "L":
        direction = "sell"
        swing_high, swing_low = p1[2], p2[2]
        if swing_high <= swing_low + 1e-15:
            return None
        r_leg = swing_high - swing_low
        z_lo = swing_low + fl * r_leg
        z_hi = swing_low + fh * r_leg
    else:
        return None

    atr_m5 = tr.get_atr(window, period=14)
    if atr_m5 is None or atr_m5 <= 0 or np.isnan(atr_m5):
        return None
    mult = float(min_impulse_mult) if min_impulse_mult is not None else float(FIB_MIN_IMPULSE_ATR_MULT)
    if r_leg < mult * float(atr_m5):
        if log_symbol:
            print(
                f"[{log_symbol}] ❌ Fib: impulse leg {r_leg:.5f} < "
                f"{mult}×ATR14 ({float(atr_m5):.5f})"
            )
        return None

    zone_lo = min(z_lo, z_hi)
    zone_hi = max(z_lo, z_hi)
    return FibPullbackSetup(
        direction=direction,
        swing_high=float(swing_high),
        swing_low=float(swing_low),
        zone_lo=float(zone_lo),
        zone_hi=float(zone_hi),
    )


def pullback_momentum_rules_strict(
    df_entry: pd.DataFrame,
    direction: str,
    symbol: str,
    closed_bars_only: bool = False,
) -> bool:
    """
    Last N candles (per MOMENTUM_RULES asset group): body/range ≥ threshold, closes with trend.
    If closed_bars_only, uses the last N completed bars (excludes the current forming candle).
    """
    group = get_symbol_group(symbol)
    req_n, min_ratio = tr.MOMENTUM_RULES.get(group, (1, 0.35))
    need = req_n + 3 if closed_bars_only else req_n + 1
    if df_entry is None or len(df_entry) < need:
        return False
    direction = str(direction).lower()
    if closed_bars_only:
        last = df_entry.iloc[-(req_n + 1):-1]
    else:
        last = df_entry.iloc[-req_n:]
    for _, row in last.iterrows():
        body = abs(float(row["close"]) - float(row["open"]))
        rng = float(row["high"]) - float(row["low"])
        if rng <= 0:
            return False
        br = body / rng
        if direction == "buy":
            if not (float(row["close"]) > float(row["open"]) and br >= min_ratio):
                return False
        else:
            if not (float(row["close"]) < float(row["open"]) and br >= min_ratio):
                return False
    return True


def fib_regime_impulse_multiplier(adx_val: float | None) -> float:
    """Range regime (low ADX) → require a wider impulse vs ATR to cut chop."""
    if adx_val is None or (isinstance(adx_val, float) and np.isnan(adx_val)):
        return 1.0
    if float(adx_val) < float(FIB_ADX_REGIME_BOUNDARY):
        return float(FIB_RANGE_MARKET_EXTRA_IMPULSE)
    return 1.0


def fib_m15_bias_from_df(
    df_m15: pd.DataFrame | None,
    direction: str,
    log_symbol: str | None = None,
    quiet: bool = False,
) -> bool:
    """Higher timeframe filter: last completed M15 close vs SMA(FIB_M15_SMA_PERIOD)."""
    if not FIB_REQUIRE_M15_BIAS:
        return True
    per = max(5, int(FIB_M15_SMA_PERIOD))
    if df_m15 is None or len(df_m15) < per + 3:
        if not quiet and log_symbol:
            print(f"[{log_symbol}] ❌ Fib filter: insufficient M15 for HTF bias")
        return False
    close = df_m15["close"].astype(float)
    sma = close.rolling(per).mean()
    c_cls = float(close.iloc[-2])
    s_cls = float(sma.iloc[-2])
    if np.isnan(s_cls):
        return False
    direction = str(direction).lower()
    ok = (c_cls > s_cls) if direction == "buy" else (c_cls < s_cls)
    if not ok and not quiet and log_symbol:
        print(
            f"[{log_symbol}] ❌ Fib filter: M15 closed vs SMA{per} does not align with {direction}"
        )
    return ok


def evaluate_fib_pullback_historical(
    symbol: str,
    df_entry: pd.DataFrame,
    entry_tf_name: str,
    df_m5: pd.DataFrame,
    df_m15: pd.DataFrame | None,
    df_swing: pd.DataFrame,
    swing_lookback: int,
    *,
    backtest_mode: bool = False,
    quiet: bool = False,
    skip_volatility: bool = False,
    include_volume: bool = True,
) -> dict | None:
    """
    Single source of truth for fib signals: used live and in walk-forward backtest.
    ADX on M5; fractals + ATR impulse on `df_swing` (M5 or M15 per FIB_SWING_TIMEFRAME).
    """
    def _log(msg: str) -> None:
        if not quiet:
            print(msg)

    if df_entry is None or df_entry.empty:
        _log(f"[{symbol}] ❌ Fib engine: empty entry dataframe")
        return None

    if not skip_volatility and not tr.volatility_ok(symbol, df_entry):
        _log(f"[{symbol}] ❌ Fib engine: volatility filter failed")
        return None

    if df_m5 is None or len(df_m5) < int(PULLBACK_LOOKBACK) + 5:
        _log(f"[{symbol}] ❌ Fib engine: insufficient M5 history")
        return None

    if df_swing is None or len(df_swing) < int(swing_lookback) + 5:
        _log(f"[{symbol}] ❌ Fib engine: insufficient swing TF history")
        return None

    adx_val: float | None = None
    adx_tuple = tr.compute_adx(df_m5, period=14)
    if adx_tuple[0] is not None and not (isinstance(adx_tuple[0], float) and np.isnan(adx_tuple[0])):
        adx_val = float(adx_tuple[0])

    if float(FIB_ENGINE_ADX_MIN) > 0:
        if adx_val is None:
            _log(f"[{symbol}] ❌ Fib filter: ADX unavailable")
            return None
        if adx_val < float(FIB_ENGINE_ADX_MIN):
            _log(f"[{symbol}] ❌ Fib filter: ADX {adx_val:.1f} < min {float(FIB_ENGINE_ADX_MIN):.1f}")
            return None

    regime_m = fib_regime_impulse_multiplier(adx_val)
    min_imp = float(FIB_MIN_IMPULSE_ATR_MULT) * regime_m

    setup = fib_pullback_setup_from_df(
        df_swing,
        int(swing_lookback),
        log_symbol=None if quiet else symbol,
        min_impulse_mult=min_imp,
    )
    if setup is None:
        _log(f"[{symbol}] ❌ Fib engine: no setup (pivots / pair / impulse vs ATR)")
        return None

    direction = setup.direction
    _log(
        f"[{symbol}] Fib swing → {'Bullish (low then high)' if direction == 'buy' else 'Bearish (high then low)'} | "
        f"Hi={setup.swing_high:.5f} Lo={setup.swing_low:.5f} | zone=[{setup.zone_lo:.5f}, {setup.zone_hi:.5f}]"
    )

    if not fib_m15_bias_from_df(
        df_m15,
        direction,
        log_symbol=None if quiet else symbol,
        quiet=quiet,
    ):
        return None

    if FIB_REQUIRE_CLOSED_BAR_IN_ZONE:
        if len(df_entry) < 3:
            _log(f"[{symbol}] ❌ Fib filter: need ≥3 entry bars for closed-bar zone check")
            return None
        prev_close = float(df_entry["close"].iloc[-2])
        if not (setup.zone_lo <= prev_close <= setup.zone_hi):
            _log(
                f"[{symbol}] ❌ Fib filter: last closed {entry_tf_name} close {prev_close:.5f} "
                f"not in zone [{setup.zone_lo:.5f}, {setup.zone_hi:.5f}]"
            )
            return None

    if backtest_mode:
        current_price = float(df_entry["close"].iloc[-1])
    else:
        tick = tr.mt5.symbol_info_tick(symbol)
        if not tick:
            _log(f"[{symbol}] ❌ Fib engine: no tick")
            return None
        current_price = float(tick.ask if direction == "buy" else tick.bid)

    if not (setup.zone_lo <= current_price <= setup.zone_hi):
        _log(f"[{symbol}] ❌ Fib engine: price {current_price:.5f} outside retracement zone")
        return None

    if not pullback_momentum_rules_strict(
        df_entry,
        direction,
        symbol,
        closed_bars_only=FIB_MOMENTUM_ON_CLOSED_BARS_ONLY,
    ):
        _log(f"[{symbol}] ❌ Fib engine: MOMENTUM_RULES failed on {entry_tf_name}")
        return None

    entry = float(current_price)
    sl, tp = tr.sl_tp_fib_extreme(entry, direction, symbol, setup, RISK_REWARD, FIB_SL_BUFFER_POINTS)
    if sl is None or tp is None:
        _log(f"[{symbol}] ❌ Fib engine: SL/TP invalid (check swing vs entry)")
        return None

    clamped = tr.clamp_sl_tp_to_stops_level(symbol, direction, entry, sl, tp, RISK_REWARD)
    if clamped is None:
        _log(f"[{symbol}] ❌ Fib engine: broker stops/freeze clamp failed")
        return None
    sl, tp = clamped

    is_valid, reason = tr.validate_sl_tp_levels(
        symbol=symbol,
        direction=direction,
        entry=entry,
        sl=sl,
        tp=tp,
        rr_expected=RISK_REWARD,
        max_sl_pips=800.0,
        rr_tolerance=0.45,
    )
    if not is_valid:
        _log(f"[{symbol}] ❌ Fib engine: validate_sl_tp_levels → {reason}")
        return None

    vol: float | None = None
    if include_volume:
        vol = tr.volume_for_account_risk(symbol, entry, sl, ACCOUNT_RISK_PCT)
        if vol is None:
            return None
    else:
        vol = 0.0

    bar_ts = df_entry.index[-1]
    intent_id = tr.make_fib_intent_id(symbol, direction, entry_tf_name, bar_ts)

    if not quiet:
        print(
            f"[{symbol}] 🎉 Fib engine → {direction.upper()} entry={entry:.5f} SL={sl:.5f} TP={tp:.5f} "
            f"lot={vol if include_volume else 'n/a'}"
        )
    return {
        "symbol": symbol,
        "direction": direction.lower(),
        "entry": round(entry, 5),
        "sl": round(sl, 5),
        "tp": round(tp, 5),
        "volume": vol,
        "time": bar_ts,
        "entry_tf": entry_tf_name,
        "entry_source": "fib_pullback_engine",
        "intent_id": intent_id,
    }


# SMC functions (extracted from trading.py)

def is_bos(df, lookback=50) -> str | None:
    if len(df) < lookback + 3:
        return None  # Not enough data
    highs = df['high'].values
    lows = df['low'].values

    swing_high = None
    for i in range(-lookback, -3):
        if highs[i] > highs[i - 1] and highs[i] > highs[i + 1]:
            swing_high = highs[i]
            break

    swing_low = None
    for i in range(-lookback, -3):
        if lows[i] < lows[i - 1] and lows[i] < lows[i + 1]:
            swing_low = lows[i]
            break

    latest_high = highs[-1]
    latest_low = lows[-1]

    if swing_high is not None and latest_high > swing_high:
        return "buy"
    if swing_low is not None and latest_low < swing_low:
        return "sell"
    return None


def detect_mss(df, swing_lookback=30):
    highs = df['high'].values
    lows = df['low'].values
    current_idx = len(df) - 1

    if current_idx < swing_lookback + 3:
        return None

    # --- Bullish MSS ---
    swing_high = None
    for i in range(current_idx - swing_lookback, current_idx - 2):
        if highs[i] > highs[i - 1] and highs[i] > highs[i + 1]:
            swing_high = highs[i]
            break
    if swing_high is not None and highs[current_idx] > swing_high:
        return "buy"

    # --- Bearish MSS ---
    swing_low = None
    for i in range(current_idx - swing_lookback, current_idx - 2):
        if lows[i] < lows[i - 1] and lows[i] < lows[i + 1]:
            swing_low = lows[i]
            break
    if swing_low is not None and lows[current_idx] < swing_low:
        return "sell"

    return None


def find_fvgs(df, lookback=50, use_body=False, check_fill=False):
    """
    Return list of FVG dicts {'type','entry','gap','index'} from the last `lookback` candles.
    `index` uses the original df timestamps.
    """
    fvgs = []
    if len(df) < 3:
        return fvgs

    # use tail to keep consistent indexing
    data = df.tail(lookback).copy()

    for i in range(len(data) - 2):
        c1 = data.iloc[i]
        c2 = data.iloc[i+1]
        c3 = data.iloc[i+2]

        if use_body:
            c1_high = max(c1.open, c1.close); c1_low = min(c1.open, c1.close)
            c3_high = max(c3.open, c3.close); c3_low = min(c3.open, c3.close)
        else:
            c1_high, c1_low = c1.high, c1.low
            c3_high, c3_low = c3.high, c3.low

        # bullish gap
        if c1_high < c3_low:
            entry = float(c3_low)
            filled = False
            if check_fill and i+3 < len(data):
                filled = (data['low'].iloc[i+3:] <= c1_high).any()
            if not filled:
                fvgs.append({"type":"buy", "entry": entry, "gap": (float(c1_high), float(c3_low)), "index": data.index[i+2]})

        # bearish gap
        if c1_low > c3_high:
            entry = float(c3_high)
            filled = False
            if check_fill and i+3 < len(data):
                filled = (data['high'].iloc[i+3:] >= c1_low).any()
            if not filled:
                fvgs.append({"type":"sell", "entry": entry, "gap": (float(c3_high), float(c1_low)), "index": data.index[i+2]})

    return fvgs


def get_best_fvg(symbol, df, direction, use_body=False, min_gap_size=1, max_age_bars=20):
    """
    Return the freshest (closest and recent) unfilled FVG for direction.
    - symbol: string, required so we can use mt5.symbol_info(symbol)
    - df: pandas.DataFrame of the timeframe where we search FVGs
    - direction: 'buy' or 'sell'
    """
    info = tr.mt5.symbol_info(symbol)
    if not info:
        print(f"[{symbol}] ❌ No symbol info for FVG sizing")
        return None
    pip_value = getattr(info, "point", None)
    if not pip_value or pip_value == 0:
        print(f"[{symbol}] ⚠️ Invalid pip value for FVG sizing: {pip_value}")
        return None

    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        print(f"[{symbol}] ❌ get_best_fvg: invalid df passed (type={type(df)})")
        return None

    fvgs = find_fvgs(df, lookback=max(100, max_age_bars + 10), use_body=use_body, check_fill=True)
    if not fvgs:
        return None

    current_price = float(df['close'].iloc[-1])
    now_idx = df.index[-1]

    candidates = []
    for fvg in fvgs:
        if fvg["type"] != direction:
            continue

        # age in bars (fallback to position diff)
        age_bars = None
        if hasattr(df.index, 'freq') and df.index.freq:
            try:
                age_bars = int((now_idx - fvg["index"]) / pd.to_timedelta(df.index.freq))
            except Exception:
                age_bars = None
        if age_bars is None:
            try:
                age_bars = len(df) - list(df.index).index(fvg["index"])
            except ValueError:
                age_bars = 9999

        if age_bars > max_age_bars:
            continue

        gap_top, gap_bottom = fvg["gap"]
        gap_size = abs(gap_top - gap_bottom) / pip_value
        if gap_size < min_gap_size:
            continue

        f = fvg.copy()
        f.update({
            "gap_size": round(gap_size, 2),
            "distance": abs(current_price - fvg["entry"]),
            "age": age_bars
        })
        candidates.append(f)

    if not candidates:
        return None

    candidates.sort(key=lambda x: (x["age"], x["distance"]))
    chosen = candidates[0]
    print(f"[{symbol}] Best FVG chosen: entry={chosen['entry']} gap_size={chosen['gap_size']} pips distance={chosen['distance']:.5f} age={chosen['age']}")
    return chosen


@dataclass
class OrderBlock:
    direction: str   # 'buy' or 'sell'
    high: float
    low: float
    idx: pd.Timestamp  # index of the base candle


def detect_order_block(symbol, df: pd.DataFrame, direction: str, lookback: int = 30,
                       buffer_pips: float = 0.0, min_body: float = 0.0,
                       check_mitigation: bool = True, mitigation_fn: callable | None = None) -> OrderBlock | None:
    """
    Detect freshest Order Block. First arg MUST be `symbol` (string).
    buffer_pips is in pips (not price units) and will be converted via info.point.
    Returns an OrderBlock dataclass or None.
    """
    try:
        direction = (str(direction) or "").lower()
    except Exception:
        direction = ""

    info = tr.mt5.symbol_info(symbol)
    if not info:
        print(f"[{symbol}] ❌ No symbol info for OB detection")
        return None

    point = getattr(info, "point", None)
    if not point or point == 0:
        print(f"[{symbol}] ⚠️ Invalid symbol point for OB detection: {point}")
        return None

    # convert buffer pips -> price units
    buffer_price = float(buffer_pips) * float(point)

    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        print(f"[{symbol}] ❌ detect_order_block: invalid df passed")
        return None

    # Extract numpy arrays for speed and safety
    o = df['open'].values
    h = df['high'].values
    l = df['low'].values
    c = df['close'].values
    n = len(df)

    # walk from newest-2 back to newer-2-lookback
    for idx in range(n - 2, max(-1, n - 2 - lookback), -1):
        base = idx - 1
        if base < 0:
            break

        body_size = abs(c[base] - o[base])
        if body_size < min_body:
            continue

        if direction == 'buy':
            # base should be bearish, impulse bullish that creates BOS above base high (+ buffer)
            primary_ok = (c[base] < o[base] and       # bearish base candle
                          c[idx]  > o[idx] and        # bullish impulse candle
                          c[idx]  > h[base] + buffer_price)  # BOS above base high
            # mitigation default: later lows below base low (structure already taken)
            default_mit = np.any(l[idx + 1:] <= l[base]) if (idx + 1) < n else False
        elif direction == 'sell':
            primary_ok = (c[base] > o[base] and
                          c[idx]  < o[idx] and
                          c[idx]  < l[base] - buffer_price)
            default_mit = np.any(h[idx + 1:] >= h[base]) if (idx + 1) < n else False
        else:
            # unknown direction -> skip
            continue

        if not primary_ok:
            continue

        mitigated = (mitigation_fn(df, base) if mitigation_fn else default_mit)
        if check_mitigation and mitigated:
            print(f"[{symbol}] OB at {df.index[base]} mitigated (default_mit={default_mit})")
            continue

        # return OB with price values and index timestamp
        return OrderBlock(direction, float(h[base]), float(l[base]), df.index[base])

    return None


def detect_liquidity_grab(df: pd.DataFrame, direction: str) -> bool:
    """
    Liquidity grab detection - requires real market data.
    """
    return False


def _detect_signal_fib_pullback_engine(symbol: str, session_token=None, backtest_mode=False):
    """
    Main signal detection entry point. Calls fib pullback engine.
    """
    from scanner import get_entry_df
    from data_fetching import fetch_candles_verbose

    return evaluate_fib_pullback_historical(
        symbol,
        *get_entry_df(symbol, bars=200),
        fetch_candles_verbose(symbol, "M5", bars=350),
        fetch_candles_verbose(symbol, "M15", bars=400),
        fetch_candles_verbose(symbol, FIB_SWING_TIMEFRAME, bars=350),
        int(FIB_SWING_LOOKBACK) if FIB_SWING_LOOKBACK is not None else PULLBACK_LOOKBACK,
        backtest_mode=backtest_mode,
        quiet=False,
        skip_volatility=False,
        include_volume=True,
    )


def last_swing_high_low_from_df(df, lookback=PULLBACK_LOOKBACK):
    """Return (swing_high, swing_low) from a recent window of df (DataFrame indexed by time)."""
    if df is None or len(df) < 3:
        return None, None
    window = df.tail(lookback)
    return float(window['high'].max()), float(window['low'].min())


def fib_pullback_zone_from_swing(df_htf, bias):
    """
    Return (low, high) price tuple representing the fib zone between primary swing high/low.
    bias: 'buy' or 'sell' (string). Uses PULLBACK_FIB_LOW/HIGH constants.
    """
    swing_high, swing_low = last_swing_high_low_from_df(df_htf, lookback=PULLBACK_LOOKBACK)
    if swing_high is None or swing_low is None:
        return (float('nan'), float('nan'))

    # ensure numeric and order
    hi = float(swing_high)
    lo = float(swing_low)
    # For bullish bias we treat zone as retracement from hi->lo (price drops into zone)
    if str(bias).lower() == "buy":
        low_zone = lo + (hi - lo) * float(PULLBACK_FIB_LOW)
        high_zone = lo + (hi - lo) * float(PULLBACK_FIB_HIGH)
    else:
        # for sell bias the symmetric zone
        high_zone = hi - (hi - lo) * float(PULLBACK_FIB_LOW)
        low_zone = hi - (hi - lo) * float(PULLBACK_FIB_HIGH)
    # return (lower, higher) sorted
    return (min(low_zone, high_zone), max(low_zone, high_zone))


def in_pullback_zone(price, fib_zone, atr_mult=0.0, atr_val=None):
    """
    Return True if `price` sits inside fib_zone OR within atr_mult*atr_val of the edges.
    fib_zone: (low, high)
    If atr_val supplied use atr_mult to allow near-edge matches.
    """
    try:
        low, high = float(fib_zone[0]), float(fib_zone[1])
    except Exception:
        return False
    if pd.isna(low) or pd.isna(high):
        return False
    # simple containment first
    if low <= price <= high:
        return True
    # allow near edges using atr if provided
    if atr_val is not None and atr_mult and atr_val > 0:
        if abs(price - low) <= atr_mult * atr_val or abs(price - high) <= atr_mult * atr_val:
            return True
    return False


def detect_mss(df, lookback=50) -> str | None:
    """
    Detect Market Structure Shift (MSS).
    Returns 'buy' for bullish MSS, 'sell' for bearish MSS, None if no MSS.
    """
    if df is None or len(df) < lookback + 3:
        return None
    
    try:
        # Simple MSS detection: look for swing high/low breaks
        highs = df['high'].values[-lookback:]
        lows = df['low'].values[-lookback:]
        
        # Check for bullish MSS (higher low breaking previous higher low)
        for i in range(2, len(highs)):
            if lows[i] > lows[i-1] and lows[i] > lows[i-2]:
                # Check if this breaks a previous swing low
                for j in range(i-2, -1, -1):
                    if lows[j] < lows[i]:
                        return "buy"
                        break
        
        # Check for bearish MSS (lower high breaking previous lower high)
        for i in range(2, len(highs)):
            if highs[i] < highs[i-1] and highs[i] < highs[i-2]:
                # Check if this breaks a previous swing high
                for j in range(i-2, -1, -1):
                    if highs[j] > highs[i]:
                        return "sell"
                        break
                        
    except Exception:
        pass
    
    return None
    candle = df.iloc[-2]   # sweep candle
    confirm = df.iloc[-1]
    if direction == "buy":
        prior_lows = df['low'].iloc[-lookback:-2]
        swept = (prior_lows.size > 0) and (candle.low < prior_lows.min())
        rejected = (confirm.close > confirm.open) and (confirm.close > candle.open)
        lower_wick = min(candle.open, candle.close) - candle.low
        wick_ok = lower_wick > (0.5 * (candle.high - candle.low))
        if swept and rejected and wick_ok:
            return {"price": float(candle.low)}
    else:  # sell
        prior_highs = df['high'].iloc[-lookback:-2]
        swept = (prior_highs.size > 0) and (candle.high > prior_highs.max())
        rejected = (confirm.close < confirm.open) and (confirm.close < candle.open)
        upper_wick = candle.high - max(candle.open, candle.close)
        wick_ok = upper_wick > (0.5 * (candle.high - candle.low))
        if swept and rejected and wick_ok:
            return {"price": float(candle.high)}
    return None


def pullback_with_confluence(symbol, df_htf, df_mtf, bias, price, atr_mult=0.4):
    """
    Multi-logic pullback confirmation:
      - Accepts df_htf/df_mtf that may be DataFrames or fetch_candles_verbose dicts.
      - ATR must be valid. Accept if ANY of:
          - price inside fib zone (in_fib)
          - has order block (has_ob)
          - has FVG (has_fvg)
          - liquidity swept (liquidity_swept)
          - price near fib edges (near_fib_edge)
    Returns dict with confirmations or None.
    """
    # --- normalize inputs ---
    if not isinstance(symbol, str):
        print(f"[{symbol}] ❌ pullback_with_confluence: symbol must be a string")
        return None

    from data_fetching import _ensure_df
    if not isinstance(df_htf, pd.DataFrame):
        df_htf = _ensure_df(df_htf)
    if not isinstance(df_mtf, pd.DataFrame):
        df_mtf = _ensure_df(df_mtf)

    if df_htf is None or not isinstance(df_htf, pd.DataFrame):
        print(f"[{symbol}] ❌ pullback_with_confluence: invalid HTF df")
        return None
    if df_mtf is None or not isinstance(df_mtf, pd.DataFrame):
        print(f"[{symbol}] ❌ pullback_with_confluence: invalid LTF df")
        return None

    direction = str(bias).lower()

    # --- 1. Fibonacci zone check ---
    try:
        fib_zone = fib_pullback_zone_from_swing(df_htf, bias)
    except Exception as e:
        print(f"[{symbol}] ⚠️ fib_pullback_zone_from_swing failed: {e}")
        fib_zone = (float('nan'), float('nan'))

    in_fib = False
    try:
        in_fib = in_pullback_zone(price, fib_zone, atr_mult)
    except Exception:
        in_fib = False

    # --- 2. Order Block check ---
    has_ob = detect_order_block(symbol, df_htf, direction)

    # --- 3. Fair Value Gap check ---
    has_fvg = get_best_fvg(symbol, df_mtf, direction)

    # --- 4. Liquidity sweep check ---
    liquidity_swept = detect_liquidity_grab(df_mtf, direction)

    # --- 5. ATR filter (mandatory) ---
    try:
        atr_val = tr.get_atr(df_htf)
    except Exception as e:
        print(f"[{symbol}] ⚠️ get_atr failed: {e} — using fallback atr")
        atr_val = abs(price) * 0.001 if price else 0.0001

    atr_ok = (atr_val is not None) and (not pd.isna(atr_val)) and (atr_val > 0)

    # proximity-to-fib: price within atr_mult * ATR of fib edges
    near_fib_edge = False
    try:
        near_fib_edge = ((abs(price - fib_zone[0]) <= atr_mult * atr_val) or
                         (abs(price - fib_zone[1]) <= atr_mult * atr_val))
    except Exception:
        near_fib_edge = False

    # final decision: ATR must be usable, and at least one of the confirms OR in_fib/near_fib_edge
    any_confluence = bool(has_ob) or bool(has_fvg) or bool(liquidity_swept)

    if not atr_ok:
        print(f"[{symbol}] Pullback ATR check failed → atr_val={atr_val}")
        print(f"[{symbol}] Pullback check → in_fib={in_fib}, has_ob={bool(has_ob)}, has_fvg={bool(has_fvg)}, "
              f"liq_swept={bool(liquidity_swept)}, atr_ok={atr_ok}, atr_val={atr_val}, fib_zone={fib_zone}, price={price}")
        return None

    if in_fib or any_confluence or near_fib_edge:
        return {
            "fib_zone": fib_zone,
            "ob": has_ob,
            "fvg": has_fvg,
            "liq_sweep": liquidity_swept,
            "atr_val": atr_val,
            "near_fib_edge": near_fib_edge
        }

    # else: log why it failed
    print(f"[{symbol}] Pullback check → in_fib={in_fib}, has_ob={bool(has_ob)}, has_fvg={bool(has_fvg)}, "
          f"liq_swept={bool(liquidity_swept)}, near_fib_edge={near_fib_edge}, atr_ok={atr_ok}, "
          f"atr_val={atr_val}, fib_zone={fib_zone}, price={price}")
    return None


def ltf_has_confirmation(df_entry, intended_direction):
    """
    Use existing SMC detectors as confirmation for the entry TF.
    Return True if detect_mss(df_entry) or is_bos(df_entry) match intended_direction,
    or a micro-BOS candle exists.
    """
    try:
        mss = detect_mss(df_entry)
        bos = is_bos(df_entry)
        if mss == intended_direction or bos == intended_direction:
            return True

        # Fallback: simple micro-candle confirmation (last candle bullish/bearish + mini-BOS)
        if len(df_entry) >= 3:
            last = df_entry.iloc[-1]
            prev = df_entry.iloc[-2]
            if intended_direction == "buy":
                green = last['close'] > last['open']
                mini_bos = last['close'] > prev['high']
                return bool(green and mini_bos)
            else:
                red = last['close'] < last['open']
                mini_bos = last['close'] < prev['low']
                return bool(red and mini_bos)
    except Exception as e:
        print(f"⚠️ ltf confirmation error: {e}")
    return False


def market_state_ok(symbol, df_entry, direction,
                    adx_min=9.0, consolidation_lookback=20, consolidation_pips=6,
                    req_momentum_consec=1):
    """
    Relaxed version for scalping - better signal frequency
    """
    if df_entry is None or len(df_entry) < 20:
        return False, "Not enough data"

    # --- ADX ---
    try:
        adx_val, plus_di, minus_di = tr.compute_adx(df_entry, period=14)
    except Exception:
        adx_val = None
    if adx_val is None or np.isnan(adx_val):
        return False, "ADX unavailable"
    if adx_val < adx_min:
        return False, f"ADX weak ({adx_val:.1f})"

    # --- Consolidation ---
    if tr.is_consolidation(df_entry, lookback=consolidation_lookback,
                        std_threshold_pips=consolidation_pips):
        return False, "Low volatility consolidation"

    # --- Opposite BOS ---
    if tr.recent_opposite_bos(df_entry, direction, lookback=8):
        return False, "Opposite micro-BOS detected"

    # --- Wick Rejection ---
    if tr.last_candle_rejection(df_entry, direction, wick_ratio_threshold=0.75):
        return False, "Rejection wick opposite side"

    # --- Momentum ---
    group = get_symbol_group(symbol)
    req_consecutive, min_body_ratio = tr.MOMENTUM_RULES.get(group, (1, 0.35))

    if not tr.ltf_momentum_ok(df_entry, direction,
                           req_consecutive=req_consecutive,
                           base_body_ratio=min_body_ratio):
        return False, "Weak short-term momentum"

    return True, "Market state OK"