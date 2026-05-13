from __future__ import annotations
from dataclasses import dataclass
import time
import pandas as pd
import MetaTrader5 as mt5
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta,timezone
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import os
from dotenv import load_dotenv
import pprint
import sys

# Load environment variables
load_dotenv()

# Import configurations
from config import *
import numpy as np
from dotenv import load_dotenv
import math
import threading
import csv
from performance_monitor import PerformanceTracker
# Import helper functions from scanner
from scanner import get_symbol_group, symbol_matches_list, is_weekday, is_weekend

# Windows console can fail on emoji in cp1252/charmap.
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Safe defaults when config.py omits optional pullback keys.
PULLBACK_LOOKBACK = globals().get("PULLBACK_LOOKBACK", 30)
PULLBACK_FIB_LOW = globals().get("PULLBACK_FIB_LOW", 0.5)
PULLBACK_FIB_HIGH = globals().get("PULLBACK_FIB_HIGH", 0.618)

# ─── BACKTESTING FRAMEWORK ─────────────────────────────────────────────────────
@dataclass
class BacktestResult:
    """Results from backtesting"""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    sharpe_ratio: float = 0.0
    profit_factor: float = 0.0
    
    def calculate_metrics(self):
        if self.total_trades > 0:
            self.win_rate = (self.winning_trades / self.total_trades) * 100
        
        if self.winning_trades > 0:
            self.avg_win = self.total_pnl / self.winning_trades
        
        if self.losing_trades > 0:
            self.avg_loss = abs(self.total_pnl) / self.losing_trades
        
        if self.avg_loss > 0:
            self.profit_factor = (self.avg_win * self.winning_trades) / (self.avg_loss * self.losing_trades)


def run_backtest(symbol: str, start_date: str, end_date: str) -> BacktestResult:
    """
    Run backtest for a symbol over a date range.
    """
    result = BacktestResult()
    
    try:
        # This would need implementation of historical data fetching
        # and signal generation without live execution
        
        print(f"🔄 Backtesting {symbol} from {start_date} to {end_date}")
        print("⚠️ Backtesting framework needs full implementation")
        
        # Placeholder results
        result.total_trades = 100
        result.winning_trades = 65
        result.losing_trades = 35
        result.total_pnl = 1250.0
        result.max_drawdown = -450.0
        result.calculate_metrics()
        
    except Exception as e:
        print(f"Backtest error: {e}")
    
    return result
    """Track trading performance metrics in real-time"""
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
    daily_pnl: dict = None
    
    def __post_init__(self):
        if self.daily_pnl is None:
            self.daily_pnl = {}
    
    def update_trade(self, pnl: float):
        """Update performance after each trade"""
        self.total_trades += 1
        self.total_pnl += pnl
        
        if pnl > 0:
            self.winning_trades += 1
            self.consecutive_wins += 1
            self.consecutive_losses = 0
        else:
            self.losing_trades += 1
            self.consecutive_losses += 1
            self.consecutive_wins = 0
        
        # Update drawdown
        if self.total_pnl < self.max_drawdown:
            self.max_drawdown = self.total_pnl
        
        # Daily tracking
        today = datetime.now().date()
        if today not in self.daily_pnl:
            self.daily_pnl[today] = 0.0
        self.daily_pnl[today] += pnl
    
    def get_win_rate(self) -> float:
        return (self.winning_trades / self.total_trades * 100) if self.total_trades > 0 else 0.0
    
    def get_avg_win(self) -> float:
        return (self.total_pnl / self.winning_trades) if self.winning_trades > 0 else 0.0
    
    def get_avg_loss(self) -> float:
        return (abs(self.total_pnl) / self.losing_trades) if self.losing_trades > 0 else 0.0
    
    def should_stop_trading(self) -> bool:
        """Emergency stop conditions"""
        return (self.consecutive_losses >= MAX_CONSECUTIVE_LOSSES or 
                self.total_trades >= MAX_DAILY_TRADES)

# Global performance tracker
performance_tracker = PerformanceTracker(start_time=datetime.now())
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(IMG_DIR, exist_ok=True)

load_dotenv()

MT5_PATH = os.getenv("PATH")
TELEGRAM_TOKEN   = os.getenv("token")
TELEGRAM_CHAT_ID =os.getenv("chat_id")

# If your env vars are set to placeholders like "dummy" this keeps the bot safe.
def _is_dummy_or_missing(value: str | None) -> bool:
    if value is None:
        return True
    v = str(value).strip()
    if not v:
        return True
    vl = v.lower()
    if "dummy" in vl:
        return True
    # Telegram tokens are typically long-ish; treat very short values as placeholders.
    if "telegram" not in vl and len(v) < 20:
        return True
    return False

LIVE_EVENT_LOG_PATH = os.path.join(LOG_DIR, "live_trade_events.csv")
LIVE_LOG_LOCK = threading.Lock()

# Must match place_order magic.

try:
    # Import from split modules
    from scanner import (
        get_entry_df, fetch_candles_verbose, resolve_mt5_symbol,
        spread_ok, volatility_ok, high_impact_news_soon, in_trading_session,
        get_session_token
    )
    from data_fetching import fetch_candles_verbose as df_fetch_candles, _ensure_df
    from signal_detection import (
        evaluate_fib_pullback_historical, is_bos, fib_pullback_zone_from_swing,
        in_pullback_zone, detect_order_block, get_best_fvg, detect_liquidity_grab,
        _detect_signal_fib_pullback_engine, detect_mss
    )
    from risk_management import validate_sl_tp_levels, recalc_tp_from_sl
    from execution import (
        place_order, manage_dynamic_trade, calculate_sl_tp, _wait_for_position_and_manage,
        _append_live_event, symbol_has_active_magic_exposure, reconcile_lifecycle_map
    )
    from utils import send_telegram_message, get_account_info, log_trade_event, get_atr
    from risk_management import get_pip_size
except ImportError as e:
    print(f"Import error: {e}")
    raise

# Live management behavior
TRADE_MANAGEMENT_MAX_WAIT_SECS = 180   # wait for pending order -> position
TRADE_MANAGEMENT_POLL_SECS = 5
MANAGE_THREAD_POLL_SECS = 20            # how often manage_dynamic_trade checks

#----------- MT5 initialization---------------
account = int(os.getenv("MT5_ACCOUNT"))
Password = os.getenv("MT5_PASSWORD")
Server = os.getenv("MT5_SERVER")





# Telegram function moved to utils.py


# Execution functions moved to execution.py

# ─── DATA FETCHING ───────────────────────────────────────────────────────────────
# Data fetching functions moved to data_fetching.py


#------------------------------ weekends---------------------

# ✅ Global cache variables
SESSION_TOKEN = None
SESSION_CREATED_AT = None
SESSION_TTL_MINUTES = 20  # Myfxbook tokens usually valid 20–30 minutes





def get_session_token(email: str, password: str) -> str:
    """
    Login once to Myfxbook API and cache the session token.
    """
    global SESSION_TOKEN, SESSION_CREATED_AT

    if _is_dummy_or_missing(email) or _is_dummy_or_missing(password):
        print("⚠️ Myfxbook API disabled: missing/dummy EMAIL/PASSWORD")
        return None

    # --- reuse token if still valid ---
    if SESSION_TOKEN and SESSION_CREATED_AT:
        # use timezone-aware datetime to avoid deprecation warnings
        age = (datetime.now(timezone.utc) - SESSION_CREATED_AT).total_seconds() / 60
        if age < SESSION_TTL_MINUTES:
            return SESSION_TOKEN

    # --- otherwise login again ---
    url = f"https://www.myfxbook.com/api/login.json?email={email}&password={password}"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        data = r.json()

        # Myfxbook returns {"error": false, "session": "..."} on success
        if not data.get("error", True):
            SESSION_TOKEN = data.get("session")
            # store creation time as timezone-aware UTC
            SESSION_CREATED_AT = datetime.now(timezone.utc)
            print("✅ [Myfxbook] Logged in — new session token cached")
            return SESSION_TOKEN
        else:
            raise Exception(f"Login failed: {data.get('message')}")
    except Exception as e:
        print(f"❌ Failed to get Myfxbook session token: {e}")
        return None


def high_impact_news_soon(symbol: str) -> bool:
    """
    Check if high-impact news for the given symbol is coming up soon using Myfxbook API.
    Returns True if news is close, else False.
    """
    session_token = get_session_token(EMAIL, PASSWORD)
    if not session_token:
        print("⚠️ No valid Myfxbook token — skipping news filter.")
        return False

    url = f"https://www.myfxbook.com/api/get-economic-calendar.json?session={session_token}"

    try:
        r = requests.get(url, timeout=16)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"❌ News API fetch error: {e} — continuing without news filter")
        return False

    # `datetime` was imported from the `datetime` module, not the module itself,
    # so calling `datetime.datetime` is incorrect. Use the class directly.
    now = datetime.now(timezone.utc)

    for event in data.get("calendar", []):
        impact = event.get("impact", "").lower()
        curr = event.get("currency", "").upper()
        time_str = event.get("date", "")

        # only high-impact events
        if "high" not in impact:
            continue

        try:
            # event_time = datetime.datetime.strptime(
            #     time_str, "%Y-%m-%d %H:%M:%S"
            # ).replace(tzinfo=timezone.utc)
            event_time = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except Exception:
            continue

        mins_to_event = (event_time - now).total_seconds() / 60

        if curr in symbol.upper() and 0 <= mins_to_event <= NEWS_WINDOW_MINS:
            print(f"⚠️ High-impact news on {curr} in {mins_to_event:.1f} mins — blocking trade.")
            return True

    return False


