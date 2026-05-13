from __future__ import annotations
import time
import pprint
import MetaTrader5 as mt5
from datetime import datetime
import pandas as pd
import numpy as np

# Import configurations and utilities
from config import ORDER_MAGIC, USE_ORDER_CHECK_BEFORE_SEND, BOT_PACKAGE_OK, order_check_ok, RISK_REWARD

def _order_check_blocks(request: dict, symbol: str) -> bool:
    """True => do not send (order_check failed or disabled)."""
    if not USE_ORDER_CHECK_BEFORE_SEND or not BOT_PACKAGE_OK or order_check_ok is None:
        return False
    ok, reason = order_check_ok(request)
    if not ok:
        print(f"[{symbol}] ❌ order_check: {reason}")
        return True
    return False

def round_price_by_digits(symbol, price):
    try:
        info = mt5.symbol_info(symbol)
        digits = int(getattr(info, "digits", 5))
    except Exception as e:
        print(f"[{symbol}] ❌ Error getting symbol info for rounding: {e}")
        digits = 5
    return round(price, digits)

def place_limit_order(symbol, direction, volume, entry_price, sl, tp, expiration_secs=300):
    """
    Place a pending limit order at the intended entry (BUY_LIMIT or SELL_LIMIT).
    expiration_secs: how long the pending order remains active (seconds).
    """
    try:
        info = mt5.symbol_info(symbol)
    except Exception as e:
        print(f"[{symbol}] ❌ Error getting symbol info for limit order: {e}")
        return None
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
    try:
        res = mt5.order_send(request)
    except Exception as e:
        print(f"[{symbol}] ❌ Error sending limit order: {e}")
        return None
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
    from trading import get_pip_size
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
    from trading import get_pip_size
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

def get_position_by_ticket(ticket: int):
    """Get position by ticket number."""
    try:
        positions = mt5.positions_get(ticket=ticket)
    except TypeError:
        positions = mt5.positions_get()
        if positions:
            positions = [p for p in positions if getattr(p, "ticket", None) == ticket]
    if positions and len(positions) > 0:
        return positions[0]
    return None

def modify_position_sltp(ticket: int, symbol: str, new_sl: float | None, new_tp: float | None = None):
    """Modify SL/TP of an existing position."""
    pos = get_position_by_ticket(ticket)
    if pos is None:
        return None

    request = {
        "action": mt5.TRADE_ACTION_SLTP,
        "position": int(ticket),
        "symbol": symbol,
        "sl": round_price_by_digits(symbol, new_sl) if new_sl is not None else getattr(pos, "sl", 0.0),
        "tp": round_price_by_digits(symbol, new_tp) if new_tp is not None else getattr(pos, "tp", 0.0),
    }

    res = mt5.order_send(request)
    if res is None:
        print(f"[{symbol}] modify SLTP failed: {mt5.last_error()}")
    return res

def close_partial_position_by_ticket(ticket: int, close_volume: float):
    """Close partial volume of a position."""
    pos = get_position_by_ticket(ticket)
    if pos is None:
        return None

    direction = getattr(pos, "type", 0)  # 0 = buy, 1 = sell
    order_type = mt5.ORDER_TYPE_SELL if direction == 0 else mt5.ORDER_TYPE_BUY
    symbol = getattr(pos, "symbol", "")
    current_price = getattr(mt5.symbol_info_tick(symbol), "bid" if direction == 0 else "ask", 0.0)

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": int(ticket),
        "symbol": symbol,
        "volume": float(close_volume),
        "type": order_type,
        "price": current_price,
        "deviation": 10,
        "magic": ORDER_MAGIC,
        "comment": "Partial close",
    }

    res = mt5.order_send(request)
    if res is None:
        print(f"[{symbol}] partial close failed: {mt5.last_error()}")
    return res

