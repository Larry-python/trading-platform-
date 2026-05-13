"""
Utility functions for the scalping bot.
"""

from __future__ import annotations

import os
import time
import json
import requests
from datetime import datetime, timezone
from typing import Any
import MetaTrader5 as mt5
import pandas as pd
from scanner import get_symbol_group
from data_fetching import fetch_candles_verbose, _ensure_df
from signal_detection import evaluate_fib_pullback_historical
from risk_management import validate_sl_tp_levels
from execution import place_order, calculate_sl_tp, _wait_for_position_and_manage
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


def load_config():
    """Load configuration from config.py or environment variables."""
    try:
        import config
        return config
    except ImportError:
        # Fallback to environment variables
        class Config:
            pass
        cfg = Config()
        cfg.TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
        cfg.TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
        cfg.MT5_LOGIN = int(os.getenv("MT5_LOGIN", 0))
        cfg.MT5_PASSWORD = os.getenv("MT5_PASSWORD")
        cfg.MT5_SERVER = os.getenv("MT5_SERVER")
        cfg.ACCOUNT_RISK_PCT = float(os.getenv("ACCOUNT_RISK_PCT", 1.0))
        cfg.RISK_REWARD = float(os.getenv("RISK_REWARD", 3.0))
        cfg.MAX_DAILY_LOSS_PCT = float(os.getenv("MAX_DAILY_LOSS_PCT", 0.0))
        cfg.CORRELATION_MAX_PER_CLUSTER = int(os.getenv("CORRELATION_MAX_PER_CLUSTER", 1))
        return cfg


