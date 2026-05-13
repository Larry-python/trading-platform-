import os
import MetaTrader5 as mt5

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# ─── SYMBOLS & TIMEFRAMES ──────────────────────────────────────────────────────
FOREX_SYMBOLs = [
    "EURUSD","GBPUSD","USDJPY","USDCHF","USDCAD","AUDUSD",
    "NZDUSD","EURJPY","GBPJPY","EURGBP","GBPAUD", "CADJPY"
]

COMMODITY_SYMBOLS = [ "XAUUSD" ]
CRYPTO_SYMBOLs = [ "BTCUSD", "ETHUSD" ]

SYMBOLS = FOREX_SYMBOLs + CRYPTO_SYMBOLs + COMMODITY_SYMBOLS
ENTRY_TF = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
}

ANALYSIS_TFs = [ mt5.TIMEFRAME_M5, mt5.TIMEFRAME_M15]  # structure

# ─── RISK & FILTER PARAMETERS ─────────────────────────────────────────────────
RISK_REWARD = 3  # 2:1
MAX_SPREAD_PIPS = 15   # TIGHTER: skip if >1.5 pips (was 20)
MAX_CRYPTO_SPREAD_PCT = 0.15  # TIGHTER: 0.015% max (was 0.2)
COMMODITY_MAX_SPREAD_PIPS = 30  # TIGHTER: was 40

MIN_VOLATILITY_PIPS = {
    "M1": 3,   # HIGHER: require more volatility (was 2)
    "M5": 7,   # HIGHER: was 5
    "M15": 12, # HIGHER: was 10
}

NEWS_WINDOW_MINS = 20   # LONGER: skip 20min before news (was 15)
POLL_INTERVAL_SECS = 60  # interval between scans
BACKTEST_MODE = False  # True => evaluate signals without live execution filters

# ─── BACKTESTING PARAMETERS ───────────────────────────────────────────────────
ENABLE_BACKTESTING = False
BACKTEST_START_DATE = "2024-01-01"
BACKTEST_END_DATE = "2024-12-31"
BACKTEST_INITIAL_BALANCE = 10000.0
BACKTEST_COMMISSION_PER_TRADE = 2.0  # USD per trade
BACKTEST_SPREAD_MULTIPLIER = 1.2  # Account for slippage

# ─── PERFORMANCE MONITORING ───────────────────────────────────────────────────
ENABLE_PERFORMANCE_LOGGING = True
PERFORMANCE_LOG_INTERVAL = 3600  # Log stats every hour
MAX_DAILY_TRADES = 20  # Safety limit
MAX_CONSECUTIVE_LOSSES = 5  # Stop trading after N losses

# ─── ADAPTIVE PARAMETERS ──────────────────────────────────────────────────────
ADAPTIVE_POSITION_SIZING = True
VOLATILITY_ADJUSTMENT_FACTOR = 0.8  # Reduce size in high volatility
WIN_STREAK_MULTIPLIER = 1.2  # Increase size after wins
LOSS_STREAK_DIVIDER = 0.7  # Decrease size after losses
# Set False to use the legacy SMC + confluence stack below.
ENABLE_FIB_PULLBACK_ENGINE = True
ACCOUNT_RISK_PCT = 1.0  # percent of equity risked per trade (lot sizing)
ENABLE_PULLBACK = True  # Toggle pullback check in signal detection
FIB_SL_BUFFER_POINTS = 3  # SL sits this many points past the 100% swing extreme

# Fib engine quality gates (stricter = fewer marginal signals; cannot eliminate all false signals)
FIB_FRACTAL_LEFT = 2
FIB_FRACTAL_RIGHT = 2
FIB_MIN_IMPULSE_ATR_MULT = 0.75  # impulse leg must be >= ATR(14,M5) * this
FIB_ENGINE_ADX_MIN = 14.0          # set 0.0 to disable ADX filter on fib path
FIB_M15_SMA_PERIOD = 20            # higher-TF bias: closed M15 close vs SMA
FIB_REQUIRE_M15_BIAS = True        # require M15 alignment with fib direction
FIB_REQUIRE_CLOSED_BAR_IN_ZONE = True
FIB_MOMENTUM_ON_CLOSED_BARS_ONLY = True  # ignore current forming candle for body/ratio check
FIB_MAX_LOT_CAP = None             # e.g. 2.0 to cap lots; None = broker max only
# Swing source: M5 = faster structure; M15 = fewer false micro-swings
FIB_SWING_TIMEFRAME = "M5"         # "M5" or "M15"
FIB_SWING_LOOKBACK = None          # None => same as PULLBACK_LOOKBACK (bar count on swing TF)
# ADX regime: below boundary = "range" → stricter impulse requirement
FIB_ADX_REGIME_BOUNDARY = 20.0
FIB_RANGE_MARKET_EXTRA_IMPULSE = 1.12  # multiply min ATR impulse in range regime

# Backtest: set BACKTEST_MODE True and BACKTEST_USE_FIB_WALKFORWARD True for fib WF / OOS report
BACKTEST_USE_FIB_WALKFORWARD = False

# Live: risk & execution hardening (bot/ package)
USE_ORDER_CHECK_BEFORE_SEND = True
MAX_DAILY_LOSS_PCT = 0.0           # e.g. 4.0 = block new trades if equity vs UTC-day open drops 4%+
CORRELATION_MAX_PER_CLUSTER = 1    # 0 = disable cluster cap
USE_STRUCTURED_LOGGING = False     # True => also write logs/scalping.jsonl
HEALTH_STALE_SECS = 300          # warn when main scan loop has not completed in this many seconds

MOMENTUM_RULES = {
    "FOREX": (2, 0.4),      # slower → need 2 confirming candles
    "COMMODITY": (1, 0.35), # volatile (Gold) → only 1 candle
    "CRYPTO": (1, 0.30),    # noisy → allow 1 candle, lower body threshold
}

# ─── CREDENTIALS ──────────────────────────────────────────────────────────────
EMAIL = os.getenv("Myfxbookemail")
PASSWORD = os.getenv("myfxbookpassword")

# ─── DIRECTORIES ──────────────────────────────────────────────────────────────
LOG_DIR = "logs"
IMG_DIR = "charts"

# ─── ORDER PARAMETERS ─────────────────────────────────────────────────────────
ORDER_MAGIC = 234000

# ─── BOT PACKAGE INITIALIZATION ──────────────────────────────────────────────
try:
    from bot.execution_state import IntentDedupStore, SymbolLifecycle, TradeState, make_intent_id as bot_make_intent_id
    from bot.risk_manager import order_check_ok, PortfolioRiskLimits, DailyLossGuard
    from bot.mt5_session import MT5Session
    from bot.logger_setup import configure_bot_logging, get_bot_logger

    BOT_PACKAGE_OK = True
except ImportError:
    BOT_PACKAGE_OK = False
    IntentDedupStore = SymbolLifecycle = TradeState = None  # type: ignore
    bot_make_intent_id = None  # type: ignore
    order_check_ok = None  # type: ignore
    PortfolioRiskLimits = DailyLossGuard = MT5Session = None  # type: ignore
    configure_bot_logging = get_bot_logger = None  # type: ignore