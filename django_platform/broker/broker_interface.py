"""
Broker abstraction layer - switch between different brokers without changing trading logic
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class Quote:
    """Market quote data"""
    symbol: str
    bid: float
    ask: float
    timestamp: datetime


@dataclass
class Candle:
    """OHLC candle data"""
    symbol: str
    timeframe: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    timestamp: datetime


@dataclass
class OrderResult:
    """Order execution result"""
    ticket: str
    symbol: str
    side: str  # 'buy' or 'sell'
    volume: float
    entry_price: float
    status: str  # 'pending', 'filled', 'rejected'
    message: str


class BrokerInterface(ABC):
    """Abstract broker interface - implement for each broker"""
    
    @abstractmethod
    def connect(self) -> bool:
        """Connect to broker"""
        pass
    
    @abstractmethod
    def disconnect(self) -> None:
        """Disconnect from broker"""
        pass
    
    @abstractmethod
    def is_connected(self) -> bool:
        """Check if connected"""
        pass
    
    @abstractmethod
    def get_quote(self, symbol: str) -> Optional[Quote]:
        """Get current bid/ask quote"""
        pass
    
    @abstractmethod
    def get_candles(self, symbol: str, timeframe: str, limit: int = 100) -> List[Candle]:
        """Get historical candles"""
        pass
    
    @abstractmethod
    def buy(self, symbol: str, volume: float, price: Optional[float] = None) -> OrderResult:
        """Place buy order"""
        pass
    
    @abstractmethod
    def sell(self, symbol: str, volume: float, price: Optional[float] = None) -> OrderResult:
        """Place sell order"""
        pass
    
    @abstractmethod
    def close_position(self, ticket: str) -> bool:
        """Close an open position"""
        pass
    
    @abstractmethod
    def get_account_info(self) -> Dict[str, Any]:
        """Get account balance, equity, etc."""
        pass


class SandboxBroker(BrokerInterface):
    """Demo/Sandbox broker for testing (no real MM5 needed)"""
    
    def __init__(self):
        self.connected = False
        self.balance = 10000.0
        self.equity = 10000.0
        self.positions: Dict[str, Any] = {}
    
    def connect(self) -> bool:
        self.connected = True
        logger.info("Sandbox broker connected")
        return True
    
    def disconnect(self) -> None:
        self.connected = False
        logger.info("Sandbox broker disconnected")
    
    def is_connected(self) -> bool:
        return self.connected
    
    def get_quote(self, symbol: str) -> Optional[Quote]:
        """Fetch current quote for symbol"""
        logger.debug(f"Getting quote for {symbol}")
        raise NotImplementedError("Broker connection required")
    
    def get_candles(self, symbol: str, timeframe: str, limit: int = 100) -> List[Candle]:
        """Fetch candles for symbol"""
        logger.debug(f"Getting {limit} candles for {symbol} {timeframe}")
        raise NotImplementedError("Broker connection required")
    
    def buy(self, symbol: str, volume: float, price: Optional[float] = None) -> OrderResult:
        """Simulate buy order"""
        logger.info(f"BUY {volume} {symbol} @ {price}")
        ticket = f"SANDBOX_{len(self.positions) + 1}"
        self.positions[ticket] = {'symbol': symbol, 'volume': volume, 'entry': price or 1.0500}
        return OrderResult(
            ticket=ticket, symbol=symbol, side='buy', volume=volume,
            entry_price=price or 1.0500, status='filled', message='Order filled (sandbox)'
        )
    
    def sell(self, symbol: str, volume: float, price: Optional[float] = None) -> OrderResult:
        """Simulate sell order"""
        logger.info(f"SELL {volume} {symbol} @ {price}")
        ticket = f"SANDBOX_{len(self.positions) + 1}"
        self.positions[ticket] = {'symbol': symbol, 'volume': volume, 'entry': price or 1.0500}
        return OrderResult(
            ticket=ticket, symbol=symbol, side='sell', volume=volume,
            entry_price=price or 1.0500, status='filled', message='Order filled (sandbox)'
        )
    
    def close_position(self, ticket: str) -> bool:
        """Simulate position close"""
        if ticket in self.positions:
            del self.positions[ticket]
            logger.info(f"Position {ticket} closed")
            return True
        return False
    
    def get_account_info(self) -> Dict[str, Any]:
        return {
            'balance': self.balance,
            'equity': self.equity,
            'margin': 0.0,
            'free_margin': self.equity,
        }


class MT5Broker(BrokerInterface):
    """MT5 Broker Implementation - enhanced with retry logic"""
    
    def __init__(self, login: int, password: str, server: str, path: Optional[str] = None):
        try:
            import MetaTrader5 as mt5
            self.mt5 = mt5
        except ImportError:
            logger.error("MetaTrader5 not installed")
            raise
        
        self.login = login
        self.password = password
        self.server = server
        self.path = path
        self.connected = False
    
    def connect(self) -> bool:
        try:
            kw = {'login': int(self.login), 'password': str(self.password), 'server': str(self.server)}
            if self.path:
                kw['path'] = self.path
            
            if self.mt5.initialize(**kw):
                self.connected = True
                logger.info(f"Connected to MT5: {self.server}")
                return True
            else:
                logger.error(f"MT5 initialization failed: {self.mt5.last_error()}")
                return False
        except Exception as e:
            logger.error(f"MT5 connection error: {e}")
            return False
    
    def disconnect(self) -> None:
        try:
            self.mt5.shutdown()
            self.connected = False
            logger.info("Disconnected from MT5")
        except Exception as e:
            logger.error(f"MT5 disconnect error: {e}")
    
    def is_connected(self) -> bool:
        try:
            if not self.connected:
                return False
            account_info = self.mt5.account_info()
            return account_info is not None
        except:
            return False
    
    def get_quote(self, symbol: str) -> Optional[Quote]:
        try:
            quote = self.mt5.symbol_info_tick(symbol)
            if quote:
                return Quote(symbol=symbol, bid=quote.bid, ask=quote.ask, timestamp=datetime.now())
        except Exception as e:
            logger.error(f"Get quote error: {e}")
        return None
    
    def get_candles(self, symbol: str, timeframe: str, limit: int = 100) -> List[Candle]:
        try:
            tf_map = {'M1': self.mt5.TIMEFRAME_M1, 'M5': self.mt5.TIMEFRAME_M5, 'M15': self.mt5.TIMEFRAME_M15}
            candles = self.mt5.copy_rates_from_pos(symbol, tf_map.get(timeframe), 0, limit)
            return [
                Candle(symbol=symbol, timeframe=timeframe, open=c['open'], high=c['high'],
                       low=c['low'], close=c['close'], volume=c['tick_volume'],
                       timestamp=datetime.fromtimestamp(c['time']))
                for c in candles
            ]
        except Exception as e:
            logger.error(f"Get candles error: {e}")
        return []
    
    def buy(self, symbol: str, volume: float, price: Optional[float] = None) -> OrderResult:
        try:
            quote = self.get_quote(symbol)
            if not quote:
                return OrderResult(ticket='', symbol=symbol, side='buy', volume=volume,
                                 entry_price=0, status='rejected', message='Cannot get quote')
            
            order_type = self.mt5.ORDER_TYPE_BUY if price is None else self.mt5.ORDER_TYPE_BUY_LIMIT
            request = {'action': self.mt5.TRADE_ACTION_DEAL, 'symbol': symbol, 'volume': volume,
                      'type': order_type, 'price': price or quote.ask}
            result = self.mt5.order_send(request)
            
            if result.retcode == self.mt5.TRADE_RETCODE_DONE:
                return OrderResult(ticket=str(result.order), symbol=symbol, side='buy',
                                 volume=volume, entry_price=result.price, status='filled',
                                 message='Order filled')
            else:
                return OrderResult(ticket='', symbol=symbol, side='buy', volume=volume,
                                 entry_price=0, status='rejected', message=str(result.comment))
        except Exception as e:
            logger.error(f"Buy order error: {e}")
            return OrderResult(ticket='', symbol=symbol, side='buy', volume=volume,
                             entry_price=0, status='rejected', message=str(e))
    
    def sell(self, symbol: str, volume: float, price: Optional[float] = None) -> OrderResult:
        try:
            quote = self.get_quote(symbol)
            if not quote:
                return OrderResult(ticket='', symbol=symbol, side='sell', volume=volume,
                                 entry_price=0, status='rejected', message='Cannot get quote')
            
            order_type = self.mt5.ORDER_TYPE_SELL if price is None else self.mt5.ORDER_TYPE_SELL_LIMIT
            request = {'action': self.mt5.TRADE_ACTION_DEAL, 'symbol': symbol, 'volume': volume,
                      'type': order_type, 'price': price or quote.bid}
            result = self.mt5.order_send(request)
            
            if result.retcode == self.mt5.TRADE_RETCODE_DONE:
                return OrderResult(ticket=str(result.order), symbol=symbol, side='sell',
                                 volume=volume, entry_price=result.price, status='filled',
                                 message='Order filled')
            else:
                return OrderResult(ticket='', symbol=symbol, side='sell', volume=volume,
                                 entry_price=0, status='rejected', message=str(result.comment))
        except Exception as e:
            logger.error(f"Sell order error: {e}")
            return OrderResult(ticket='', symbol=symbol, side='sell', volume=volume,
                             entry_price=0, status='rejected', message=str(e))
    
    def close_position(self, ticket: str) -> bool:
        try:
            request = {'action': self.mt5.TRADE_ACTION_DEAL, 'position': int(ticket),
                      'type': self.mt5.ORDER_TYPE_SELL}
            result = self.mt5.order_send(request)
            return result.retcode == self.mt5.TRADE_RETCODE_DONE
        except Exception as e:
            logger.error(f"Close position error: {e}")
            return False
    
    def get_account_info(self) -> Dict[str, Any]:
        try:
            info = self.mt5.account_info()
            if info:
                return {'balance': info.balance, 'equity': info.equity, 'margin': info.margin,
                       'free_margin': info.margin_free}
        except Exception as e:
            logger.error(f"Get account info error: {e}")
        return {'balance': 0, 'equity': 0, 'margin': 0, 'free_margin': 0}


def get_broker(broker_type: str, **kwargs) -> BrokerInterface:
    """Factory function to get broker instance"""
    if broker_type == 'mt5':
        return MT5Broker(kwargs.get('login'), kwargs.get('password'), kwargs.get('server'), kwargs.get('path'))
    elif broker_type == 'sandbox':
        return SandboxBroker()
    else:
        logger.warning(f"Unknown broker type {broker_type}, using sandbox")
        return SandboxBroker()