def _base_symbol(sym: str) -> str:
    return str(sym).upper().split(".")[0].strip()


# ─── SMC CONCEPTS ────────────────────────────────────────────────────────────────
# SMC concepts functions moved to signal_detection.py
















# Risk management functions moved to risk_management.py


# Signal detection functions moved to signal_detection.py


# FVG and Order Block functions moved to signal_detection.py
    l = df['low'].values
    c = df['close'].values
    n = len(df)

    # walk from newest-2 back to newer-2-lookback
    # idx is the index of the impulse candle (newest is n-1), we start at n-2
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




def last_swing_high_low_from_df(df, lookback=PULLBACK_LOOKBACK):
    """Return (swing_high, swing_low) from a recent window of df (DataFrame indexed by time)."""
    if df is None or len(df) < 3:
        return None, None
    window = df.tail(lookback)
    return float(window['high'].max()), float(window['low'].min())





def compute_adx(df, period=14):
    if df is None or len(df) < period + 2:
        return None, None, None
    high = df['high']
    low = df['low']
    close = df['close']

    up = high.diff()
    down = low.shift(1) - low

    plus_dm = ((up > down) & (up > 0)) * up
    minus_dm = ((down > up) & (down > 0)) * down

    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    atr = tr.rolling(period).mean()
    plus_dm_sum = plus_dm.rolling(period).sum()
    minus_dm_sum = minus_dm.rolling(period).sum()

    # safe division: avoid /0
    plus_di = 100.0 * (plus_dm_sum / atr).replace([np.inf, -np.inf], np.nan)
    minus_di = 100.0 * (minus_dm_sum / atr).replace([np.inf, -np.inf], np.nan)

    denom = (plus_di + minus_di).replace([0, np.inf, -np.inf], np.nan)
    dx = (plus_di - minus_di).abs() / denom * 100
    adx = dx.rolling(period).mean()

    return (float(adx.iloc[-1]) if not pd.isna(adx.iloc[-1]) else None,
            float(plus_di.iloc[-1]) if not pd.isna(plus_di.iloc[-1]) else None,
            float(minus_di.iloc[-1]) if not pd.isna(minus_di.iloc[-1]) else None)


# ---------- Consolidation / choppy detector ----------
def is_consolidation(df_entry, lookback=10, std_threshold_pips=2.0):
    """
    Return True if price action is 'choppy' / low-range (consolidation).
    std_threshold_pips: typical small-value e.g. 2 pips (tune per symbol).
    """
    if df_entry is None or len(df_entry) < lookback:
        return True
    info = mt5.symbol_info(df_entry.name if hasattr(df_entry, "name") else "")
    pip = get_pip_size(info.name) if info else get_pip_size("EURUSD")  # fallback

    window = df_entry.tail(lookback)
    ranges = (window['high'] - window['low']) / pip
    std_ranges = float(ranges.std())

    # also check average body vs range to detect wick-heavy noise
    bodies = (window['close'] - window['open']).abs() / pip
    avg_body = float(bodies.mean())

    # heuristics: very small std (squeeze) OR tiny bodies relative to range -> consolidation/noise
    if std_ranges <= std_threshold_pips or avg_body < 0.15 * (ranges.mean() if ranges.mean() > 0 else 1):
        return True
    return False


# ---------- LTF momentum confirmation ----------
# def ltf_momentum_ok(df_entry, direction, req_consecutive=2,
#                     min_body_ratio=0.35, require_acceleration=False,
#                     use_volatility=True):
#     """
#     Check for momentum confirmation on entry timeframe (LTF).
#     Conditions:
#     - Consecutive strong candles in trade direction
#     - Body ≥ min_body_ratio of total range
#     - Optional: momentum acceleration & volatility expansion
#     """
#     if df_entry is None or len(df_entry) < req_consecutive + 1:
#         return False

#     last = df_entry.iloc[-req_consecutive:]
#     body_sizes, ranges = [], []

#     for _, row in last.iterrows():
#         body = abs(row['close'] - row['open'])
#         rng = row['high'] - row['low']
#         if rng <= 0:
#             return False

#         body_ratio = body / rng
#         body_sizes.append(body)
#         ranges.append(rng)

#         # Check direction & strength
#         if direction == "buy" and not (row['close'] > row['open'] and body_ratio >= min_body_ratio):
#             return False
#         if direction == "sell" and not (row['close'] < row['open'] and body_ratio >= min_body_ratio):
#             return False

#     # Acceleration check
#     if require_acceleration and len(body_sizes) >= 2:
#         for i in range(1, len(body_sizes)):
#             if body_sizes[i] < body_sizes[i - 1] * 0.9:
#                 return False

#     # Volatility check
#     if use_volatility:
#         recent_mean_range = (df_entry['high'].iloc[-10:] - df_entry['low'].iloc[-10:]).mean()
#         if ranges[-1] < recent_mean_range:
#             return False

#     return True
def ltf_momentum_ok(df_entry, direction,
                             req_consecutive=2,
                             base_body_ratio=0.35,
                             require_acceleration=True,
                             use_volatility=True):
    """
    Adaptive LTF momentum confirmation:
    - Adjusts thresholds based on volatility and session.
    - Ensures dynamic balance between tight and loose filtering.
    """

    if df_entry is None or len(df_entry) < req_consecutive + 10:
        return False

    # ─── 1️⃣ Calculate baseline metrics ─────────────────────────────
    recent_ranges = df_entry['high'].iloc[-20:] - df_entry['low'].iloc[-20:]
    avg_range = recent_ranges.mean()
    last_range = recent_ranges.iloc[-1]

    # ATR-like volatility measure
    volatility_ratio = last_range / avg_range if avg_range > 0 else 1.0

    # ─── 2️⃣ Dynamic adjustments ─────────────────────────────────────
    # If volatility expands → loosen filters slightly
    # If volatility contracts → tighten filters to avoid fake moves
    if volatility_ratio > 1.3:  # high volatility
        min_body_ratio = base_body_ratio * 0.8
        req_consecutive = max(2, req_consecutive - 1)
        require_acceleration = False
    elif volatility_ratio < 0.8:  # low volatility
        min_body_ratio = base_body_ratio * 1.2
        req_consecutive = req_consecutive + 1
    else:
        min_body_ratio = base_body_ratio

    # ─── 3️⃣ Evaluate candles ────────────────────────────────────────
    last = df_entry.iloc[-req_consecutive:]
    body_sizes, ranges = [], []

    for _, row in last.iterrows():
        body = abs(row['close'] - row['open'])
        rng = row['high'] - row['low']
        if rng <= 0:
            return False

        body_ratio = body / rng
        body_sizes.append(body)
        ranges.append(rng)

        # Directional strength check
        if direction == "buy" and not (row['close'] > row['open'] and body_ratio >= min_body_ratio):
            return False
        if direction == "sell" and not (row['close'] < row['open'] and body_ratio >= min_body_ratio):
            return False

    # ─── 4️⃣ Acceleration (optional) ─────────────────────────────────
    if require_acceleration and len(body_sizes) >= 2:
        for i in range(1, len(body_sizes)):
            if body_sizes[i] < body_sizes[i - 1] * 0.9:
                return False

    # ─── 5️⃣ Volatility expansion confirmation ───────────────────────
    if use_volatility:
        recent_mean_range = (df_entry['high'].iloc[-10:] - df_entry['low'].iloc[-10:]).mean()
        if ranges[-1] < recent_mean_range * 0.9:
            return False

    return True
 
# ---------- Recent opposite micro-BOS check ----------
def recent_opposite_bos(df_entry, direction, lookback=6):
    """
    Return True if an opposite-direction BOS occurred recently on the entry TF.
    Uses your existing is_bos() but with a short lookback window to detect micro-BOS.
    """
    if df_entry is None or len(df_entry) < 6:
        return False
    try:
        res = is_bos(df_entry.tail(lookback), lookback=lookback)
        if res is None:
            return False
        # if res is opposite of direction -> True (i.e. don't enter)
        return (res.lower() != direction.lower())
    except Exception:
        return False


# ---------- Big rejection wick check ----------
def last_candle_rejection(df_entry, direction, wick_ratio_threshold=0.7):
    """
    If last candle has a large opposing wick (e.g., large lower wick on sell intent), treat as rejection.
    wick_ratio_threshold: fraction of candle range the opposing wick must exceed
    """
    if df_entry is None or len(df_entry) < 2:
        return False
    last = df_entry.iloc[-1]
    body = abs(last['close'] - last['open'])
    rng = last['high'] - last['low']
    if rng <= 0:
        return False
    if direction == "buy":
        lower_wick = min(last['open'], last['close']) - last['low']
        return lower_wick > wick_ratio_threshold * rng and last['close'] < last['open']
    else:
        upper_wick = last['high'] - max(last['open'], last['close'])
        return upper_wick > wick_ratio_threshold * rng and last['close'] > last['open']


