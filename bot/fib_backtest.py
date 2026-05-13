"""
Walk-forward / out-of-sample backtest for the fib pullback engine.
Uses the same evaluation path as live: fractals, ADX, M15 bias, closed bar in zone, momentum, SL/TP clamp.
"""
from __future__ import annotations

import os
from datetime import datetime

import pandas as pd


def _summarize_trades(bt: pd.DataFrame, label: str) -> dict:
    if bt is None or bt.empty:
        return {"label": label, "trades": 0}
    total = len(bt)
    wins = int((bt["outcome"] == "win").sum())
    losses = int((bt["outcome"] == "loss").sum())
    timeouts = int((bt["outcome"] == "timeout").sum())
    win_rate = (wins / total) * 100.0 if total else 0.0
    expectancy_r = float(bt["rr"].mean()) if total else 0.0
    pos_sum = float(bt.loc[bt["rr"] > 0, "rr"].sum())
    neg_sum = float(bt.loc[bt["rr"] < 0, "rr"].sum())
    profit_factor = (pos_sum / abs(neg_sum)) if neg_sum < 0 else float("inf")
    equity = bt["rr"].cumsum()
    rolling_peak = equity.cummax()
    drawdown = equity - rolling_peak
    max_dd_r = float(drawdown.min()) if not drawdown.empty else 0.0
    bars_in_mkt = int(bt["bars_held"].sum()) if "bars_held" in bt.columns else 0
    return {
        "label": label,
        "trades": total,
        "wins": wins,
        "losses": losses,
        "timeouts": timeouts,
        "win_rate_pct": win_rate,
        "expectancy_r": expectancy_r,
        "profit_factor": profit_factor,
        "max_drawdown_r": max_dd_r,
        "bars_in_market": bars_in_mkt,
    }


def run_fib_walkforward_backtest(
    symbols: list[str],
    entry_tf_name: str = "M5",
    bars: int = 2500,
    warmup: int = 280,
    max_hold_bars: int = 80,
    train_ratio: float = 0.65,
    resolve_symbol: bool = True,
) -> pd.DataFrame | None:
    """
    For each symbol: fetch M1/M5 entry (per entry_tf_name), M5, M15; walk entry bars;
    call trading.evaluate_fib_pullback_historical on history slices; simulate exits in R.
    Splits trades into in-sample (first train_ratio of time) and OOS remainder; prints both summaries.
    """
    import trading as tr

    all_rows: list[dict] = []
    swing_lb = tr.FIB_SWING_LOOKBACK if tr.FIB_SWING_LOOKBACK is not None else tr.PULLBACK_LOOKBACK
    use_m15_swing = str(tr.FIB_SWING_TIMEFRAME).upper() == "M15"

    for cfg_sym in symbols:
        sym = tr.resolve_mt5_symbol(cfg_sym) if resolve_symbol else cfg_sym
        if not sym:
            print(f"[{cfg_sym}] skip — symbol not on broker")
            continue
        print(f"\n[FIB BT] {sym} fetching {bars} bars...")
        try:
            df_entry = tr._ensure_df(
                tr.fetch_candles_verbose(sym, entry_tf_name, bars=bars),
                preferred_tf=entry_tf_name,
            )
            df_m5 = tr._ensure_df(tr.fetch_candles_verbose(sym, "M5", bars=bars), preferred_tf="M5")
            df_m15 = tr._ensure_df(tr.fetch_candles_verbose(sym, "M15", bars=bars), preferred_tf="M15")
        except Exception as e:
            print(f"[{sym}] fetch error: {e}")
            continue

        if df_entry is None or df_m5 is None or (df_m15 is None and tr.FIB_REQUIRE_M15_BIAS):
            print(f"[{sym}] missing OHLC data")
            continue
        if df_m15 is None:
            df_m15 = df_m5.copy()

        n = len(df_entry)
        if n < warmup + 10:
            print(f"[{sym}] too few entry bars")
            continue

        split_i = int(n * float(train_ratio))
        split_ts = df_entry.index[min(split_i, n - 1)]

        i = warmup
        while i < n - 2:
            ts = df_entry.index[i]
            phase = "IS" if ts <= split_ts else "OOS"

            df_e = df_entry[df_entry.index <= ts]
            df5 = df_m5[df_m5.index <= ts]
            df15 = df_m15[df_m15.index <= ts]
            df_swing = df15 if use_m15_swing else df5

            if len(df_e) < 50 or len(df5) < swing_lb + 5 or len(df_swing) < swing_lb + 5:
                i += 1
                continue

            sig = tr.evaluate_fib_pullback_historical(
                sym,
                df_e,
                entry_tf_name,
                df5,
                df15,
                df_swing,
                int(swing_lb),
                backtest_mode=True,
                quiet=True,
                skip_volatility=False,
                include_volume=False,
            )
            if not sig:
                i += 1
                continue

            direction = sig["direction"]
            entry = float(sig["entry"])
            sl = float(sig["sl"])
            tp = float(sig["tp"])
            future = df_entry.iloc[i + 1 : i + 1 + max_hold_bars]
            outcome, exit_price, exit_ts, rr_realized, bars_held = tr._simulate_trade_path(
                future, direction, entry, sl, tp
            )

            all_rows.append(
                {
                    "symbol": sym,
                    "phase": phase,
                    "entry_time": ts,
                    "exit_time": exit_ts,
                    "direction": direction,
                    "entry": round(entry, 6),
                    "sl": round(sl, 6),
                    "tp": round(tp, 6),
                    "exit_price": round(float(exit_price), 6),
                    "outcome": outcome,
                    "rr": round(float(rr_realized), 4),
                    "bars_held": int(bars_held),
                }
            )
            i += max(1, bars_held)

        print(f"[{sym}] fib walk-forward slice done")

    if not all_rows:
        print("❌ No fib backtest trades.")
        return None

    bt = pd.DataFrame(all_rows)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(tr.LOG_DIR, f"fib_walkforward_{stamp}.csv")
    bt.to_csv(out_path, index=False)

    is_bt = bt[bt["phase"] == "IS"]
    oos_bt = bt[bt["phase"] == "OOS"]

    print("\n=== FIB WALK-FORWARD SUMMARY ===")
    print(_summarize_trades(is_bt, "IN_SAMPLE"))
    print(_summarize_trades(oos_bt, "OUT_OF_SAMPLE"))
    print(_summarize_trades(bt, "ALL"))

    if not is_bt.empty and not oos_bt.empty:
        is_bars = int(is_bt["bars_held"].sum())
        oos_bars = int(oos_bt["bars_held"].sum())
        print(f"time_in_market bars IS={is_bars} OOS={oos_bars}")

    print(f"Saved -> {out_path}")
    return bt
