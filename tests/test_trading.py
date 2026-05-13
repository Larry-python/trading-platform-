import builtins
import types
import pytest
import pandas as pd
import numpy as np
import os, sys

# ensure workspace root is on the module search path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import trading


class DummySymbolInfo:
    def __init__(self, point=0.0001, digits=5, bid=1.23, ask=1.24, visible=True):
        self.point = point
        self.digits = digits
        self.bid = bid
        self.ask = ask
        self.visible = visible
        self.name = "DUMMY"


class DummyTick:
    def __init__(self, bid=1.23, ask=1.24):
        self.bid = bid
        self.ask = ask


def setup_dummy_mt5(monkeypatch):
    """Monkeypatch the `trading.mt5` module with a simple dummy object."""
    dummy = types.SimpleNamespace()

    def symbol_info(symbol):
        # always return basic info
        return DummySymbolInfo()

    def symbol_info_tick(symbol):
        return DummyTick()

    def symbol_select(symbol, select=True):
        return True

    def copy_rates_from_pos(symbol, timeframe, pos, count):
        # build a fake numpy record array with necessary fields
        data = np.zeros(count, dtype=[('time', 'i8'), ('open', 'f8'), ('high', 'f8'), ('low', 'f8'), ('close', 'f8')])
        now = pd.Timestamp('2026-01-01T00:00:00').timestamp()
        for i in range(count):
            data['time'][i] = int(now + i * 60)
            data['open'][i] = 1.0 + 0.001 * i
            data['high'][i] = 1.0 + 0.002 * i
            data['low'][i] = 1.0 + 0.0005 * i
            data['close'][i] = 1.0 + 0.0012 * i
        return data

    def positions_get(ticket=None):
        return []

    def order_send(req):
        return types.SimpleNamespace(retcode=0)

    def last_error():
        return 0

    # Add constants
    dummy.TIMEFRAME_M1 = 1
    dummy.TIMEFRAME_M5 = 5
    dummy.TIMEFRAME_M15 = 15
    dummy.TIMEFRAME_H1 = 60
    dummy.ORDER_TYPE_BUY = 0
    dummy.ORDER_TYPE_SELL = 1
    dummy.ORDER_TYPE_BUY_LIMIT = 2
    dummy.ORDER_TYPE_SELL_LIMIT = 3
    dummy.TRADE_ACTION_PENDING = 4
    dummy.TRADE_ACTION_DEAL = 5
    dummy.ORDER_TIME_GTC = 6
    dummy.ORDER_FILLING_IOC = 7
    dummy.ORDER_FILLING_RETURN = 8
    dummy.POSITION_TYPE_BUY = 0
    dummy.POSITION_TYPE_SELL = 1
    dummy.TRADE_RETCODE_DONE = 10009

    dummy.symbol_info = symbol_info
    dummy.symbol_info_tick = symbol_info_tick
    dummy.symbol_select = symbol_select
    dummy.copy_rates_from_pos = copy_rates_from_pos
    dummy.positions_get = positions_get
    dummy.order_send = order_send
    dummy.last_error = last_error

    monkeypatch.setattr(trading, 'mt5', dummy)
    return dummy


def test_time_helpers():
    assert isinstance(trading.is_weekday(), bool)
    assert isinstance(trading.is_weekend(), bool)


def test_session_and_news(monkeypatch):
    # simply ensure no exceptions with dummy token and empty response
    monkeypatch.setattr(trading, 'EMAIL', 'x')
    monkeypatch.setattr(trading, 'PASSWORD', 'x')
    # monkeypatch requests to avoid network
    class DummyResp:
        def __init__(self, data):
            self._data = data
        def json(self):
            return self._data
        def raise_for_status(self):
            pass
    monkeypatch.setattr(trading.requests, 'get', lambda url, timeout=None: DummyResp({'error': False, 'session': 'tok'}))
    tok = trading.get_session_token('x', 'x')
    assert tok == 'tok'
    monkeypatch.setattr(trading.requests, 'get', lambda url, timeout=None: DummyResp({'calendar': []}))
    assert trading.high_impact_news_soon('EURUSD') is False


def test_price_and_spread(monkeypatch):
    dummy = setup_dummy_mt5(monkeypatch)
    ok = trading.spread_ok('EURUSD')
    assert isinstance(ok, bool)
    assert trading.pips_from_price_delta('EURUSD', DummySymbolInfo(point=0.0001), 0.0002) == 2.0