# ---------- Combined gate function ----------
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
        adx_val, plus_di, minus_di = compute_adx(df_entry, period=14)
    except Exception:
        adx_val = None
    if adx_val is None or np.isnan(adx_val):
        return False, "ADX unavailable"
    if adx_val < adx_min:
        return False, f"ADX weak ({adx_val:.1f})"

    # --- Consolidation ---
    if is_consolidation(df_entry, lookback=consolidation_lookback,
                        std_threshold_pips=consolidation_pips):
        return False, "Low volatility consolidation"

    # --- Opposite BOS ---
    if recent_opposite_bos(df_entry, direction, lookback=8):
        return False, "Opposite micro-BOS detected"

    # --- Wick Rejection ---
    if last_candle_rejection(df_entry, direction, wick_ratio_threshold=0.75):
        return False, "Rejection wick opposite side"

    # --- Momentum ---
    group = get_symbol_group(symbol)
    req_consecutive, min_body_ratio = MOMENTUM_RULES.get(group, (1, 0.35))

    if not ltf_momentum_ok(df_entry, direction,
                           req_consecutive=req_consecutive,
                           base_body_ratio=min_body_ratio):
        return False, "Weak short-term momentum"

    return True, "Market state OK"


# ==========================================================
# 1. Pullback Logic with Multiple Confirmations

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

    # Allow callers to pass raw fetch results (dict) or DataFrame.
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
        atr_val = get_atr(df_htf)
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


# ------------------------------

def ltf_has_confirmation(df_entry, intended_direction):
    """
    Use your existing SMC detectors as confirmation for the entry TF.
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




# ------------------------





def get_live_price(symbol, direction):
    tick = mt5.symbol_info_tick(symbol)
    if not tick:
        return None
    return tick.bid if direction.lower() == "buy" else tick.ask


# def dynamic_trailing_sl(symbol, ticket, direction, entry_price, current_sl,
#                         atr_value, rr, atr_mult=0.5, trail_step_mult=0.25):
#     """
#     Dynamic ATR-based trailing stop.
#     Starts trailing after price reaches TP1 (≈ RR 1:1).
#     Then adjusts SL dynamically based on ATR volatility.
#     """
#     tick = mt5.symbol_info_tick(symbol)
#     if not tick:
#         return current_sl

#     price = tick.bid if direction.lower() == "buy" else tick.ask

#     # Calculate trailing distance dynamically
#     trail_distance = atr_value * atr_mult
#     trail_step = atr_value * trail_step_mult

#     # Activation threshold (1:1 RR profit)
#     activation_level = entry_price + (abs(entry_price - current_sl) * rr / 2) if direction.lower() == "buy" \
#         else entry_price - (abs(entry_price - current_sl) * rr / 2)

#     if (direction.lower() == "buy" and price >= activation_level) or \
#        (direction.lower() == "sell" and price <= activation_level):

#         # Compute new SL
#         if direction.lower() == "buy":
#             new_sl = price - trail_distance
#             if new_sl > current_sl + trail_step:
#                 result = mt5.order_modify(ticket=ticket, price=0.0, sl=new_sl, tp=0.0)
#                 if result:
#                     print(f"🔁 Trailing SL moved to {new_sl:.5f}")
#                     return new_sl
#         else:
#             new_sl = price + trail_distance
#             if new_sl < current_sl - trail_step:
#                 result = mt5.order_modify(ticket=ticket, price=0.0, sl=new_sl, tp=0.0)
#                 if result:
#                     print(f"🔁 Trailing SL moved to {new_sl:.5f}")
#                     return new_sl
#     return current_sl


# ----------------- MT5 helpers -----------------
# ----------------- SL/TP calculation for NEW orders -----------------
# ----------------- Live trailing (position modification) -----------------
def fvg_ob_confluence(symbol, fvg, ob, buffer_pips=1.0):
    """
    Check FVG/OB overlap. Accepts `ob` as either a dict (with 'high','low')
    or an OrderBlock dataclass instance (with .high, .low).
    """
    info = mt5.symbol_info(symbol)
    if not info:
        print(f"[{symbol}] ❌ No symbol info for confluence check")
        return False
    pip_value = info.point

    # unpack ob whether it's dict-like or dataclass/object
    if isinstance(ob, dict):
        ob_top, ob_bottom = ob.get("high"), ob.get("low")
    else:
        ob_top, ob_bottom = getattr(ob, "high", None), getattr(ob, "low", None)

    if ob_top is None or ob_bottom is None:
        print(f"[{symbol}] ❌ Invalid OB structure for confluence check: {type(ob)}")
        return False

    # fvg is expected to be a dict with "gap"
    fvg_top, fvg_bottom = fvg["gap"]

    buffer_price = buffer_pips * pip_value

    # overlap if fvg_bottom ≤ ob_top + buffer AND fvg_top ≥ ob_bottom − buffer
    return not (fvg_bottom > ob_top + buffer_price or fvg_top < ob_bottom - buffer_price)