def send_telegram_message(message: str, bot_token: str | None = None, chat_id: str | None = None):
    """Send a message via Telegram bot."""
    if not bot_token or not chat_id:
        config = load_config()
        bot_token = bot_token or getattr(config, "TELEGRAM_BOT_TOKEN", None)
        chat_id = chat_id or getattr(config, "TELEGRAM_CHAT_ID", None)

    if not bot_token or not chat_id:
        print("⚠️ Telegram not configured")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"
    }

    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code == 200:
            print("📤 Telegram sent")
            return True
        else:
            print(f"⚠️ Telegram failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"⚠️ Telegram error: {e}")
        return False


def get_account_info():
    """Get current account information."""
    try:
        account = mt5.account_info()
        if account is None:
            return None
        return {
            "balance": float(getattr(account, "balance", 0.0)),
            "equity": float(getattr(account, "equity", 0.0)),
            "margin": float(getattr(account, "margin", 0.0)),
            "margin_free": float(getattr(account, "margin_free", 0.0)),
            "margin_level": float(getattr(account, "margin_level", 0.0)),
            "profit": float(getattr(account, "profit", 0.0)),
        }
    except Exception as e:
        print(f"get_account_info error: {e}")
        return None


def get_open_positions():
    """Get all open positions."""
    try:
        positions = mt5.positions_get()
        if not positions:
            return []
        return [
            {
                "ticket": int(getattr(p, "ticket", 0)),
                "symbol": getattr(p, "symbol", ""),
                "type": int(getattr(p, "type", 0)),  # 0=buy, 1=sell
                "volume": float(getattr(p, "volume", 0.0)),
                "price_open": float(getattr(p, "price_open", 0.0)),
                "sl": float(getattr(p, "sl", 0.0)),
                "tp": float(getattr(p, "tp", 0.0)),
                "profit": float(getattr(p, "profit", 0.0)),
                "magic": int(getattr(p, "magic", 0)),
            }
            for p in positions
        ]
    except Exception as e:
        print(f"get_open_positions error: {e}")
        return []


def close_all_positions():
    """Close all open positions."""
    positions = get_open_positions()
    closed = 0
    for pos in positions:
        try:
            symbol = pos["symbol"]
            ticket = pos["ticket"]
            volume = pos["volume"]
            direction = "buy" if pos["type"] == 0 else "sell"

            # Reverse direction to close
            close_direction = "sell" if direction == "buy" else "buy"

            result = place_order(symbol, close_direction, volume, 0, 0, 0, comment="Close all")
            if result:
                closed += 1
                print(f"Closed {symbol} position {ticket}")
        except Exception as e:
            print(f"Error closing position {pos['ticket']}: {e}")

    print(f"Closed {closed}/{len(positions)} positions")
    return closed


def check_market_hours():
    """Check if current time is within market hours (basic check)."""
    now = datetime.now(timezone.utc)
    # Basic check: weekdays 00:00-23:59 UTC (adjust as needed)
    if now.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    return True


def get_news_events():
    """Fetch economic news events."""
    # Requires integration with economic calendar API
    raise NotImplementedError("Economic calendar API integration required")


def filter_news_impact(symbol: str, news_events: list) -> bool:
    """Check if news events impact the symbol."""
    symbol_group = get_symbol_group(symbol)
    for event in news_events:
        if symbol_group in event.get("currencies", []):
            return True
    return False


def log_trade_event(event_type: str, symbol: str, details: dict):
    """Log trade events to file."""
    logger = get_bot_logger()
    if logger:
        logger.info(f"{event_type}: {symbol} - {json.dumps(details)}")


def validate_environment():
    """Validate that all required dependencies and connections are available."""
    errors = []

    # Check MT5 connection
    if not mt5.initialize():
        errors.append("MT5 initialization failed")
    else:
        account = mt5.account_info()
        if account is None:
            errors.append("MT5 account not accessible")

    # Check required modules
    required_modules = ["pandas", "numpy", "requests", "MetaTrader5"]
    for mod in required_modules:
        try:
            __import__(mod)
        except ImportError:
            errors.append(f"Missing module: {mod}")

    # Check config
    config = load_config()
    if not hasattr(config, "MT5_LOGIN") or config.MT5_LOGIN == 0:
        errors.append("MT5 login not configured")

    if errors:
        print("Environment validation errors:")
        for err in errors:
            print(f"  - {err}")
        return False

    print("✅ Environment validation passed")
    return True


def initialize_mt5_session():
    """Initialize MT5 session with proper error handling."""
    config = load_config()

    try:
        if not mt5.initialize():
            raise Exception("MT5 initialize() failed")

        login = getattr(config, "MT5_LOGIN", 0)
        password = getattr(config, "MT5_PASSWORD", "")
        server = getattr(config, "MT5_SERVER", "")

        if not login or not password or not server:
            raise Exception("MT5 credentials not configured")

        if not mt5.login(login, password, server):
            raise Exception(f"MT5 login failed: {mt5.last_error()}")

        print("✅ MT5 session initialized")
        return True

    except Exception as e:
        print(f"❌ MT5 session initialization failed: {e}")
        return False


def cleanup_mt5_session():
    """Clean shutdown of MT5 session."""
    try:
        mt5.shutdown()
        print("✅ MT5 session cleaned up")
    except Exception as e:
        print(f"⚠️ MT5 cleanup error: {e}")


def format_price(price: float, symbol: str) -> str:
    """Format price with appropriate decimal places for the symbol."""
    try:
        info = mt5.symbol_info(symbol)
        if info:
            digits = int(getattr(info, "digits", 5))
            return f"{price:.{digits}f}"
    except:
        pass
    return f"{price:.5f}"


def get_atr(df: pd.DataFrame, period: int = 14) -> float | None:
    """Calculate Average True Range."""
    if df is None or len(df) < period + 1:
        return None
    
    try:
        high = df['high']
        low = df['low']
        close = df['close']
        
        # True Range
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        # ATR
        atr = tr.rolling(period).mean()
        return float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else None
    except:
        return None


def get_symbol_info(symbol: str) -> dict | None:
    """Get detailed symbol information."""
    try:
        info = mt5.symbol_info(symbol)
        if info is None:
            return None

        return {
            "symbol": getattr(info, "name", ""),
            "bid": float(getattr(info, "bid", 0.0)),
            "ask": float(getattr(info, "ask", 0.0)),
            "spread": int(getattr(info, "spread", 0)),
            "point": float(getattr(info, "point", 0.00001)),
            "digits": int(getattr(info, "digits", 5)),
            "volume_min": float(getattr(info, "volume_min", 0.01)),
            "volume_max": float(getattr(info, "volume_max", 1000.0)),
            "volume_step": float(getattr(info, "volume_step", 0.01)),
            "swap_long": float(getattr(info, "swap_long", 0.0)),
            "swap_short": float(getattr(info, "swap_short", 0.0)),
            "margin_initial": float(getattr(info, "margin_initial", 0.0)),
            "margin_maintenance": float(getattr(info, "margin_maintenance", 0.0)),
        }
    except Exception as e:
        print(f"get_symbol_info error: {e}")
        return None


def wait_for_market_open():
    """Wait until market hours if currently closed."""
    while not check_market_hours():
        print("⏳ Waiting for market open...")
        time.sleep(300)  # Check every 5 minutes
    print("🟢 Market is open")


def emergency_stop():
    """Emergency stop - close all positions and shutdown."""
    print("🚨 Emergency stop activated")
    closed = close_all_positions()
    cleanup_mt5_session()
    print(f"Closed {closed} positions and shut down")
    return closed