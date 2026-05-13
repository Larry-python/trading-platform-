"""
Order execution and position management utilities.
"""

from __future__ import annotations

import time
import threading
from datetime import datetime, timezone
import MetaTrader5 as mt5
import pandas as pd
from scanner import get_entry_df
from signal_detection import (
    PULLBACK_LOOKBACK, FIB_SWING_TIMEFRAME, FIB_SWING_LOOKBACK
)
from risk_management import validate_sl_tp_levels, clamp_sl_tp_to_stops_level
from data_fetching import fetch_candles_verbose, _ensure_df
from bot.execution_state import IntentDedupStore, SymbolLifecycle, TradeState, make_intent_id as bot_make_intent_id
from bot.risk_manager import order_check_ok, PortfolioRiskLimits, DailyLossGuard
from bot.mt5_session import MT5Session
from bot.logger_setup import get_bot_logger


class _TradingProxy:
    """Lazy accessor to avoid circular import at module load."""

    def __getattr__(self, name):
        import trading as _tr
        return getattr(_tr, name)


tr = _TradingProxy()


# Configuration constants
ORDER_MAGIC = 234000
TRADE_MANAGEMENT_MAX_WAIT_SECS = 180
TRADE_MANAGEMENT_POLL_SECS = 5
MANAGE_THREAD_POLL_SECS = 20
ACCOUNT_RISK_PCT = 1.0
RISK_REWARD = 3
USE_ORDER_CHECK_BEFORE_SEND = True
MAX_DAILY_LOSS_PCT = 0.0
CORRELATION_MAX_PER_CLUSTER = 1
LIVE_EVENT_LOG_PATH = "logs/live_trade_events.csv"
LIVE_LOG_LOCK = threading.Lock()


def _append_live_event(event: dict):
    """
    Append a single event row to `LIVE_EVENT_LOG_PATH`.
    Keeps this bot measurable even when you don't manually inspect prints.
    """
    fieldnames = [
        "time_utc",
        "symbol",
        "direction",
        "entry",
        "sl",
        "tp",
        "entry_source",
        "telegram_sent",
        "order_retcode",
        "order_accepted",
        "management_started",
        "profit_estimate",
        "note",
    ]
    exists = pd.io.common.file_exists(LIVE_EVENT_LOG_PATH)
    try:
        with LIVE_LOG_LOCK:
            with open(LIVE_EVENT_LOG_PATH, "a", newline="", encoding="utf-8") as f:
                writer = pd.io.csv.DictWriter(f, fieldnames=fieldnames)
                if not exists:
                    writer.writeheader()
                writer.writerow({k: event.get(k, None) for k in fieldnames})
    except Exception as e:
        print(f"⚠️ Failed to write live event log: {e}")


def symbol_has_active_magic_exposure(symbol: str, magic: int) -> bool:
    """
    Check if there are any open positions for the given symbol and magic number.
    """
    try:
        positions = mt5.positions_get(symbol=symbol)
        if positions:
            for pos in positions:
                if int(getattr(pos, "magic", -1)) == magic:
                    return True
    except Exception:
        pass
    return False