# ─── SIGNAL DETECTION ───────────────────────────────────────────────────────────
def detect_signal(symbol, session_token, backtest_mode=False):
    """
    Multi-timeframe SMC detection with optional pullback requirement.
    """
    
    weekday = is_weekday()
    if symbol_matches_list(symbol, FOREX_SYMBOLs) and not weekday:
        print(f"❌ Skipped:{symbol}-- Today is weekend, no forex pair signals")
        return None
    if symbol_matches_list(symbol, COMMODITY_SYMBOLS) and not weekday:
        print(f"❌ Skipped:{symbol}-- Today is weekend, no commodity pair signals")
        return None
    if is_weekend() and symbol_matches_list(symbol, CRYPTO_SYMBOLs):
        print(f"Weekend detected. only this {symbol} pair can be traded during weekends session.")

    print(f"\n[checking] {symbol}")

    # 1. Filters
    if not backtest_mode:
        if not in_trading_session():
            print("❌ Skipped: Outside trading session")
            return None
        if high_impact_news_soon(symbol):
            print("🛑 Trade blocked — high impact news ahead.")
            return None

        if not spread_ok(symbol):
            print("❌ Skipped: Spread too high")
            return None
    else:
        print(f"[{symbol}] BACKTEST_MODE: skipping live session/news/spread filters")

    if ENABLE_FIB_PULLBACK_ENGINE:
        return evaluate_fib_pullback_historical(symbol, session_token, backtest_mode)

    # 2. Get entry TF (M1 or M5) for volatility & later confirmation
    entry_tf_name, df_entry = get_entry_df(symbol, bars=100)
    if df_entry is None:
        print(f"[{symbol}] ❌ No entry TF data (M1/M5)")
        return None
    print(f"[{symbol}] ✅ valid df_entry: rows={len(df_entry)} cols={list(df_entry.columns)}")

    if not volatility_ok(symbol, df_entry):
        print("❌ Skipped: volatility not acceptable on entry TF")
        return None


    # 3. Define HTF and MTF based on ANALYSIS_TFs ordering
    if not isinstance(ANALYSIS_TFs, (list, tuple)) or len(ANALYSIS_TFs) < 2:
        print("❌ ANALYSIS_TFs must contain at least two timeframes: [MTF, HTF]")
        return None

    MTF_const = ANALYSIS_TFs[0]  # e.g. M15
    HTF_const = ANALYSIS_TFs[1]  # e.g. H1

    # fetch both Tf data
    df_mtf = fetch_candles_verbose(symbol, MTF_const, 200)
    df_htf = fetch_candles_verbose(symbol, HTF_const, 300)
    if df_mtf is None or df_htf is None:
        print(f"[{symbol}] ❌ Failed to fetch MTF/HTF data (MTF={MTF_const}, HTF={HTF_const})")
        return None

    df_mtf_df = _ensure_df(df_mtf, preferred_tf='M15') if not isinstance(df_mtf, pd.DataFrame) else df_mtf
    df_htf_df = _ensure_df(df_htf, preferred_tf='H1') if not isinstance(df_htf, pd.DataFrame) else df_htf

    if df_mtf_df is None or df_htf_df is None:
        print(f"[{symbol}] ❌ Invalid MTF/HTF frames after fetch")
        return None

    # 4. Primary detection on both HTF and MTF
    primary_htf = is_bos(df_htf_df) or detect_mss(df_htf_df)
    primary_mtf = is_bos(df_mtf_df) or detect_mss(df_mtf_df)

    if not primary_htf:
        print(f"[{symbol}] HTF → no BOS/MSS")
        return None
    if not primary_mtf:
        print(f"[{symbol}] MTF → no BOS/MSS")
        return None

    # Require alignment
    if primary_htf != primary_mtf:
        print(f"[{symbol}] ❌ HTF ({primary_htf}) != MTF ({primary_mtf}) — skipping (require aligned bias)")
        return None

    direction = primary_htf
    print(f"[{symbol}] HTF & MTF aligned → direction: {direction}")


    ok, reason = market_state_ok(symbol, df_entry, direction,
                                adx_min=18.0,
                                consolidation_lookback=20,
                                consolidation_pips=1.5,
                                req_momentum_consec=2)
    if not ok:
        print(f"[{symbol}] ❌ Skipped: market_state fail -> {reason}")
        return None
    # 5. Confirmations on MTF (require at least one)
    lg_mtf = detect_liquidity_grab(df_mtf_df, direction)
    info = mt5.symbol_info(symbol)
    pip = getattr(info, "point", 1)
    # dynamic minimum gap in pips (example logic)
    if symbol_matches_list(symbol, CRYPTO_SYMBOLs):
        min_gap = 10
    elif symbol_matches_list(symbol, COMMODITY_SYMBOLS):
        min_gap = 10   # for XAU/XAG you may want a higher threshold
    else:
        min_gap = MIN_VOLATILITY_PIPS.get('M5', 1)

    fvg_mtf = get_best_fvg(symbol, df_mtf_df, direction, min_gap_size=min_gap)

    # fvg_mtf = get_best_fvg(symbol, df_mtf_df, direction, min_gap_size=MIN_VOLATILITY_PIPS.get('M15', 1))
    ob_mtf = detect_order_block(symbol, df_mtf_df, direction, lookback=12, buffer_pips=0.5)


    confirms = []
    if lg_mtf: confirms.append("liquidity_grab")
    if fvg_mtf: confirms.append("fvg")
    if ob_mtf: confirms.append("order_block")

    print(f"MTF confirms: {confirms or 'none'}")
    if not confirms:
        print(f"❌ Skipped: No confirmations on MTF ({direction})")
        return None
    smc_confirms = list(confirms)

    # ---------- PULLBACK CHECK (NEW, toggleable) ----------
    pullback_reason = None
    pullback_diff_pips = None

    if ENABLE_PULLBACK:
        print(f"[{symbol}] 🔍 Starting pullback check | direction={direction}")

        # compute pullback zone from HTF swings
        swing_high, swing_low = last_swing_high_low_from_df(df_htf_df, lookback=PULLBACK_LOOKBACK)
        print(f"[{symbol}] HTF swings → High={swing_high}, Low={swing_low}")

        bias = direction
        price = df_entry["close"].iloc[-1]  # latest close price
        atr_mult = 0.15
        # result = pullback_with_confluence(symbol, df_htf, df_mtf, bias, price, atr_mult)
        # pass the ensured DataFrames (df_htf_df and df_mtf_df) not the raw fetch results
        result = pullback_with_confluence(symbol, df_htf_df, df_mtf_df, bias, price, atr_mult)

        if not result:
            print(f"[{symbol}] ❌ pullback_with_confluence returned None → skipping")
            return None
        
        zone_lo, zone_hi = result["fib_zone"]
        print(f"[{symbol}] Pullback zone computed → [{zone_lo}, {zone_hi}] | Price={price}")

        # get current price depending on runtime mode
        if backtest_mode:
            # In backtests, use latest candle close as proxy for decision price.
            current_price = float(df_entry["close"].iloc[-1])
            print(f"[{symbol}] BACKTEST_MODE price = {current_price}")
        else:
            tick = mt5.symbol_info_tick(symbol)
            if not tick:
                print(f"[{symbol}] ❌ No tick received from MT5 during pullback check")
                return None
            current_price = float(tick.ask if direction == "buy" else tick.bid)
            print(f"[{symbol}] Live price = {current_price}")

    #--------- TOLERANT/ALTERNATE PULLBACK ACCEPTANCE -------------------
        # configure these (tweak to your taste)
        TOLERANCE_PIPS = 1.0        # mild: 1-2, scalping; 3-6 catches larger near-misses
        FVG_ALLOW_PIPS  = 6.0       # allow if price within this many pips of FVG entry
        OB_ALLOW_PIPS   = 6.0       # allow if price within this many pips of OB edge
        REQUIRE_MOMENTUM_ON_NEARMISS = True  # require micro-momentum for near-miss acceptance

        # helper: compute pip size from symbol info if available (keeps compatibility)
        info = mt5.symbol_info(symbol)
        pip = getattr(info, "point", None) or get_pip_size(symbol)

        zone_lo, zone_hi = zone_lo, zone_hi  # kept from earlier

        # 1) Strict in-zone (fast pass)
        if zone_lo <= current_price <= zone_hi:
            print(f"[{symbol}] ✅ Price inside fib pullback zone [{zone_lo}, {zone_hi}] — proceeding")
            allowed_pullback = True
            allow_reason = "in_fib_zone"
            diff_pips = 0.0
        else:
            # compute pip distance above/below zone edges
            if current_price > zone_hi:
                diff_pips = (current_price - zone_hi) / pip
                side = "above"
            else:
                diff_pips = (zone_lo - current_price) / pip
                side = "below"

            # 2) Near-miss tolerance
            if diff_pips <= TOLERANCE_PIPS:
                # optional micro momentum check (entry TF candles)
                if REQUIRE_MOMENTUM_ON_NEARMISS and isinstance(df_entry, pd.DataFrame) and len(df_entry) >= 2:
                    last = df_entry.iloc[-1]; prev = df_entry.iloc[-2]
                    if direction == "buy":
                        bullish = (last['close'] > last['open']) and (last['close'] > prev['close'])
                        if not bullish:
                            allowed_pullback = False
                            allow_reason = f"near_miss_{diff_pips:.2f}pips_but_momentum_failed"
                        else:
                            allowed_pullback = True
                            allow_reason = f"near_miss_{diff_pips:.2f}pips_ok_momentum"
                    else:
                        bearish = (last['close'] < last['open']) and (last['close'] < prev['close'])
                        if not bearish:
                            allowed_pullback = False
                            allow_reason = f"near_miss_{diff_pips:.2f}pips_but_momentum_failed"
                        else:
                            allowed_pullback = True
                            allow_reason = f"near_miss_{diff_pips:.2f}pips_ok_momentum"
                else:
                    allowed_pullback = True
                    allow_reason = f"near_miss_{diff_pips:.2f}pips_no_momentum_req"

            else:
                # 3) Allow via other confirm types (FVG/OB proximity or liquidity sweep or near_fib_edge)
                allowed_pullback = False
                allow_reason = f"outside_zone_by_{diff_pips:.2f}pips"

                # a) FVG proximity
                fvg = result.get("fvg")
                if fvg:
                    fvg_entry = float(fvg.get("entry", 0.0))
                    fvg_diff_pips = abs(current_price - fvg_entry) / pip
                    if fvg_diff_pips <= FVG_ALLOW_PIPS:
                        # optionally require FVG-OB confluence if OB exists
                        ob = result.get("ob")
                        if ob and fvg_ob_confluence(symbol, fvg, ob, buffer_pips=2.0):
                            allowed_pullback = True
                            allow_reason = f"fvg_ob_confluence_within_{fvg_diff_pips:.2f}pips"
                        else:
                            allowed_pullback = True
                            allow_reason = f"fvg_close_within_{fvg_diff_pips:.2f}pips"

                # b) Order Block proximity (price close to OB edges)
                if not allowed_pullback and result.get("ob"):
                    ob_obj = result.get("ob")
                    ob_top = getattr(ob_obj, "high", None) or ob_obj.get("high", None)
                    ob_bot = getattr(ob_obj, "low", None)  or ob_obj.get("low", None)
                    # distance to nearest OB edge
                    if ob_top is not None and ob_bot is not None:
                        dist_to_ob_edge = min(abs(current_price - ob_top), abs(current_price - ob_bot))
                        ob_diff_pips = dist_to_ob_edge / pip
                        if ob_diff_pips <= OB_ALLOW_PIPS:
                            allowed_pullback = True
                            allow_reason = f"ob_proximity_within_{ob_diff_pips:.2f}pips"

                # c) Liquidity sweep or near_fib_edge override
                if not allowed_pullback and result.get("liq_sweep"):
                    allowed_pullback = True
                    allow_reason = "liquidity_sweep_override"
                if not allowed_pullback and result.get("near_fib_edge"):
                    allowed_pullback = True
                    allow_reason = "near_fib_edge"

        # final decision logging
        pullback_reason = allow_reason
        pullback_diff_pips = diff_pips
        if not allowed_pullback:
            print(f"[{symbol}] ❌ Price not accepted as pullback → {allow_reason} (diff_pips={diff_pips:.2f}) — skipping")
            return None
        else:
            print(f"[{symbol}] ✅ Pullback accepted ({allow_reason}) (diff_pips={diff_pips:.2f}) — proceeding")