def test_pip_size_and_atr():
    info = DummySymbolInfo(point=0.0001)
    assert trading.get_pip_size(info) == 0.0001
    # jpy fallback
    assert trading.get_pip_size('USDJPY') == 0.01
    # atr test
    df = pd.DataFrame({'high':[1,2,3,4], 'low':[0,1,2,3], 'close':[0.5,1.5,2.5,3.5]})
    assert trading.get_atr(df, period=2) is not None


def test_fib_and_pullback():
    # make a df with simple swing
    # pandas 3.0 deprecated the 'T' frequency string; use 'min' instead.
    rng = pd.date_range('2026-01-01', periods=100, freq='min')
    df = pd.DataFrame({'high':np.linspace(1,2,100), 'low':np.linspace(0.5,1.5,100)}, index=rng)
    swing_high, swing_low = trading.last_swing_high_low_from_df(df, lookback=30)
    assert swing_high >= swing_low
    zone = trading.fib_pullback_zone_from_swing(df, 'buy')
    assert isinstance(zone, tuple) and len(zone)==2
    assert trading.in_pullback_zone((zone[0]+zone[1])/2, zone)


def test_fvgs_and_best(monkeypatch):
    # simple feed with gap
    rng = pd.date_range('2026-01-01', periods=10, freq='min')
    df = pd.DataFrame({'open':np.arange(10),'high':np.arange(10)+0.5,'low':np.arange(10)-0.5,'close':np.arange(10)+0.2}, index=rng)
    fvgs = trading.find_fvgs(df, lookback=10)
    assert isinstance(fvgs, list)
    # best fvg with dummy mt5
    dummy = setup_dummy_mt5(monkeypatch)
    best = trading.get_best_fvg('EURUSD', df, 'buy')
    assert best is None or isinstance(best, dict)


def test_bos_and_mss():
    rng = pd.date_range('2026-01-01', periods=20, freq='min')
    values = np.arange(20)
    df = pd.DataFrame({'high':values, 'low':values-1, 'open':values-0.5, 'close':values+0.5}, index=rng)
    assert trading.is_bos(df[:5]) is None or trading.is_bos(df[:5]) in ("buy","sell",None)
    assert trading.detect_mss(df[:10]) in ("buy","sell",None)


def test_order_block(monkeypatch):
    dummy = setup_dummy_mt5(monkeypatch)
    rng = pd.date_range('2026-01-01', periods=50, freq='min')
    rng_values = np.random.rand(50)
    df = pd.DataFrame({'open':rng_values, 'high':rng_values+0.1, 'low':rng_values-0.1, 'close':rng_values+0.05}, index=rng)
    ob = trading.detect_order_block('EURUSD', df, 'buy')
    assert ob is None or hasattr(ob, 'high')


def test_consolidation_and_momentum(monkeypatch):
    monkeypatch.setattr(trading, 'mt5', types.SimpleNamespace(symbol_info=lambda s: DummySymbolInfo(), symbol_info_tick=lambda s: DummyTick()))
    rng = pd.date_range('2026-01-01', periods=30, freq='min')
    rng_values = np.linspace(1,1.1,30)
    df = pd.DataFrame({'open':rng_values, 'high':rng_values+0.01, 'low':rng_values-0.01, 'close':rng_values}, index=rng)
    assert trading.is_consolidation(df, lookback=10) in (True, False)
    assert trading.ltf_momentum_ok(df, 'buy') in (True, False)


def test_market_state_and_pullback(monkeypatch):
    dummy = setup_dummy_mt5(monkeypatch)
    # use simple df for entry
    rng = pd.date_range('2026-01-01', periods=30, freq='min')
    df = pd.DataFrame({'open':np.arange(30),'high':np.arange(30)+1,'low':np.arange(30)-1,'close':np.arange(30)+0.5}, index=rng)
    ok, reason = trading.market_state_ok('EURUSD', df, 'buy')
    assert isinstance(ok, bool)
    # use pullback helper
    zone = trading.pullback_with_confluence('EURUSD', df, df, 'buy', price=1.0)
    assert zone is None or isinstance(zone, dict)

# additional tests could follow