def reconcile_lifecycle_map(
    symbols: list[str],
    lifecycle_map: dict,
    active_management: dict | None = None,
    magic: int = ORDER_MAGIC,
) -> dict:
    """
    Sync local lifecycle state from MT5 truth each cycle.
    Priority per symbol:
      position -> FILLED/MANAGING
      pending order -> PENDING
      none -> IDLE
    """
    if lifecycle_map is None:
        return {}
    if symbols is None:
        symbols = []
    if active_management is None:
        active_management = {}

    try:
        positions = mt5.positions_get() or []
    except Exception:
        positions = []
    try:
        orders = mt5.orders_get() or []
    except Exception:
        orders = []

    pos_by_symbol: dict[str, int] = {}
    for p in positions:
        try:
            if int(getattr(p, "magic", -1)) != int(magic):
                continue
            ps = str(getattr(p, "symbol", "") or "")
            pt = int(getattr(p, "ticket", 0) or 0)
            if ps and pt:
                pos_by_symbol[ps] = pt
        except Exception:
            continue

    ord_by_symbol: dict[str, int] = {}
    for o in orders:
        try:
            if int(getattr(o, "magic", -1)) != int(magic):
                continue
            osym = str(getattr(o, "symbol", "") or "")
            ot = int(getattr(o, "ticket", 0) or 0)
            if osym and ot:
                ord_by_symbol[osym] = ot
        except Exception:
            continue

    for sym in symbols:
        if sym not in lifecycle_map:
            continue
        lc = lifecycle_map.get(sym)
        if lc is None:
            continue

        pos_ticket = pos_by_symbol.get(sym)
        ord_ticket = ord_by_symbol.get(sym)

        if pos_ticket:
            lc.mark_filled(int(pos_ticket))
            managing_alive = any(
                (k.startswith(f"{sym}:") and hasattr(t, "is_alive") and t.is_alive())
                for k, t in active_management.items()
            )
            if managing_alive:
                lc.mark_managing()
            continue

        if ord_ticket:
            lc.mark_pending(int(ord_ticket))
            continue

        lc.mark_flat()

    return lifecycle_map


def _find_position_by_magic(symbol: str, magic: int, direction: str, intended_entry: float | None = None):
    """
    Find an open position for (symbol, magic, direction) and return the position object or None.
    """
    try:
        positions = mt5.positions_get(symbol=symbol)
    except TypeError:
        positions = mt5.positions_get()

    if not positions:
        return None

    dir_norm = str(direction).lower()
    candidates = []
    for pos in positions:
        if int(getattr(pos, "magic", -1)) != int(magic):
            continue
        # mt5.POSITION_TYPE_BUY/SELL are safer than relying on pos.type raw values
        pos_type = int(getattr(pos, "type", -1))
        if dir_norm == "buy" and pos_type != getattr(mt5, "POSITION_TYPE_BUY", 0):
            continue
        if dir_norm == "sell" and pos_type != getattr(mt5, "POSITION_TYPE_SELL", 1):
            continue
        candidates.append(pos)

    if not candidates:
        return None

    if intended_entry is None:
        return candidates[0]

    # Prefer the position whose open price is closest to what we intended to trade.
    intended_entry = float(intended_entry)
    best = None
    best_dist = float("inf")
    for pos in candidates:
        open_price = getattr(pos, "price_open", None)
        if open_price is None:
            continue
        dist = abs(float(open_price) - intended_entry)
        if dist < best_dist:
            best_dist = dist
            best = pos

    return best if best is not None else candidates[0]


def _order_send_to_dict(result) -> dict:
    """Normalize MT5 order_send result into a plain dict."""
    if result is None:
        return {}
    if isinstance(result, dict):
        return dict(result)
    try:
        return result._asdict()
    except Exception:
        out = {}
        for k in ("retcode", "order", "deal", "price", "volume", "comment", "request_id"):
            if hasattr(result, k):
                out[k] = getattr(result, k)
        return out


def _extract_fill_context(result_dict: dict) -> dict:
    """Extract execution context: tickets + accepted state from MT5 result dict."""
    retcode = result_dict.get("retcode")
    done = getattr(mt5, "TRADE_RETCODE_DONE", None)
    placed = getattr(mt5, "TRADE_RETCODE_PLACED", None)
    accepted = retcode is not None and (retcode == done or (placed is not None and retcode == placed))
    return {
        "accepted": bool(accepted),
        "retcode": retcode,
        "order_ticket": int(result_dict.get("order", 0) or 0),
        "deal_ticket": int(result_dict.get("deal", 0) or 0),
        "price": result_dict.get("price"),
        "volume": result_dict.get("volume"),
        "comment": result_dict.get("comment", ""),
    }