# ---------------------------------------------------------------------------


    # require entry-TF confirmation inside the zone
    if not ltf_has_confirmation(df_entry, direction):
        print(f"[{symbol}] ❌ In pullback zone but no entry-TF confirmation (dir={direction}) — skipping")
        return None

    print(f"[{symbol}] ✅ Pullback zone + entry-TF confirmation passed")

    # 6. Now find best FVG/OB on MTF (prefer freshest)
    fvg = fvg_mtf or get_best_fvg(symbol, df_mtf_df, direction)
    ob  = ob_mtf or detect_order_block(symbol, df_mtf_df, direction, lookback=12, buffer_pips=2.0)

    if not fvg and not ob:
        print(f"❌ Skipped: Neither FVG nor OB present on MTF")
        return None

    if fvg:
        print(f"📌 FVG found: Type={fvg['type']}, Entry={fvg['entry']:.5f}, Gap={fvg['gap']}, Index={fvg['index']}")
    if ob:
        print(f"📌 Order Block found: High={ob.high:.5f}, Low={ob.low:.5f}, Index={ob.idx}")

    # 7. Entry TF confirmations (optional boosts to score)
    score = 0
    if fvg and ob and fvg_ob_confluence(symbol, fvg, ob, buffer_pips=2.0):
        score += 1
        print(" ✅ FVG–OB confluence confirmed")
    else:
        print(" ❌ no FVG–OB confluence confirmed")

    if detect_mss(df_entry):
        score += 1
        print(" ✅ MSS detected on entry TF")
    else:
        print(" ⚠️ No MSS on entry TF")

    if detect_liquidity_grab(df_entry, direction):
        score += 1
        print(" ✅ Liquidity grab on entry TF")
    else:
        print(" ⚠️ No liquidity grab on entry TF")

    if score == 0:
        print(f"❌ Skipped: Score {score} — not enough confirmations across TFs")
        return None

    # 8. Final entry selection (prefer OB, then FVG, then liquidity grab)
    if ob:
        entry = (ob.high + ob.low) / 2
        entry_source = "order_block"
    elif fvg:
        entry = fvg["entry"]
        entry_source = "fvg"
    else:
        lg_entry = detect_liquidity_grab(df_entry, direction)
        if lg_entry:
            entry = lg_entry["price"]
            entry_source = "liquidity_grab"
        else:
            entry = df_entry["close"].iloc[-1]
            entry_source = "last_close"

    print(f"[DEBUG] {symbol} | Entry from {entry_source} @ {entry}")

    # ─── Smart SL/TP Logic ───────────────────────────────────────────
    structure_sl = None
    if ob:
        buffer_pips = 10.0
        point = mt5.symbol_info(symbol).point
        if direction.lower() == "buy":
            structure_sl = ob.low - buffer_pips * point
        else:
            structure_sl = ob.high + buffer_pips * point

    # Use ENTRY-TF ATR (scalping) instead of HTF ATR
    sl, tp = calculate_sl_tp(
        entry_price=entry,
        direction=direction,
        symbol=symbol,
        rr=RISK_REWARD,
        atr_mult=0.08,
        df_atr_source=df_entry,
        max_sl_pips=30
    )


    # Prefer structure SL if available & not too wide (safe, avoids UnboundLocalError)
    if structure_sl is not None:
        info = mt5.symbol_info(symbol)
        # pip: use your helper fallback
        pip = get_pip_size(symbol) or getattr(info, "point", 1.0)
        # compute sl_pips now that we are guaranteed to have structure_sl
        sl_pips = abs(entry - structure_sl) / pip

        if sl_pips <= 30:  # don't allow absurdly wide OB stops
            sl = structure_sl
            # Recompute TP strictly from the new SL so RR is preserved
            tp_recalc = recalc_tp_from_sl(entry, sl, direction, RISK_REWARD, symbol)
            if tp_recalc is not None:
                tp = tp_recalc
                print(f"[DEBUG] {symbol} | Using OB-based SL ({sl_pips:.1f} pips) -> Recalculated TP to preserve RR")
            # recalc_tp_from_sl returns only TP price (float) — no tuple unpacking required.

            else:
                print(f"[DEBUG] {symbol} | Using OB-based SL ({sl_pips:.1f} pips) -> failed to recalc TP (keeping old TP)")
        else:
            print(f"[DEBUG] {symbol} | OB SL too wide ({sl_pips:.1f} pips), keeping ATR SL")
    else:
        # explicit else improves readability and avoids accidental use of sl_pips later
        sl_pips = None

    is_valid, sltp_reason = validate_sl_tp_levels(
        symbol=symbol,
        direction=direction,
        entry=entry,
        sl=sl,
        tp=tp,
        rr_expected=RISK_REWARD,
        max_sl_pips=30.0,
        rr_tolerance=0.15,
    )
    if not is_valid:
        print(f"[{symbol}] ❌ SL/TP validation failed -> skipping: {sltp_reason}")
        return None
    print(f"[DEBUG] {symbol} | Final SL={sl}, TP={tp}")



    print(f"🎉 Signal confirmed ({entry_source}): {direction.upper()} | Entry: {entry:.5f} | SL: {sl:.5f} | TP: {tp:.5f}")
    print(f"Entry Price: {entry}")
    print("----- Preparing to send order -----")
    print(f"Stop Loss: {sl}")
    print(f"Take Profit: {tp}")

    return {
        "symbol": symbol,
        "direction": direction.lower(),
        "entry": round(entry, 5),
        "sl": round(sl, 5),
        "tp": round(tp, 5),
        "time": df_entry.index[-1],
        "entry_tf": entry_tf_name,
        "entry_source": entry_source,
        "smc_confirms": smc_confirms,
        "pullback_reason": pullback_reason,
        "pullback_diff_pips": pullback_diff_pips,
        "mtf": MTF_const,
        "htf": HTF_const
    }





def _order_check_blocks(request: dict, symbol: str) -> bool:
    """True => do not send (order_check failed or disabled)."""
    if not USE_ORDER_CHECK_BEFORE_SEND or not BOT_PACKAGE_OK or order_check_ok is None:
        return False
    ok, reason = order_check_ok(request)
    if not ok:
        print(f"[{symbol}] ❌ order_check: {reason}")
        return True
    return False


# Helper: round price to broker digits
def round_price_by_digits(symbol, price):
    info = mt5.symbol_info(symbol)
    digits = int(getattr(info, "digits", 5))
    return round(price, digits)

def place_limit_order(symbol, direction, volume, entry_price, sl, tp, expiration_secs=300):
    """
    Place a pending limit order at the intended entry (BUY_LIMIT or SELL_LIMIT).
    expiration_secs: how long the pending order remains active (seconds).
    """
    info = mt5.symbol_info(symbol)
    if info is None:
        print(f"[{symbol}] ❌ No symbol info for limit order")
        return None

    entry_price = float(entry_price)
    sl = float(sl) if sl is not None else 0.0
    tp = float(tp) if tp is not None else 0.0

    # normalize order type
    if direction.lower() == "buy":
        order_type = mt5.ORDER_TYPE_BUY_LIMIT
    else:
        order_type = mt5.ORDER_TYPE_SELL_LIMIT

    request = {
        "action": mt5.TRADE_ACTION_PENDING,
        "symbol": symbol,
        "volume": float(volume),
        "type": order_type,
        "price": round_price_by_digits(symbol, entry_price),
        "sl": round_price_by_digits(symbol, sl),
        "tp": round_price_by_digits(symbol, tp),
        "expiration": int(time.time() + expiration_secs),
        "deviation": 10,
        "magic": ORDER_MAGIC,
        "comment": "Pending entry",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_RETURN,
    }

    print(f"[{symbol}] Placing pending {order_type} @ {request['price']} SL={request['sl']} TP={request['tp']}")
    if _order_check_blocks(request, symbol):
        return None
    res = mt5.order_send(request)
    if res is None:
        print(f"[{symbol}] limit order failed: {mt5.last_error()}")
    else:
        try:
            pprint.pprint(res._asdict())
        except Exception:
            print(f"[{symbol}] limit order result: {res}")
    return res

