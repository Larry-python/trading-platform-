"""
Data fetching and MT5 connection utilities for the scalping bot.
"""

from __future__ import annotations

import pandas as pd
import MetaTrader5 as mt5
from datetime import datetime
import numpy as np


def fetch_candles_verbose(symbol, timeframes, bars=200):
    """
    Fetch OHLC data from MT5 for given symbol and timeframes.
    Returns DataFrame or dict of DataFrames.
    """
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
                mt5.symbol_select(symbol, True)

            print(f"[{symbol}] symbol_info: visible={info.visible} point={info.point} digits={info.digits} trade_stops_level={info.trade_stops_level}")
            selected = mt5.symbol_select(symbol, True)
            print(f"[{symbol}] symbol_select -> {selected} | last_error={mt5.last_error()}")

            rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, bars)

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
        import traceback
        traceback.print_exc()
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
        info = mt5.symbol_info(c)
        if info is not None:
            mt5.symbol_select(c, True)
            return c
    nu = _base_symbol(raw)
    syms = mt5.symbols_get()
    if syms:
        for s in syms:
            name = getattr(s, "name", None) or str(s)
            if not name:
                continue
            bn = _base_symbol(name)
            if bn == nu and mt5.symbol_info(name) is not None:
                mt5.symbol_select(name, True)
                return name
    return None


def _base_symbol(sym: str) -> str:
    return str(sym).upper().split(".")[0].strip()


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