def move_to_breakeven(symbol, ticket, direction, entry_price, sl_price, rr):
    """
    Move SL to breakeven after 1R (use TRADE_ACTION_SLTP).
    Returns new_sl or original sl_price if unchanged.
    """
    pos = get_position_by_ticket(ticket)
    if pos is None:
        return sl_price

    tick = mt5.symbol_info_tick(symbol)
    if not tick:
        return sl_price
    price = float(tick.bid) if direction.lower() == "buy" else float(tick.ask)

    risk = abs(entry_price - sl_price)
    # 1R target
    rr_target = risk * 1.0

    if (direction.lower() == "buy" and price >= entry_price + rr_target) or \
       (direction.lower() == "sell" and price <= entry_price - rr_target):

        # small buffer to avoid instant stopout on spread
        buffer = max(0.2 * risk, getattr(mt5.symbol_info(symbol), "point", 0.00001))
        if direction.lower() == "buy":
            new_sl = round(entry_price + buffer, int(getattr(mt5.symbol_info(symbol), "digits", 5)))
        else:
            new_sl = round(entry_price - buffer, int(getattr(mt5.symbol_info(symbol), "digits", 5)))

        res = modify_position_sltp(ticket, symbol, new_sl, getattr(pos, "tp", 0.0))
        if res and getattr(res, "retcode", None) == mt5.TRADE_RETCODE_DONE:
            print(f"⚖️ SL moved to breakeven ({new_sl:.5f})")
            return new_sl
    return sl_price

def manage_partial_tp(symbol, ticket, direction, entry_price, tp1, tp2):
    """
    Close partial volumes when price hits TP1/TP2. Uses close_partial_position_by_ticket.
    """
    pos = get_position_by_ticket(ticket)
    if pos is None:
        return

    tick = mt5.symbol_info_tick(symbol)
    if not tick:
        return

    price = float(tick.bid) if direction.lower() == "buy" else float(tick.ask)
    volume = float(pos.volume)

    # Close 50% at TP1, remaining at TP2
    if (direction.lower() == "buy" and price >= tp1) or (direction.lower() == "sell" and price <= tp1):
        close_volume = round(volume * 0.5, 2)
        if close_volume > 0:
            res = close_partial_position_by_ticket(int(pos.ticket), close_volume)
            if res and getattr(res, "retcode", None) == mt5.TRADE_RETCODE_DONE:
                print(f"💰 Partial TP1 hit at {tp1:.5f}, closed {close_volume}")
    elif (direction.lower() == "buy" and price >= tp2) or (direction.lower() == "sell" and price <= tp2):
        # close remaining (volume may have reduced)
        pos2 = get_position_by_ticket(ticket)
        if pos2:
            close_volume = round(float(pos2.volume), 2)
            if close_volume > 0:
                res = close_partial_position_by_ticket(int(pos2.ticket), close_volume)
                if res and getattr(res, "retcode", None) == mt5.TRADE_RETCODE_DONE:
                    print(f"💰 TP2 hit at {tp2:.5f}, closed {close_volume}")

def dynamic_trailing_sl(symbol, ticket, direction, entry_price, current_sl,
                        atr_value, rr=3.0, atr_mult=0.5, trail_step_mult=0.25):
    """
    Live ATR-based trailing for an EXISTING position.
    - symbol, ticket, direction: identify the open position
    - entry_price: original entry price used to compute 'risk' and activation
    - current_sl: current known SL (price units)
    - atr_value: ATR in price units (not pips) - pass current ATR (recommended HTF or MTF)
    Returns the new_sl (if modified) or the passed current_sl on no-change.
    """
    pos = get_position_by_ticket(ticket)
    if pos is None:
        return current_sl

    info = mt5.symbol_info(symbol)
    if not info:
        return current_sl
    point = float(getattr(info, "point", 0.00001))
    digits = int(getattr(info, "digits", 5))

    tick = mt5.symbol_info_tick(symbol)
    if not tick:
        return current_sl
    price = float(tick.bid) if direction.lower() == "buy" else float(tick.ask)

    # compute risk in price units (entry - sl for buys, sl - entry for sells)
    if direction.lower() == "buy":
        risk = float(entry_price) - float(current_sl)
        activation = float(entry_price) + abs(risk) * 1.0   # start trailing after 1R
    else:
        risk = float(current_sl) - float(entry_price)
        activation = float(entry_price) - abs(risk) * 1.0

    if atr_value is None or atr_value <= 0:
        return current_sl

    trail_distance = float(atr_value) * float(atr_mult)
    trail_step = float(atr_value) * float(trail_step_mult)

    if (direction.lower() == "buy" and price >= activation) or \
       (direction.lower() == "sell" and price <= activation):

        if direction.lower() == "buy":
            candidate_sl = round(min(price - trail_distance, price - point), digits)
            # move SL up only if improved by more than trail_step
            if candidate_sl > (current_sl + trail_step):
                res = modify_position_sltp(ticket, symbol, candidate_sl, getattr(pos, "tp", 0.0))
                if res and getattr(res, "retcode", None) == mt5.TRADE_RETCODE_DONE:
                    print(f"🔁 Trailing SL moved to {candidate_sl}")
                    return candidate_sl
        else:
            candidate_sl = round(max(price + trail_distance, price + point), digits)
            if candidate_sl < (current_sl - trail_step):
                res = modify_position_sltp(ticket, symbol, candidate_sl, getattr(pos, "tp", 0.0))
                if res and getattr(res, "retcode", None) == mt5.TRADE_RETCODE_DONE:
                    print(f"🔁 Trailing SL moved to {candidate_sl}")
                    return candidate_sl
    return current_sl