def place_market_order(symbol, direction, volume, intended_entry, sl, tp,
                       max_entry_slippage_pips=3.0, recalc_sl_after_execution=True):
    """
    Attempt a market order; skip (return None) if current price moved too far from intended_entry.
    If executed, optionally recalc SL/TP vs executed price.
    """
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if info is None or tick is None:
        print(f"[{symbol}] ❌ Missing symbol/tick for market order")
        return None

    pip = get_pip_size(symbol) 
    intended_entry = float(intended_entry)
    current_price = float(tick.ask if direction.lower() == "buy" else tick.bid)
    slip_pips = abs(current_price - intended_entry) / pip


    if slip_pips > max_entry_slippage_pips:
        print(f"[{symbol}] ❌ Entry moved {slip_pips:.2f} pips > max slippage {max_entry_slippage_pips} → not using market")
        return None

    # prepare request using current tick price
    order_type = mt5.ORDER_TYPE_BUY if direction.lower() == "buy" else mt5.ORDER_TYPE_SELL
    req_price = current_price
    # Round SL/TP to digits (they should be meaningful relative to executed price)
    sl = round_price_by_digits(symbol, sl)
    tp = round_price_by_digits(symbol, tp)

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(volume),
        "type": order_type,
        "price": req_price,
        "sl": sl,
        "tp": tp,
        "deviation": 10,
        "magic": ORDER_MAGIC,
        "comment": "Market entry",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC
    }

    print(f"[{symbol}] Sending market order @ {req_price} (intended {intended_entry}) SL={sl} TP={tp}")
    if _order_check_blocks(request, symbol):
        return None
    res = mt5.order_send(request)
    if res is None:
        print(f"[{symbol}] market order failed: {mt5.last_error()}")
        return None

    # if executed, you can inspect executed price and optionally recalc SL/TP
    try:
        r = res._asdict()
    except Exception:
        r = None

    executed_price = None
    if r:
        # some brokers return 'price' or 'deal' fields
        executed_price = r.get("price") or r.get("deal_price") or None

    if executed_price and recalc_sl_after_execution:
        # Recalculate SL/TP relative to executed price to keep distances predictable
        new_sl, new_tp = calculate_sl_tp(executed_price, direction, symbol,
                                         rr=RISK_REWARD, atr_mult=0.08,
                                         df_atr_source=None, max_sl_pips=30)
        # Note: modifying an already executed market order's SL/TP requires a separate request (modify position)
        # For simplicity we print suggestion and leave modification to a separate helper if you want to implement it.
        print(f"[{symbol}] Executed price={executed_price}. Suggested SL={new_sl}, TP={new_tp} (recalc).")
    try:
        pprint.pprint(res._asdict())
    except Exception:
        print(f"[{symbol}] market order result: {res}")
    return res


def place_order(symbol, direction, volume, intended_entry, sl, tp,
                max_entry_slippage_pips=3.0, prefer_limit_if_off_by_pips=1.0,
                pending_expiration=300):
    """
    Wrapper: if intended_entry is *far* from current price -> place limit.
             if near -> place market (if slippage OK).
    prefer_limit_if_off_by_pips: if intended_entry distance > this, use limit.
    """
    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if info is None or tick is None:
        print(f"[{symbol}] ❌ Missing info/tick")
        return None
    
    
    
    pip = get_pip_size(symbol)
    current_price = float(tick.ask if direction.lower() == "buy" else tick.bid)
    dist_pips = abs(current_price - intended_entry) / pip

    # if entry is away from market by more than prefer_limit_if_off_by_pips -> place pending limit
    if dist_pips > prefer_limit_if_off_by_pips:
        # For limit orders, ensure the intended price is on the "correct side" of market.
        # - BUY_LIMIT should be <= current ask
        # - SELL_LIMIT should be >= current bid
        dir_norm = str(direction).lower()
        if (dir_norm == "buy" and float(intended_entry) > current_price) or (dir_norm == "sell" and float(intended_entry) < current_price):
            print(f"[{symbol}] Intended entry is on the wrong side of market for a limit order -> using market instead")
            res = place_market_order(symbol, direction, volume, intended_entry, sl, tp, max_entry_slippage_pips=max_entry_slippage_pips)
            if res is None:
                print(f"[{symbol}] Market fallback failed -> placing pending limit anyway")
                return place_limit_order(symbol, direction, volume, intended_entry, sl, tp, expiration_secs=pending_expiration)
            return res

        print(f"[{symbol}] Entry is {dist_pips:.2f} pips away -> placing pending limit")
        return place_limit_order(symbol, direction, volume, intended_entry, sl, tp, expiration_secs=pending_expiration)

    # otherwise try market with a slippage guard
    res = place_market_order(symbol, direction, volume, intended_entry, sl, tp,
                             max_entry_slippage_pips=max_entry_slippage_pips)
    if res is None:
        # fallback: try pending limit if market not used due to slippage
        print(f"[{symbol}] Market attempt skipped/failed. Falling back to pending limit.")
        return place_limit_order(symbol, direction, volume, intended_entry, sl, tp, expiration_secs=pending_expiration)
    return res


def _simulate_trade_path(df_future: pd.DataFrame, direction: str, entry: float, sl: float, tp: float):
    """
    Walk forward candle-by-candle and decide the earliest exit:
    - SL hit
    - TP hit
    - timeout (close on last candle close)
    Returns (outcome, exit_price, exit_timestamp, rr_realized, bars_held)
    """
    if df_future is None or df_future.empty:
        return "timeout", float(entry), None, 0.0, 0

    risk = abs(float(entry) - float(sl))
    if risk <= 0:
        return "timeout", float(entry), df_future.index[-1], 0.0, len(df_future)

    direction = str(direction).lower()

    for k, (_, row) in enumerate(df_future.iterrows(), start=1):
        high = float(row["high"])
        low = float(row["low"])

        if direction == "buy":
            hit_sl = low <= sl
            hit_tp = high >= tp
            if hit_sl and hit_tp:
                # conservative assumption for intrabar ambiguity
                exit_price = float(sl)
                rr_realized = -1.0
                return "loss", exit_price, row.name, rr_realized, k
            if hit_sl:
                exit_price = float(sl)
                rr_realized = -1.0
                return "loss", exit_price, row.name, rr_realized, k
            if hit_tp:
                exit_price = float(tp)
                rr_realized = (exit_price - float(entry)) / risk
                return "win", exit_price, row.name, rr_realized, k
        else:
            hit_sl = high >= sl
            hit_tp = low <= tp
            if hit_sl and hit_tp:
                exit_price = float(sl)
                rr_realized = -1.0
                return "loss", exit_price, row.name, rr_realized, k
            if hit_sl:
                exit_price = float(sl)
                rr_realized = -1.0
                return "loss", exit_price, row.name, rr_realized, k
            if hit_tp:
                exit_price = float(tp)
                rr_realized = (float(entry) - exit_price) / risk
                return "win", exit_price, row.name, rr_realized, k

    # timeout: close at last available close
    final_close = float(df_future["close"].iloc[-1])
    if direction == "buy":
        rr_realized = (final_close - float(entry)) / risk
    else:
        rr_realized = (float(entry) - final_close) / risk
    return "timeout", final_close, df_future.index[-1], float(rr_realized), len(df_future)


def run_backtest_mode(symbols, entry_tf_name="M5", bars=1500, max_hold_bars=80):
    """
    Lightweight bar-by-bar backtest using current SMC decision logic components.
    Produces per-trade records and aggregate performance metrics.
    """
    print("\n📊 BACKTEST MODE STARTED")
    all_trades = []

    for symbol in symbols:
        print(f"\n[{symbol}] Backtesting...")
        try:
            df_entry = fetch_candles_verbose(symbol, entry_tf_name, bars=bars)
            df_entry = _ensure_df(df_entry, preferred_tf=entry_tf_name)
            df_mtf = fetch_candles_verbose(symbol, ANALYSIS_TFs[0], bars=bars)
            df_mtf = _ensure_df(df_mtf, preferred_tf="M5")
            df_htf = fetch_candles_verbose(symbol, ANALYSIS_TFs[1], bars=bars)
            df_htf = _ensure_df(df_htf, preferred_tf="M15")

            if df_entry is None or df_mtf is None or df_htf is None:
                print(f"[{symbol}] ❌ Missing timeframe data for backtest")
                continue

            i = 220  # warmup window for indicators/structure
            while i < len(df_entry) - 2:
                ts = df_entry.index[i]
                e = df_entry[df_entry.index <= ts].tail(220)
                m = df_mtf[df_mtf.index <= ts].tail(220)
                h = df_htf[df_htf.index <= ts].tail(320)

                if len(e) < 80 or len(m) < 80 or len(h) < 80:
                    i += 1
                    continue

                primary_htf = is_bos(h) or detect_mss(h)
                primary_mtf = is_bos(m) or detect_mss(m)
                if not primary_htf or not primary_mtf or primary_htf != primary_mtf:
                    i += 1
                    continue

                direction = primary_htf
                ok, _ = market_state_ok(symbol, e, direction,
                                        adx_min=18.0,
                                        consolidation_lookback=20,
                                        consolidation_pips=1.5,
                                        req_momentum_consec=2)
                if not ok:
                    i += 1
                    continue

                lg_mtf = detect_liquidity_grab(m, direction)
                fvg_mtf = get_best_fvg(symbol, m, direction, min_gap_size=MIN_VOLATILITY_PIPS.get("M5", 1))
                ob_mtf = detect_order_block(symbol, m, direction, lookback=12, buffer_pips=0.5)
                if not (lg_mtf or fvg_mtf or ob_mtf):
                    i += 1
                    continue

                if ENABLE_PULLBACK:
                    price = float(e["close"].iloc[-1])
                    pullback = pullback_with_confluence(symbol, h, m, direction, price, atr_mult=0.15)
                    if not pullback:
                        i += 1
                        continue
                    if not ltf_has_confirmation(e, direction):
                        i += 1
                        continue

                fvg = fvg_mtf or get_best_fvg(symbol, m, direction)
                ob = ob_mtf or detect_order_block(symbol, m, direction, lookback=12, buffer_pips=2.0)

                if ob:
                    entry = float((ob.high + ob.low) / 2.0)
                    entry_source = "order_block"
                elif fvg:
                    entry = float(fvg["entry"])
                    entry_source = "fvg"
                elif lg_mtf:
                    entry = float(lg_mtf["price"])
                    entry_source = "liquidity_grab"
                else:
                    entry = float(e["close"].iloc[-1])
                    entry_source = "last_close"

                sl, tp = calculate_sl_tp(
                    entry_price=entry,
                    direction=direction,
                    symbol=symbol,
                    rr=RISK_REWARD,
                    atr_mult=0.08,
                    df_atr_source=e,
                    max_sl_pips=30
                )

                future = df_entry.iloc[i + 1:i + 1 + max_hold_bars]
                outcome, exit_price, exit_ts, rr_realized, bars_held = _simulate_trade_path(
                    future, direction, entry, sl, tp
                )

                all_trades.append({
                    "symbol": symbol,
                    "entry_time": ts,
                    "exit_time": exit_ts,
                    "direction": direction,
                    "entry_source": entry_source,
                    "entry": round(entry, 6),
                    "sl": round(float(sl), 6),
                    "tp": round(float(tp), 6),
                    "exit_price": round(float(exit_price), 6),
                    "outcome": outcome,
                    "rr": round(float(rr_realized), 4),
                    "bars_held": int(bars_held),
                })

                # move pointer forward to avoid overlapping entries
                i += max(1, bars_held)
            print(f"[{symbol}] ✅ Backtest complete")
        except Exception as e:
            print(f"[{symbol}] ❌ Backtest exception: {e}")

    if not all_trades:
        print("❌ No backtest trades generated.")
        return None

    bt = pd.DataFrame(all_trades)
    total = len(bt)
    wins = int((bt["outcome"] == "win").sum())
    losses = int((bt["outcome"] == "loss").sum())
    timeouts = int((bt["outcome"] == "timeout").sum())
    win_rate = (wins / total) * 100.0 if total else 0.0
    avg_rr = float(bt["rr"].mean()) if total else 0.0
    expectancy = avg_rr

    pos_sum = float(bt.loc[bt["rr"] > 0, "rr"].sum())
    neg_sum = float(bt.loc[bt["rr"] < 0, "rr"].sum())
    profit_factor = (pos_sum / abs(neg_sum)) if neg_sum < 0 else float("inf")

    equity = bt["rr"].cumsum()
    rolling_peak = equity.cummax()
    drawdown = equity - rolling_peak
    max_drawdown_r = float(drawdown.min()) if not drawdown.empty else 0.0

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(LOG_DIR, f"backtest_results_{stamp}.csv")
    bt.to_csv(out_path, index=False)

    print("\n📈 BACKTEST SUMMARY")
    print(f"Trades: {total} | Wins: {wins} | Losses: {losses} | Timeouts: {timeouts}")
    print(f"Win rate: {win_rate:.2f}%")
    print(f"Average RR (expectancy): {expectancy:.3f}R")
    print(f"Profit factor: {profit_factor:.3f}")
    print(f"Max drawdown: {max_drawdown_r:.3f}R")
    print(f"Saved detailed trades -> {out_path}")
    return bt