def _position_from_history_link(symbol: str, order_ticket: int = 0, deal_ticket: int = 0):
    """
    Best-effort resolve position by order/deal linkage from recent history.
    """
    now = datetime.now(timezone.utc)
    frm = now - pd.Timedelta(hours=8)
    try:
        deals = mt5.history_deals_get(frm, now)
    except Exception:
        deals = None
    if not deals:
        return None
    pos_id = None
    for d in deals:
        if getattr(d, "symbol", None) != symbol:
            continue
        d_ticket = int(getattr(d, "ticket", 0) or 0)
        d_order = int(getattr(d, "order", 0) or 0)
        if (deal_ticket and d_ticket == int(deal_ticket)) or (order_ticket and d_order == int(order_ticket)):
            pos_id = int(getattr(d, "position_id", 0) or 0)
            if pos_id:
                break
    if not pos_id:
        return None
    try:
        pos = mt5.positions_get(ticket=pos_id)
        if pos:
            return pos[0]
    except Exception:
        return None
    return None


def _pending_order_status(symbol: str, order_ticket: int) -> str | None:
    """
    Return pending order status:
    - "active": still in open orders
    - "filled_or_closed": present in order history (done/canceled/expired)
    - None: unknown
    """
    if not order_ticket:
        return None
    try:
        active = mt5.orders_get(ticket=int(order_ticket))
    except Exception:
        active = None
    if active:
        for o in active:
            if int(getattr(o, "ticket", 0) or 0) == int(order_ticket):
                return "active"
    now = datetime.now(timezone.utc)
    frm = now - pd.Timedelta(hours=8)
    try:
        hist = mt5.history_orders_get(frm, now)
    except Exception:
        hist = None
    if hist:
        for o in hist:
            if int(getattr(o, "ticket", 0) or 0) == int(order_ticket):
                return "filled_or_closed"
    return None


def _try_compute_profit_estimate(symbol: str, magic: int, start_dt: datetime, end_dt: datetime):
    """
    Best-effort P/L estimate using deals history.
    Returns float profit sum or None if not available.
    """
    try:
        deals = mt5.history_deals_get(start_dt, end_dt)
        if not deals:
            return None
        total = 0.0
        for d in deals:
            if getattr(d, "symbol", None) != symbol:
                continue
            if int(getattr(d, "magic", -1)) != int(magic):
                continue
            total += float(getattr(d, "profit", 0.0))
        return total
    except Exception:
        return None


