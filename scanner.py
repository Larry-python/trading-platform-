from __future__ import annotations
import os
import requests
from datetime import datetime, timezone
import pandas as pd
import MetaTrader5 as mt5
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Global cache for Myfxbook session
SESSION_TOKEN = None
SESSION_CREATED_AT = None
SESSION_TTL_MINUTES = 20

# Import configurations from config.py
from config import (
    ENTRY_TF, MAX_SPREAD_PIPS, MAX_CRYPTO_SPREAD_PCT, COMMODITY_MAX_SPREAD_PIPS,
    CRYPTO_SYMBOLs, COMMODITY_SYMBOLS, NEWS_WINDOW_MINS, EMAIL, PASSWORD
)

def _is_dummy_or_missing(value: str | None) -> bool:
    """Check if a value is missing or placeholder."""
    if value is None:
        return True
    v = str(value).strip()
    if not v:
        return True
    vl = v.lower()
    if "dummy" in vl:
        return True
    if "telegram" not in vl and len(v) < 20:
        return True
    return False

def get_entry_df(symbol, bars=200):
    """
    Loops through ENTRY_TF (M1, M5) and returns first valid (tf_name, df).
    This no longer calls detect_signal (which should run the full flow).
    """
    for tf_name, tf_const in ENTRY_TF.items():
        df = fetch_candles_verbose(symbol, tf_name, bars)
        if df is None or not isinstance(df, pd.DataFrame) or df.empty:
            continue
        # basic sanity checks
        if all(col in df.columns for col in ("open", "high", "low", "close")) and len(df) > 10:
            return tf_name, df
    return None, None

def fetch_candles_verbose(symbol, timeframes, bars=200):
    """Fetch candle data for given timeframes."""
    try:
        # local helper maps (safe and small)
        name_to_const = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "H1": mt5.TIMEFRAME_H1,
        }
        const_to_name = {v: k for k, v in name_to_const.items()}

        # normalize input into list of (tf_name, tf_const)
        pairs = []
        if isinstance(timeframes, dict):
            # preserve dict keys (e.g. ENTRY_TF)
            for k, v in timeframes.items():
                pairs.append((str(k), int(v)))
        elif isinstance(timeframes, (list, tuple)):
            for t in timeframes:
                if isinstance(t, dict):
                    for k, v in t.items():
                        pairs.append((str(k), int(v)))
                elif isinstance(t, str):
                    c = name_to_const.get(t.upper())
                    if c is None:
                        raise ValueError(f"Unknown timeframe name: {t}")
                    pairs.append((t.upper(), int(c)))
                elif isinstance(t, int):
                    pairs.append((const_to_name.get(int(t), str(t)), int(t)))
                else:
                    raise ValueError(f"Unsupported timeframe type in list: {type(t)}")
        else:
            # single item
            t = timeframes
            if isinstance(t, dict):
                for k, v in t.items():
                    pairs.append((str(k), int(v)))
            elif isinstance(t, str):
                c = name_to_const.get(t.upper())
                if c is None:
                    raise ValueError(f"Unknown timeframe name: {t}")
                pairs.append((t.upper(), int(c)))
            elif isinstance(t, int):
                pairs.append((const_to_name.get(int(t), str(t)), int(t)))
            else:
                raise ValueError(f"Unsupported timeframe type: {type(t)}")

        dfs = {}
        for tf_name, tf_const in pairs:
            print(f"[{symbol}] fetch_candles_verbose: timeframe={tf_name} bars={bars}")

            # symbol metadata
            info = mt5.symbol_info(symbol)
            if info is None:
                print(f"[{symbol}] ❌ symbol_info() returned None. Check symbol name & Market Watch.")
                continue

            if not getattr(info, "visible", True):
                try:
                    mt5.symbol_select(symbol, True)
                except Exception as e:
                    print(f"[{symbol}] ❌ Failed to select symbol: {e}")
                    continue

            print(f"[{symbol}] symbol_info: visible={info.visible} point={info.point} digits={info.digits} trade_stops_level={info.trade_stops_level}")
            try:
                selected = mt5.symbol_select(symbol, True)
            except Exception as e:
                print(f"[{symbol}] ❌ Failed to select symbol: {e}")
                continue
            print(f"[{symbol}] symbol_select -> {selected} | last_error={mt5.last_error()}")

            try:
                rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, bars)
            except Exception as e:
                print(f"[{symbol}] ❌ Failed to fetch rates: {e} | last_error={mt5.last_error()}")
                continue

            print(f"[{symbol}] copy_rates_from_pos returned type={type(rates)}")

            if rates is None or isinstance(rates, int):
                print(f"[{symbol}] ❌ Failed to fetch rates for {tf_name} | returned={rates} | last_error={mt5.last_error()}")
                continue

            df = pd.DataFrame(rates)
            if df.empty or 'time' not in df.columns:
                print(f"[{symbol}] ❌ Dataframe invalid for {tf_name}: empty={df.empty} cols={list(df.columns)}")
                continue

            df['time'] = pd.to_datetime(df['time'], unit='s')
            df = df.set_index('time')
            dfs[tf_name] = df

        if len(dfs) == 0:
            return None
        if len(dfs) == 1:
            # if only one timeframe requested, return single DataFrame (backwards compatible)
            return next(iter(dfs.values()))
        return dfs

    except Exception as e:
        print(f"[{symbol}] Exception in fetch_candles_verbose: {e} | last_error={mt5.last_error()}")
        import traceback; traceback.print_exc()
        return None