# ─── CHART RENDERING ────────────────────────────────────────────────────────────
def plot_signal_chart(df, sig):
    # Accept either DataFrame or dict-of-dataframes (convert if needed)
    if isinstance(df, dict):
        df = _ensure_df(df, preferred_tf=sig.get("entry_tf"))

    if df is None:
        print("❌ plot_signal_chart received None.")
        return None

    if not isinstance(df, pd.DataFrame) or df.empty:
        print(f"❌ plot_signal_chart received invalid/empty DataFrame: type={type(df)} rows={0 if not hasattr(df,'shape') else df.shape[0]}")
        return None
    df = df.tail(50)
    path = None
    try:
        plt.figure(figsize=(10,5))
        for idx,row in df.iterrows():
            pip = get_pip_size(sig['symbol'])
            width = pip * 0.8  # adjust visually
            c = "green" if row.close>=row.open else "red"
            plt.plot([idx,idx],[row.low,row.high],color="black")
            plt.bar(idx, row.close-row.open, bottom=row.open, color=c, width=width)
        plt.axhline(sig["entry"], linestyle="--", label="Entry")
        plt.axhline(sig["sl"], linestyle="--", label="Stop Loss")
        plt.axhline(sig["tp"], linestyle="--", label="Take Profit")
        plt.title(f"{sig['symbol']} {sig['direction']} @ {sig['entry']}")
        plt.legend(); plt.grid(True)
        plt.gca().xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
        plt.xticks(rotation=45)
        path = os.path.join(IMG_DIR, f"{sig['symbol']}_{sig['time'].strftime('%H%M')}.png")
        plt.savefig(path, bbox_inches="tight")
    finally:
        plt.close("all")
    return path