def _wait_for_position_and_manage(symbol: str, direction: str, intended_entry: float, sl: float, tp: float,
                                   atr_value: float | None, entry_source: str,
                                   max_wait_secs: int = TRADE_MANAGEMENT_MAX_WAIT_SECS, magic: int = ORDER_MAGIC,
                                   order_ticket: int | None = None, deal_ticket: int | None = None,
                                   lifecycle: SymbolLifecycle | None = None,
                                   expected_volume: float | None = None):
    """
    Background worker:
    - wait for pending order to turn into an open position
    - start manage_dynamic_trade() on that position
    - append a live event with best-effort profit estimate
    """
    start_wait = time.time()
    start_dt = datetime.now(timezone.utc)
    management_started = False
    pos = None

    while time.time() - start_wait <= max_wait_secs:
        # 1) Direct linkage from order/deal history (preferred when available)
        pos = _position_from_history_link(
            symbol,
            order_ticket=int(order_ticket or 0),
            deal_ticket=int(deal_ticket or 0),
        )
        # 2) Fallback to magic+direction inference
        if pos is None:
            pos = _find_position_by_magic(symbol, magic, direction, intended_entry=intended_entry)
        if pos is not None:
            break
        # If pending order is no longer active and no position materialized, stop early.
        pstat = _pending_order_status(symbol, int(order_ticket or 0))
        if pstat == "filled_or_closed":
            break
        time.sleep(TRADE_MANAGEMENT_POLL_SECS)

    if pos is None:
        if lifecycle is not None:
            lifecycle.mark_flat()
        note = "position_not_found_within_wait_window"
        pstat = _pending_order_status(symbol, int(order_ticket or 0))
        if int(order_ticket or 0) and pstat == "filled_or_closed":
            note = "pending_closed_without_open_position"
        _append_live_event({
            "time_utc": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol,
            "direction": direction,
            "entry": intended_entry,
            "sl": sl,
            "tp": tp,
            "entry_source": entry_source,
            "telegram_sent": None,
            "order_retcode": None,
            "order_accepted": None,
            "management_started": False,
            "profit_estimate": None,
            "note": note,
        })
        return

    # Use actual opened price when available to better align trailing/breakeven.
    entry_actual = float(getattr(pos, "price_open", intended_entry))
    ticket = int(getattr(pos, "ticket", 0))
    pos_vol = float(getattr(pos, "volume", 0.0) or 0.0)
    fill_note = "filled_full"
    if expected_volume is not None and float(expected_volume) > 0:
        ratio = pos_vol / float(expected_volume)
        if ratio < 0.999:
            fill_note = f"filled_partial_{ratio:.2f}"

    management_started = True
    if lifecycle is not None:
        lifecycle.mark_filled(ticket)
        lifecycle.mark_managing()
    _append_live_event({
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "direction": direction,
        "entry": entry_actual,
        "sl": sl,
        "tp": tp,
        "entry_source": entry_source,
        "telegram_sent": None,
        "order_retcode": None,
        "order_accepted": None,
        "management_started": True,
        "profit_estimate": None,
        "note": fill_note,
    })

    try:
        manage_dynamic_trade(
            symbol=symbol,
            ticket=ticket,
            direction=direction,
            entry_price=entry_actual,
            sl=sl,
            tp=tp,
            rr=RISK_REWARD,
            atr_value=atr_value if atr_value is not None else 0.0,
            poll_secs=MANAGE_THREAD_POLL_SECS,
        )
    except Exception as e:
        _append_live_event({
            "time_utc": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol,
            "direction": direction,
            "entry": entry_actual,
            "sl": sl,
            "tp": tp,
            "entry_source": entry_source,
            "telegram_sent": None,
            "order_retcode": None,
            "order_accepted": None,
            "management_started": management_started,
            "profit_estimate": None,
            "note": f"management_exception: {e}",
        })
        return

    end_dt = datetime.now(timezone.utc)
    if lifecycle is not None:
        lifecycle.mark_flat()
    profit_est = _try_compute_profit_estimate(symbol, magic, start_dt, end_dt)
    _append_live_event({
        "time_utc": end_dt.isoformat(),
        "symbol": symbol,
        "direction": direction,
        "entry": entry_actual,
        "sl": sl,
        "tp": tp,
        "entry_source": entry_source,
        "telegram_sent": None,
        "order_retcode": None,
        "order_accepted": None,
        "management_started": management_started,
        "profit_estimate": profit_est,
        "note": "management_thread_finished",
    })


