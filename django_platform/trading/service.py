from decimal import Decimal
from datetime import datetime, timedelta
import logging
from typing import Optional, Dict, TYPE_CHECKING

from .strategies import StrategyFactory, StrategySignal

if TYPE_CHECKING:
    from .models import Trade

logger = logging.getLogger(__name__)


class TradingService:
    """
    Core trading logic service - integrates multi-strategy support with SMC concepts.
    Each user can choose: Scalping, Day Trading, or Positional trading.
    """
    
    def __init__(self, user, broker):
        self.user = user
        self.broker = broker
        self.profile = user.profile
        self.risk_percentage = self.profile.risk_percentage
        
        # Get the strategy for this user
        trading_strategy = getattr(self.profile, 'trading_strategy', 'scalping')
        self.strategy = StrategyFactory.get_strategy(trading_strategy)
        logger.info(f"[{user.username}] Using {self.strategy.name} strategy")
    
    def calculate_position_size(self, account_balance: float, risk_pct: float, entry: float, stop_loss: float) -> float:
        """Calculate position size based on risk percentage"""
        if stop_loss == 0 or entry == 0:
            return 0
        
        risk_amount = (account_balance * risk_pct) / 100
        pip_difference = abs(entry - stop_loss) * 10000  # For forex
        if pip_difference == 0:
            return 0.01  # Minimum
        
        position_size = risk_amount / pip_difference
        return max(0.01, min(position_size, 10.0))  # Limit 0.01 - 10.0
    
    def detect_fib_pullback(self, candles, fib_low=0.5, fib_high=0.618):
        """Detect fibonacci pullback patterns"""
        if len(candles) < 30:
            return None
        
        # Find recent high and low
        high_idx = max(range(len(candles)), key=lambda i: candles[i].high)
        low_idx = min(range(len(candles)), key=lambda i: candles[i].low)
        
        # Calculate fib levels
        recent_high = candles[high_idx].high
        recent_low = candles[low_idx].low
        fib_range = recent_high - recent_low
        
        fib_level_low = recent_high - (fib_range * fib_low)
        fib_level_high = recent_high - (fib_range * fib_high)
        
        # Check if current price is in pullback zone
        current_close = candles[-1].close
        in_pullback = fib_level_low <= current_close <= fib_level_high
        
        if in_pullback:
            return {
                'type': 'fib_pullback',
                'level': fib_level_low,
                'strength': 75.0,
            }
        return None
    
    def validate_spread(self, quote, max_spread_pips=1.5):
        """Check if spread is acceptable"""
        spread = (quote.ask - quote.bid) * 10000
        return spread <= max_spread_pips
    
    def check_daily_loss_limit(self):
        """Verify daily loss limit not exceeded"""
        from .models import DailyStats
        from django.utils import timezone
        
        today = timezone.now().date()
        stats, _ = DailyStats.objects.get_or_create(user=self.user, date=today)
        
        return stats.daily_pnl > (-self.profile.daily_loss_limit)
    
    def execute_trade(self, symbol: str, direction: str, entry: float, stop_loss: float, take_profit: float):
        """Execute trade with risk management"""
        from .models import Trade, TradingSignal
        
        # Validations
        if not self.check_daily_loss_limit():
            logger.warning(f"Daily loss limit exceeded for {self.user.username}")
            return None
        
        account_info = self.broker.get_account_info()
        position_size = self.calculate_position_size(account_info['balance'], self.risk_percentage, entry, stop_loss)
        
        # Place order
        if direction == 'up':
            result = self.broker.buy(symbol, position_size, entry)
        else:
            result = self.broker.sell(symbol, position_size, entry)
        
        if result.status != 'filled':
            logger.error(f"Order failed: {result.message}")
            return None
        
        # Record trade
        trade = Trade.objects.create(
            user=self.user,
            symbol=symbol,
            trade_type='buy' if direction == 'up' else 'sell',
            volume=Decimal(str(position_size)),
            entry_price=Decimal(str(entry)),
            stop_loss=Decimal(str(stop_loss)),
            take_profit=Decimal(str(take_profit)),
            status='open',
            ticket=result.ticket,
            opened_at=datetime.now(),
        )
        
        logger.info(f"Trade opened: {trade}")
        return trade
    
    def detect_strategy_signal(self, symbol: str, candles_dict: Dict) -> Optional[StrategySignal]:
        """
        Detect trading signal using the user's selected strategy.
        
        Args:
            symbol: Trading symbol (e.g., 'EURUSD')
            candles_dict: Dict with timeframes as keys and candle data as values
                         Example: {'M1': candles_m1, 'M5': candles_m5, 'M15': candles_m15, 'H1': candles_h1}
        
        Returns:
            StrategySignal or None
        """
        try:
            signal = self.strategy.detect_signal(symbol, candles_dict)
            if signal:
                logger.info(f"[{symbol}] {self.strategy.name} signal detected: {signal.reason}")
            return signal
        except Exception as e:
            logger.error(f"[{symbol}] Signal detection error: {e}")
            return None
    
    def execute_signal(self, signal: StrategySignal, symbol: str) -> Optional['Trade']:
        """
        Execute a strategy signal as a real trade.
        
        Args:
            signal: StrategySignal from strategy detection
            symbol: Trading symbol
        
        Returns:
            Trade object or None if execution failed
        """
        from .models import Trade
        
        try:
            # Validate daily loss limit
            if not self.check_daily_loss_limit():
                logger.warning(f"[{symbol}] Daily loss limit exceeded for {self.user.username}")
                return None
            
            # Use strategy-specific position sizing
            account_info = self.broker.get_account_info()
            position_size = self.strategy.calculate_position_size(
                account_info['balance'],
                self.risk_percentage,
                signal.entry_price,
                signal.stop_loss
            )
            
            # Place broker order
            if signal.direction == 'buy':
                result = self.broker.buy(symbol, position_size, signal.entry_price)
            else:
                result = self.broker.sell(symbol, position_size, signal.entry_price)
            
            if result.status != 'filled':
                logger.error(f"[{symbol}] Order failed: {result.message}")
                return None
            
            # Record trade with strategy info
            trade = Trade.objects.create(
                user=self.user,
                symbol=symbol,
                trade_type='buy' if signal.direction == 'buy' else 'sell',
                volume=Decimal(str(position_size)),
                entry_price=Decimal(str(signal.entry_price)),
                stop_loss=Decimal(str(signal.stop_loss)),
                take_profit=Decimal(str(signal.take_profit)),
                status='open',
                ticket=result.ticket,
                strategy=self.profile.trading_strategy,
                opened_at=datetime.now(),
            )
            
            logger.info(f"[{symbol}] Trade executed via {self.strategy.name}: {trade}")
            return trade
        
        except Exception as e:
            logger.error(f"[{symbol}] Trade execution error: {e}")
            return None
    
    def get_strategy_info(self) -> Dict:
        """Get current strategy info for client dashboard"""
        return {
            'strategy_name': self.strategy.name,
            'parameters': self.strategy.get_strategy_params(),
            'active_for_user': self.profile.trading_strategy,
        }