def manage_dynamic_trade(symbol, ticket, direction, entry_price, sl, tp, rr, atr_value, poll_secs=20):
    """
    Runs a loop to manage an open trade: breakeven, partials, trailing.
    This will return when the position no longer exists.
    Use threading.Thread to run this in background from main if desired.
    """
    current_sl = sl
    tp1 = entry_price + (abs(entry_price - sl) * 1.0) if direction.lower() == "buy" else entry_price - (abs(entry_price - sl) * 1.0)
    tp2 = tp

    print(f"🚀 Manage trade started for ticket={ticket}: TP1={tp1:.5f}, TP2={tp2:.5f}, SL={sl:.5f}")

    while True:
        pos = get_position_by_ticket(ticket)
        if pos is None:
            print(f"Position {ticket} no longer exists -> stopping management loop")
            break

        # move to breakeven when 1R reached
        current_sl = move_to_breakeven(symbol, ticket, direction, entry_price, current_sl, rr=rr)

        # partial profit handling
        manage_partial_tp(symbol, ticket, direction, entry_price, tp1, tp2)

        # trailing (pass latest atr_value or recompute atr_value here if you want dynamic ATR)
        current_sl = dynamic_trailing_sl(symbol, ticket, direction, entry_price, current_sl, atr_value, rr=rr)

        time.sleep(poll_secs)

def calculate_sl_tp(entry_price: float, direction: str, symbol: str,
                    rr: float = 3.0, atr_mult: float = 0.08,
                    df_atr_source: pd.DataFrame | None = None,
                    max_sl_pips: float = 30.0):
    """
    Calculate initial SL and TP for a *new* order.
    Returns (sl_price, tp_price).
    - entry_price: price where we plan to enter (float)
    - direction: 'buy' or 'sell'
    - df_atr_source: DataFrame to compute ATR from (price units). If None we try to fetch M5
    - max_sl_pips: cap stop width (in pips)
    """
    # symbol info
    info = mt5.symbol_info(symbol)
    if info is None:
        raise Exception(f"{symbol} missing symbol info")
    point = float(getattr(info, "point", 0.00001))
    digits = int(getattr(info, "digits", 5))

    # compute ATR in price units (prefer provided df)
    atr_val = None
    try:
        if df_atr_source is not None and isinstance(df_atr_source, pd.DataFrame):
            atr_val = get_atr(df_atr_source, period=14)
        else:
            # fallback: try fetch a few M5 candles
            df_tmp = fetch_candles_verbose(symbol, "M5", bars=50)
            df_tmp = _ensure_df(df_tmp, preferred_tf="M5")
            if df_tmp is not None:
                atr_val = get_atr(df_tmp, period=14)
    except Exception:
        atr_val = None

    if atr_val is None or atr_val <= 0:
        # fallback default tiny stop
        atr_val = max(entry_price * 0.0005, point * 10)

    # desired stop distance (price units)
    desired_sl_distance = float(atr_val) * float(atr_mult)

    # cap by max_sl_pips
    cap_price = float(max_sl_pips) * float(point)
    sl_distance = min(desired_sl_distance, cap_price)

    if direction.lower() == "buy":
        sl = round(entry_price - sl_distance, digits)
        tp = round(entry_price + sl_distance * rr, digits)
    else:
        sl = round(entry_price + sl_distance, digits)
        tp = round(entry_price - sl_distance * rr, digits)

    return sl, tp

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

def validate_sl_tp_levels(symbol: str,
                           direction: str,
                           entry: float,
                           sl: float,
                           tp: float,
                           rr_expected: float = RISK_REWARD,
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

# Import additional functions that are needed
from trading import (
    get_pip_size, get_atr, _ensure_df, fetch_candles_verbose,
    _simulate_trade_path, run_backtest_mode
)