def place_order(symbol: str, direction: str, volume: float, entry_price: float, sl: float, tp: float,
                magic: int = ORDER_MAGIC, comment: str = "") -> dict | None:
    """
    Place a market order with SL/TP. Returns order result dict or None on failure.
    """
    info = mt5.symbol_info(symbol)
    if info is None:
        print(f"[{symbol}] ❌ place_order: no symbol info")
        return None

    if not getattr(info, "visible", True):
        mt5.symbol_select(symbol, True)

    direction = str(direction).lower()
    if direction == "buy":
        order_type = mt5.ORDER_TYPE_BUY
        price = float(getattr(mt5.symbol_info_tick(symbol), "ask", entry_price))
    elif direction == "sell":
        order_type = mt5.ORDER_TYPE_SELL
        price = float(getattr(mt5.symbol_info_tick(symbol), "bid", entry_price))
    else:
        print(f"[{symbol}] ❌ place_order: invalid direction '{direction}'")
        return None

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(volume),
        "type": order_type,
        "price": price,
        "sl": float(sl),
        "tp": float(tp),
        "deviation": 10,
        "magic": int(magic),
        "comment": str(comment),
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }

    if USE_ORDER_CHECK_BEFORE_SEND:
        ok, reason = order_check_ok(request)
        if not ok:
            print(f"[{symbol}] ❌ order_check failed: {reason}")
            return None

    result = mt5.order_send(request)
    if result is None:
        print(f"[{symbol}] ❌ order_send returned None: {mt5.last_error()}")
        return None

    rd = _order_send_to_dict(result)
    fill_ctx = _extract_fill_context(rd)
    retcode = int(fill_ctx["retcode"]) if fill_ctx["retcode"] is not None else -1
    if not fill_ctx["accepted"]:
        print(f"[{symbol}] ❌ order_send failed: retcode={retcode}, comment={fill_ctx.get('comment', '')}")
        return {
            "accepted": False,
            "retcode": retcode,
            "symbol": symbol,
            "direction": direction,
            "entry_price": price,
            "sl": sl,
            "tp": tp,
            "volume": volume,
            "order_ticket": fill_ctx["order_ticket"],
            "deal_ticket": fill_ctx["deal_ticket"],
            "comment": fill_ctx.get("comment", ""),
        }

    state = "FILLED" if retcode == getattr(mt5, "TRADE_RETCODE_DONE", -99999) else "PLACED"
    print(f"[{symbol}] ✅ Order {state}: {direction.upper()} {volume} lots at {price:.5f}, SL={sl:.5f}, TP={tp:.5f}")
    return {
        "accepted": True,
        "retcode": retcode,
        "symbol": symbol,
        "direction": direction,
        "entry_price": price,
        "sl": sl,
        "tp": tp,
        "volume": volume,
        "order_ticket": fill_ctx["order_ticket"],
        "deal_ticket": fill_ctx["deal_ticket"],
        "comment": fill_ctx.get("comment", ""),
    }


def circuit_breaker_check() -> bool:
    """
    Check if trading should be halted due to system issues.
    """
    try:
        # Check MT5 connection
        if not mt5.terminal_info():
            print("🚨 MT5 connection lost - circuit breaker activated")
            return False
        
        # Check account status
        account = mt5.account_info()
        if not account:
            print("🚨 Cannot get account info - circuit breaker activated")
            return False
        
        # Check margin level
        margin_level = getattr(account, 'margin_level', 0)
        if margin_level < 50:  # Below 50% margin
            print(f"🚨 Low margin level: {margin_level}% - circuit breaker activated")
            return False
        
        return True
    except Exception as e:
        print(f"🚨 Circuit breaker check error: {e}")
        return False


def emergency_stop_all_positions():
    """
    Emergency function to close all positions.
    """
    try:
        positions = mt5.positions_get()
        if positions:
            for pos in positions:
                ticket = getattr(pos, 'ticket', None)
                if ticket:
                    # Close position at market
                    close_position_by_ticket(ticket)
                    print(f"🚨 Emergency closed position {ticket}")
        
        print("🚨 All positions closed due to emergency stop")
    except Exception as e:
        print(f"🚨 Emergency stop failed: {e}")


def close_position_by_ticket(ticket: int) -> bool:
    """
    Close a position by ticket number.
    """
    try:
        pos = mt5.positions_get(ticket=ticket)
        if not pos:
            return False
        
        pos = pos[0]
        symbol = getattr(pos, 'symbol', '')
        volume = getattr(pos, 'volume', 0)
        pos_type = getattr(pos, 'type', 0)
        
        # Determine close order type
        if pos_type == mt5.POSITION_TYPE_BUY:
            order_type = mt5.ORDER_TYPE_SELL
            price = mt5.symbol_info_tick(symbol).bid
        else:
            order_type = mt5.ORDER_TYPE_BUY
            price = mt5.symbol_info_tick(symbol).ask
        
        request = {
            'action': mt5.TRADE_ACTION_DEAL,
            'symbol': symbol,
            'volume': volume,
            'type': order_type,
            'price': price,
            'deviation': 10,
            'magic': getattr(pos, 'magic', 0),
            'comment': 'Emergency close'
        }
        
        result = mt5.order_send(request)
        return result is not None and getattr(result, 'retcode', -1) == mt5.TRADE_RETCODE_DONE
        
    except Exception as e:
        print(f"Error closing position {ticket}: {e}")
        return False