def _ensure_df(result, preferred_tf=None):
    """
    Ensure we return a pandas.DataFrame from fetch_candles_verbose output.
    - If result is DataFrame -> return it.
    - If result is dict -> try preferred_tf first, then first non-empty DF, then first DF.
    - Otherwise return None.
    """
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        return result
    if isinstance(result, dict):
        # try preferred key first
        if preferred_tf and preferred_tf in result:
            cand = result[preferred_tf]
            if isinstance(cand, pd.DataFrame):
                return cand
        # first non-empty df
        for v in result.values():
            if isinstance(v, pd.DataFrame) and not v.empty:
                return v
        # fallback to first df (even if empty)
        for v in result.values():
            if isinstance(v, pd.DataFrame):
                return v
    return None

def resolve_mt5_symbol(config_name: str) -> str | None:
    """
    Map a configured symbol (e.g. EURUSD) to the broker's actual name (EURUSD.m, etc.).
    Returns None if no tradable match exists.
    """
    raw = str(config_name).strip()
    if not raw:
        return None
    candidates = [raw, f"{raw}.m", f"{raw}.i", f"{raw}m", f"{raw}-m"]
    for c in candidates:
        try:
            info = mt5.symbol_info(c)
            if info is not None:
                mt5.symbol_select(c, True)
                return c
        except Exception as e:
            print(f"❌ Error checking symbol {c}: {e}")
            continue
    nu = _base_symbol(raw)
    try:
        syms = mt5.symbols_get()
    except Exception as e:
        print(f"❌ Error getting symbols list: {e}")
        return None
    if syms:
        for s in syms:
            name = getattr(s, "name", None) or str(s)
            if not name:
                continue
            bn = _base_symbol(name)
            if bn == nu:
                try:
                    if mt5.symbol_info(name) is not None:
                        mt5.symbol_select(name, True)
                        return name
                except Exception as e:
                    print(f"❌ Error checking symbol {name}: {e}")
                    continue
    return None

def symbol_has_active_magic_exposure(symbol: str, magic: int) -> bool:
    """True if there is an open position or pending order on symbol with this magic."""
    try:
        positions = mt5.positions_get(symbol=symbol)
    except TypeError:
        positions = mt5.positions_get()
    if positions:
        for p in positions:
            if getattr(p, "symbol", None) != symbol:
                continue
            if int(getattr(p, "magic", -1)) == int(magic):
                return True
    try:
        orders = mt5.orders_get(symbol=symbol)
    except TypeError:
        orders = mt5.orders_get()
    if orders:
        for o in orders:
            if getattr(o, "symbol", None) != symbol:
                continue
            if int(getattr(o, "magic", -1)) == int(magic):
                return True
    return False

def is_weekend():
    now = datetime.now(timezone.utc)
    return now.weekday() == 5 or now.weekday() == 6  # 5 = Saturday, 6 = Sunday

def is_weekday():
    now = datetime.now(timezone.utc)
    return now.weekday() < 5  # Monday to Friday only