# ─── MAIN LOOP ─────────────────────────────────────────────────────────────────
def main():
    try:
        if not mt5.initialize(#path= MT5_PATH, 
                              login=account, password =Password, server = Server):
            print(f"❌ MT5 init failed | Error: {mt5.last_error()}"); mt5.shutdown()
            return None
        
        if BACKTEST_MODE:
            if BACKTEST_USE_FIB_WALKFORWARD and ENABLE_FIB_PULLBACK_ENGINE:
                try:
                    from bot.fib_backtest import run_fib_walkforward_backtest
                except ImportError as e:
                    print(f"❌ Fib backtest module missing: {e}")
                    return None

                run_fib_walkforward_backtest(
                    SYMBOLS,
                    entry_tf_name="M5",
                    bars=2500,
                    warmup=280,
                    max_hold_bars=80,
                    train_ratio=0.65,
                    resolve_symbol=True,
                )
            else:
                run_backtest_mode(SYMBOLS, entry_tf_name="M5", bars=1500, max_hold_bars=80)
            return None

        if USE_STRUCTURED_LOGGING and BOT_PACKAGE_OK and configure_bot_logging is not None:
            configure_bot_logging(LOG_DIR, jsonl_name="scalping.jsonl")
        _bot_log = get_bot_logger() if BOT_PACKAGE_OK and get_bot_logger else None

        last_signal = {}
        active_management = {}
        intent_store = IntentDedupStore() if BOT_PACKAGE_OK and IntentDedupStore else None
        lifecycle_map: dict = {}
        daily_guard = (
            DailyLossGuard(max_daily_loss_pct=float(MAX_DAILY_LOSS_PCT))
            if BOT_PACKAGE_OK and DailyLossGuard and float(MAX_DAILY_LOSS_PCT) > 0
            else None
        )
        cluster_guard = (
            PortfolioRiskLimits(max_per_cluster=int(CORRELATION_MAX_PER_CLUSTER))
            if BOT_PACKAGE_OK and PortfolioRiskLimits and int(CORRELATION_MAX_PER_CLUSTER) > 0
            else None
        )
        mt5_sess = (
            MT5Session(login=int(account), password=str(Password), server=str(Server), path=MT5_PATH or None)
            if BOT_PACKAGE_OK and MT5Session
            else None
        )
        resolved_symbols = []
        for s in SYMBOLS:
            rs = resolve_mt5_symbol(s)
            if rs:
                resolved_symbols.append(rs)

        print("▶️  Scalping SMC Bot started")
        if BOT_PACKAGE_OK and SymbolLifecycle:
            for rs in resolved_symbols:
                lifecycle_map.setdefault(rs, SymbolLifecycle(rs))
            try:
                reconcile_lifecycle_map(
                    symbols=resolved_symbols,
                    lifecycle_map=lifecycle_map,
                    active_management=active_management,
                    magic=ORDER_MAGIC,
                )
            except Exception as e:
                print(f"⚠️ initial lifecycle reconcile error: {e}")
        
        # while True:
        #     for symbol in SYMBOLS:
        #         try:
        #             sig = detect_signal(symbol, get_session_token)
        while True:
            loop_t0 = time.time()
            # Keep management map lean and avoid stale thread entries.
            active_management = {
                k: t for k, t in active_management.items()
                if not hasattr(t, "is_alive") or t.is_alive()
            }
            if mt5_sess is not None:
                if not mt5_sess.ping():
                    print("⚠️ MT5 ping failed — attempting reconnect…")
                    if not mt5_sess.ensure():
                        print("❌ MT5 reconnect failed; sleeping…")
                        time.sleep(min(60, POLL_INTERVAL_SECS * 2))
                        continue
                mt5_sess.touch_ok()

            if daily_guard is not None:
                ok_dd, dd_reason = daily_guard.allows_new_trade()
                if not ok_dd:
                    print(f"🛑 Daily risk guard: {dd_reason} — skipping scan cycle")
                    time.sleep(POLL_INTERVAL_SECS)
                    continue

            # obtain (and cache) Myfxbook session token once per cycle
            session_token = None
            try:
                session_token = get_session_token(EMAIL, PASSWORD)
            except Exception:
                session_token = None

            if BOT_PACKAGE_OK and lifecycle_map:
                try:
                    reconcile_lifecycle_map(
                        symbols=list(lifecycle_map.keys()),
                        lifecycle_map=lifecycle_map,
                        active_management=active_management,
                        magic=ORDER_MAGIC,
                    )
                except Exception as e:
                    print(f"⚠️ lifecycle reconcile error: {e}")

            for symbol in SYMBOLS:
                try:
                    sym = resolve_mt5_symbol(symbol)
                    if not sym:
                        print(f"[{symbol}] ⏭️ Broker symbol not found (tried base + common suffixes)")
                        continue
                    if symbol_has_active_magic_exposure(sym, ORDER_MAGIC):
                        print(f"[{sym}] ⏭️ Already have open/pending with magic {ORDER_MAGIC}")
                        continue

                    # pass token (string or None) — detect_signal tolerates None
                    sig = detect_signal(sym, session_token, backtest_mode=BACKTEST_MODE)

                    # No signal — skip cleanly
                    if not sig:
                        # optional: print(f"[{symbol}] no signal")
                        continue

                    iid = sig.get("intent_id")
                    if intent_store is not None and iid and intent_store.already_executed(iid):
                        print(f"[{sym}] ⏭️ intent already executed: {iid}")
                        continue

                    # Skip if we've already sent the exact same signal (legacy fallback)
                    if sig == last_signal.get(sym):
                        continue

                    if cluster_guard is not None:
                        ok_c, c_reason = cluster_guard.allows_new_on_symbol(sym, ORDER_MAGIC)
                        if not ok_c:
                            print(f"[{sym}] ⏭️ correlation / cluster cap: {c_reason}")
                            continue

                    lc = lifecycle_map.setdefault(sym, SymbolLifecycle(sym)) if BOT_PACKAGE_OK and SymbolLifecycle else None
                    if lc is not None and iid:
                        lc.mark_signal(iid)

                    # Prepare chart and optionally execute (disabled in backtest mode)
                    df_chart = fetch_candles_verbose(sym, ENTRY_TF, 50)
                    img = plot_signal_chart(df_chart, sig)
                    if BACKTEST_MODE:
                        print(f"[{sym}] BACKTEST_MODE: signal generated, no telegram/order execution")
                    else:
                        msg = (
                            f"*SCALPING SIGNAL*\n"
                            f"{sig['symbol']} | *{sig['direction']}*\n"
                            f"Entry: `{sig['entry']}`  SL: `{sig['sl']}`  TP: `{sig['tp']}`\n"
                            f"Time: {sig['time'] if sig.get('time') is not None else 'N/A'}\n"
                            f"RR: {RISK_REWARD}:1"
                        )
                        telegram_sent = send_telegram_message(msg, img)

                        # Auto place order (wrapper will handle limit vs market)
                        volume = float(sig.get("volume", 0.1) or 0.1)
                        order_result = place_order(
                            sym,
                            sig['direction'],
                            volume,
                            sig['entry'],
                            sig['sl'],
                            sig['tp'],
                            max_entry_slippage_pips=3.0,
                            prefer_limit_if_off_by_pips=1.0,
                            pending_expiration=300
                        )

                        # Robustly inspect the result (order_result can be None / dict / mt5 object)
                        order_accepted = False
                        retcode = None
                        order_ticket = None
                        deal_ticket = None
                        if order_result is None:
                            print(f"[{sym}] Order not placed (place_order returned None).")
                        else:
                            if isinstance(order_result, dict):
                                retcode = order_result.get("retcode", None)
                                order_accepted = bool(order_result.get("accepted", False))
                                order_ticket = order_result.get("order_ticket") or order_result.get("ticket")
                                deal_ticket = order_result.get("deal_ticket")
                            else:
                                try:
                                    r = order_result._asdict()
                                    retcode = r.get("retcode", None)
                                    order_ticket = r.get("order", None)
                                    deal_ticket = r.get("deal", None)
                                except Exception:
                                    retcode = getattr(order_result, "retcode", None)
                                    order_ticket = getattr(order_result, "order", None)
                                    deal_ticket = getattr(order_result, "deal", None)
                                # DONE => filled/accepted for deals, PLACED => pending accepted
                                retcode_done = getattr(mt5, "TRADE_RETCODE_DONE", None)
                                retcode_placed = getattr(mt5, "TRADE_RETCODE_PLACED", None)
                                order_accepted = (retcode is not None) and (
                                    retcode == retcode_done or (retcode_placed is not None and retcode == retcode_placed)
                                )

                            if order_accepted:
                                print(f"[{sym}] order accepted (retcode={retcode}): {sig['direction']} @ {sig['entry']}")
                            else:
                                print(f"[{sym}] order not accepted (retcode={retcode}):")
                                pprint.pprint(order_result)

                        # Best-effort ATR for trailing management
                        atr_df = _ensure_df(df_chart, preferred_tf=sig.get("entry_tf"))
                        atr_value = None
                        try:
                            if atr_df is not None:
                                atr_value = get_atr(atr_df, period=14)
                        except Exception:
                            atr_value = None
                        if atr_value is None or atr_value <= 0:
                            # Reconstruct ATR-ish value from the SL distance you chose in calculate_sl_tp.
                            atr_value = abs(float(sig["entry"]) - float(sig["sl"])) / 0.08

                        entry_source = sig.get("entry_source", "unknown")

                        # Write an operational log row right after acceptance attempt.
                        _append_live_event({
                            "time_utc": datetime.now(timezone.utc).isoformat(),
                            "symbol": sym,
                            "direction": sig["direction"],
                            "entry": sig["entry"],
                            "sl": sig["sl"],
                            "tp": sig["tp"],
                            "entry_source": entry_source,
                            "telegram_sent": telegram_sent if not BACKTEST_MODE else None,
                            "order_retcode": retcode if order_result is not None else None,
                            "order_accepted": order_accepted,
                            "management_started": False,
                            "profit_estimate": None,
                            "note": "order_accepted_check",
                        })

                        # If accepted, start trade management in background.
                        if order_accepted:
                            if lc is not None and order_ticket:
                                lc.mark_pending(int(order_ticket))
                            thread_key = f"{sym}:{sig['direction']}:{sig['entry']}:{sig.get('time')}"
                            t = active_management.get(thread_key)
                            if t is None or (hasattr(t, "is_alive") and not t.is_alive()):
                                t = threading.Thread(
                                    target=_wait_for_position_and_manage,
                                    kwargs={
                                        "symbol": sym,
                                        "direction": sig["direction"],
                                        "intended_entry": float(sig["entry"]),
                                        "sl": float(sig["sl"]),
                                        "tp": float(sig["tp"]),
                                        "atr_value": atr_value,
                                        "entry_source": entry_source,
                                        "order_ticket": int(order_ticket) if order_ticket else None,
                                        "deal_ticket": int(deal_ticket) if deal_ticket else None,
                                        "lifecycle": lc,
                                        "expected_volume": float(volume),
                                    },
                                    daemon=True,
                                )
                                active_management[thread_key] = t
                                t.start()
                                _append_live_event({
                                    "time_utc": datetime.now(timezone.utc).isoformat(),
                                    "symbol": sym,
                                    "direction": sig["direction"],
                                    "entry": sig["entry"],
                                    "sl": sig["sl"],
                                    "tp": sig["tp"],
                                    "entry_source": entry_source,
                                    "telegram_sent": telegram_sent,
                                    "order_retcode": retcode,
                                    "order_accepted": True,
                                    "management_started": True,
                                    "profit_estimate": None,
                                    "note": "management_thread_started",
                                })

                            # store last signal (so duplicates are filtered) ONLY if broker accepted it
                            last_signal[sym] = sig
                            if intent_store is not None and iid:
                                intent_store.record_executed(iid)
                        elif lc is not None:
                            lc.mark_flat()

                    # If we reached here and order wasn't accepted, keep last_signal[sym] unchanged.

                    # Print a safe timestamp (guard if sig['time'] is None)
                    t = sig.get("time")
                    try:
                        time_str = t.strftime("%Y-%m-%d %H:%M") if hasattr(t, "strftime") else str(t)
                    except Exception:
                        time_str = str(t)
                    print(f"✅ Sent signal for {sym} at {time_str}")

                except Exception as e:
                    print(f"[{symbol}] Exception in main loop: {e}")
                    import traceback; traceback.print_exc()
                    if _bot_log is not None:
                        _bot_log.exception("main loop symbol=%s", symbol)

            elapsed = time.time() - loop_t0
            if _bot_log is not None:
                _bot_log.info("scan_cycle_complete secs=%.2f symbols=%s", elapsed, len(SYMBOLS))
            if elapsed > float(HEALTH_STALE_SECS):
                print(f"⚠️ Health: full scan cycle took {elapsed:.0f}s (> HEALTH_STALE_SECS={HEALTH_STALE_SECS})")

            time.sleep(POLL_INTERVAL_SECS)
    except KeyboardInterrupt:
        print("👋 Received KeyboardInterrupt — shutting down")
    except Exception as e:
        print(f"Fatal exception in main: {e}")
    finally:
        try:
            mt5.shutdown()
            print("✅ mt5.shutdown() called")
        except Exception:
            pass

if __name__ == "__main__":
    main()