def modify_position_sltp(ticket: int, symbol: str, new_sl: float | None, new_tp: float | None = None):
    """
    Modify an existing position's SL/TP using TRADE_ACTION_SLTP (safer than order_modify).
    Returns the mt5 result object (inspect .retcode and .comment).
    """
    try:
        req = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": int(ticket),
            "symbol": symbol,
            "sl": float(new_sl) if new_sl is not None else 0.0,
            "tp": float(new_tp) if new_tp is not None else 0.0
        }
        res = mt5.order_send(req)
        if not res:
            print(f"[{symbol}] modify_position_sltp -> no response (mt5.last_error: {mt5.last_error()})")
        return res
    except Exception as e:
        print(f"[{symbol}] modify_position_sltp exception: {e}")
        return None
def get_position_by_ticket(ticket: int):
    """
    Retrieve an open position by ticket number. Returns position object or None if not found.
    """
    try:
        positions = mt5.positions_get()
    except TypeError:
        positions = mt5.positions_get()
    
    if not positions:
        return None
    
    for pos in positions:
        if int(getattr(pos, "ticket", -1)) == int(ticket):
            return pos
    return None



def close_partial_position_by_ticket(ticket: int, close_volume: float):
    """
    Close `close_volume` of an open position (partial close). Returns mt5.order_send result.
    """
    pos = get_position_by_ticket(ticket)
    if pos is None:
        print(f"close_partial_position_by_ticket: position {ticket} not found")
        return None

    symbol = pos.symbol
    tick = mt5.symbol_info_tick(symbol)
    if not tick:
        print(f"[{symbol}] no tick for partial close")
        return None

    # If the position is BUY we need to SELL to close; and vice versa.
    pos_type = int(pos.type)
    if pos_type == mt5.POSITION_TYPE_BUY:
        close_type = mt5.ORDER_TYPE_SELL
        price = float(tick.bid)
    else:
        close_type = mt5.ORDER_TYPE_BUY
        price = float(tick.ask)

    req = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(close_volume),
        "type": close_type,
        "position": int(ticket),
        "price": price,
        "deviation": 10,
        "magic": int(getattr(pos, "magic", ORDER_MAGIC)),
        "comment": "Partial close",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC
    }
    res = mt5.order_send(req)
    if not res:
        print(f"[{symbol}] partial close failed: {mt5.last_error()}")
    return res


def calculate_sl_tp(entry_price: float, direction: str, symbol: str,
                    rr: float = RISK_REWARD, atr_mult: float = 0.08,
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
            atr_val = tr.get_atr(df_atr_source, period=14)
        else:
            # fallback: try fetch a few M5 candles
            df_tmp = fetch_candles_verbose(symbol, "M5", bars=50)
            df_tmp = _ensure_df(df_tmp, preferred_tf="M5")
            if df_tmp is not None:
                atr_val = tr.get_atr(df_tmp, period=14)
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
        current_sl = dynamic_trailing_sl(symbol, ticket, direction, entry_price, current_sl,
                                         atr_value, rr=rr)

        time.sleep(poll_secs)


def detect_signal(symbol: str, session_token=None):
    """
    Main signal detection entry point. Calls fib pullback engine.
    """
    from signal_detection import _detect_signal_fib_pullback_engine
    return _detect_signal_fib_pullback_engine(symbol, session_token, backtest_mode=False)