def in_trading_session():
    now = datetime.now(timezone.utc).time()
    
    # Define trading sessions in UTC
    asian_start = datetime.strptime("21:00", "%H:%M").time()
    asian_end   = datetime.strptime("07:00", "%H:%M").time()
    
    london_start = datetime.strptime("07:00", "%H:%M").time()
    london_end   = datetime.strptime("16:00", "%H:%M").time()
    
    ny_start = datetime.strptime("12:00", "%H:%M").time()
    ny_end   = datetime.strptime("21:00", "%H:%M").time()

    # Handle Asian session overnight range
    in_asian = now >= asian_start or now <= asian_end
    in_london = london_start <= now <= london_end
    in_ny = ny_start <= now <= ny_end

    print(f"Now (UTC): {now} | Asian: {in_asian}, London: {in_london}, NY: {in_ny}")

    return in_asian or in_london or in_ny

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
    except requests.exceptions.RequestException as e:
        print(f"❌ Network error getting Myfxbook session token: {e}")
        return None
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
    except requests.exceptions.RequestException as e:
        print(f"❌ Network error fetching news API: {e} — continuing without news filter")
        return False
    except Exception as e:
        print(f"❌ News API fetch error: {e} — continuing without news filter")
        return False

    now = datetime.now(timezone.utc)

    for event in data.get("calendar", []):
        impact = event.get("impact", "").lower()
        curr = event.get("currency", "").upper()
        time_str = event.get("date", "")

        # only high-impact events
        if "high" not in impact:
            continue

        try:
            event_time = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except Exception:
            continue

        mins_to_event = (event_time - now).total_seconds() / 60

        if curr in symbol.upper() and 0 <= mins_to_event <= NEWS_WINDOW_MINS:
            print(f"⚠️ High-impact news on {curr} in {mins_to_event:.1f} mins — blocking trade.")
            return True

    return False

def pips_from_price_delta(symbol, info, price_delta):
    """
    Use broker info.point when valid; otherwise fall back to legacy multipliers
    so behavior matches your original code.
    """
    if info is None:
        raise ValueError("symbol info required")
    point = getattr(info, "point", None)
    if point and point != 0:
        return float(price_delta) / float(point)

    # Legacy fallback (preserve prior behaviour)
    s = symbol.upper()
    # crypto fallback: return an approximate 'pip' as percent-of-price
    if symbol_matches_list(symbol, CRYPTO_SYMBOLs):
        bid = getattr(info, "bid", None) or 1.0
        return (float(price_delta) / max(float(bid), 1e-9)) * 100
    if "JPY" in s or "JPYM" in s:
        return float(price_delta) * 100
    if s.startswith(("XAU", "XAG")):
        return float(price_delta) * 100
    # default FX fallback (4-decimal like behaviour)
    return float(price_delta) * 10000

def spread_ok(symbol):
    """
    Compatibility-safe spread check:
    - Uses info.point if present
    - Falls back to legacy multipliers otherwise
    - Keeps your MAX_SPREAD_PIPS value exactly
    - Uses percent check for crypto (unchanged)
    """
    try:
        tick = mt5.symbol_info_tick(symbol)
        info = mt5.symbol_info(symbol)
    except Exception as e:
        print(f"[{symbol}] ❌ Error getting symbol info/tick: {e}")
        return False

    if tick is None:
        print(f"[{symbol}] ❌ No tick data")
        return False
    if info is None:
        print(f"[{symbol}] ❌ No symbol info")
        return False

    if not getattr(info, "visible", True):
        try:
            mt5.symbol_select(symbol)
        except Exception as e:
            print(f"[{symbol}] ❌ Failed to select symbol: {e}")
            return False
        print(f"[{symbol}] ➕ Added to Market Watch")

    raw_spread = float(tick.ask - tick.bid)

    # compute pip spread safely (fallback inside function)
    try:
        pip_spread = pips_from_price_delta(symbol, info, raw_spread)
    except Exception as e:
        print(f"[{symbol}] ⚠️ pips conversion fallback due to: {e}")
        # fallback multipliers to avoid crash
        s = symbol.upper()
        if "JPY" in s or "JPYM" in s:
            pip_spread = raw_spread * 100
        elif symbol_matches_list(s, COMMODITY_SYMBOLS):
            pip_spread = raw_spread * 100
        else:
            pip_spread = raw_spread * 10000

    # Crypto: percentage check (keep your original behavior)
    if symbol_matches_list(symbol, CRYPTO_SYMBOLs):
        crypto_pct = (raw_spread / max(tick.bid, 1e-9)) * 100
        print(f"[{symbol}] ⚠️ Crypto spread: {crypto_pct:.4f}% (pips={pip_spread:.2f})")
        return crypto_pct <= MAX_CRYPTO_SPREAD_PCT
    
    if symbol_matches_list(symbol, COMMODITY_SYMBOLS):
        print(f"[{symbol}] ⚠️ Commodity spread: {pip_spread:.2f} pips (raw={raw_spread:.5f})")
        return pip_spread <= COMMODITY_MAX_SPREAD_PIPS

    # Use your MAX_SPREAD_PIPS exactly (no automatic changes)
    print(f"[{symbol}] Spread check → {raw_spread:.8f} ({pip_spread:.2f} pips), MaxAllowed: {MAX_SPREAD_PIPS:.2f} pips")
    return pip_spread <= MAX_SPREAD_PIPS

def volatility_ok(symbol, df, lookback=20, lower_mult=0.10, upper_mult=3.0, use_atr=False):
    """
    Adaptive volatility check:
      - Accept when last_range is within [avg*lower_mult, avg*upper_mult].
      - If use_atr=True uses ATR(lookback) as the avg measure.
    Returns True if volatility is acceptable, False otherwise.
    """
    try:
        info = mt5.symbol_info(symbol)
    except Exception as e:
        print(f"[{symbol}] ❌ Error getting symbol info: {e}")
        return False
    if not info:
        print(f"[{symbol}] ❌ No symbol info | Error: {mt5.last_error()}")
        return False
    if not info.visible:
        try:
            mt5.symbol_select(symbol)
        except Exception as e:
            print(f"[{symbol}] ❌ Failed to select symbol: {e}")
            return False
        print(f"[{symbol}] ➕ Added to Market Watch")

    pip_value = getattr(info, "point", None)
    if not pip_value or pip_value == 0:
        print(f"[{symbol}] ⚠️ Invalid point size: {pip_value}")
        return False

    if len(df) < lookback + 1:
        print(f"[{symbol}] ⚠️ Not enough candles for volatility check (need {lookback+1}, got {len(df)})")
        return False

    # compute pip ranges
    raw_ranges = df['high'] - df['low']
    pip_ranges = raw_ranges / pip_value

    # last range (in pips)
    last_range = float(pip_ranges.iloc[-1])

    if use_atr:
        tr1 = df['high'] - df['low']
        tr2 = (df['high'] - df['close'].shift(1)).abs()
        tr3 = (df['low'] - df['close'].shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        avg_range = float(tr.rolling(lookback).mean().iloc[-1] / pip_value)
    else:
        avg_range = float(pip_ranges.rolling(lookback).mean().iloc[-1])

    if pd.isna(avg_range) or avg_range <= 0:
        print(f"[{symbol}] ⚠️ Average range invalid (avg_range={avg_range}). Skipping volatility check.")
        return False

    lower_thresh = avg_range * lower_mult
    upper_thresh = avg_range * upper_mult

    print(f"[{symbol}] Last = {last_range:.2f} pips | Avg({lookback}) = {avg_range:.2f} pips -> "
          f"AcceptRange=[{lower_thresh:.2f}, {upper_thresh:.2f}]")

    if last_range < lower_thresh:
        print(f"[{symbol}] ❌ Skipped: volatility too LOW (last {last_range:.2f} < lower {lower_thresh:.2f})")
        return False
    if last_range > upper_thresh:
        print(f"[{symbol}] ❌ Skipped: volatility too HIGH (last {last_range:.2f} > upper {upper_thresh:.2f})")
        return False

    # all good
    return True

def _base_symbol(sym: str) -> str:
    return str(sym).upper().split(".")[0].strip()

def symbol_matches_list(sym: str, lst: list) -> bool:
    b = _base_symbol(sym)
    return any(_base_symbol(x) == b for x in lst)

def get_symbol_group(symbol):
    """Determine symbol group for momentum rules."""
    if symbol_matches_list(symbol, CRYPTO_SYMBOLs):
        return "CRYPTO"
    elif symbol_matches_list(symbol, COMMODITY_SYMBOLS):
        return "COMMODITY"
    else:
        return "FOREX"