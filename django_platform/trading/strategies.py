"""
Multi-strategy trading engine with Scalping, Day Trading, and Positional strategies.
Each strategy uses SMC concepts optimized for its timeframe.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Optional, Any
import logging

logger = logging.getLogger(__name__)


@dataclass
class StrategySignal:
    """Signal from a strategy"""
    direction: str  # 'buy' or 'sell'
    entry_price: float
    stop_loss: float
    take_profit: float
    confidence: float  # 0-100
    reason: str
    required_timeframes: Dict[str, str]  # e.g., {'entry': 'M1', 'confirmation': 'M5'}


class TradingStrategy(ABC):
    """Abstract base class for all trading strategies"""
    
    @abstractmethod
    def detect_signal(self, symbol: str, candles_dict: Dict) -> Optional[StrategySignal]:
        """
        Detect trading signal.
        
        Args:
            symbol: Trading symbol (e.g., 'EURUSD')
            candles_dict: Dictionary with timeframe -> candles data
        
        Returns:
            StrategySignal or None
        """
        pass
    
    @abstractmethod
    def calculate_position_size(self, account_balance: float, risk_pct: float, entry: float, stop_loss: float) -> float:
        """Calculate position size for this strategy"""
        pass
    
    @abstractmethod
    def get_strategy_params(self) -> Dict[str, Any]:
        """Return strategy parameters for API"""
        pass


class ScalpingStrategy(TradingStrategy):
    """
    Scalping Strategy - Fast trades targeting quick profits
    
    Characteristics:
    - Timeframe: M1-M5
    - Hold time: Minutes
    - Target: 5-20 pips per trade
    - Trades per day: 10-50
    - SMC focus: Order blocks on M1, micro-liquidity sweeps
    
    Logic:
    1. Entry TF: M1 (ultra-fast entry signals)
    2. Confirmation TF: M5 (verify with FVG/Order Block)
    3. Tight stops (3-5 pips)
    4. Quick profit targets (5-10 pips)
    """
    
    def __init__(self):
        self.name = 'Scalping'
        self.entry_tf = 'M1'
        self.confirmation_tf = 'M5'
        self.min_stop_loss_pips = 3
        self.max_stop_loss_pips = 5
        self.target_pips = 5  # 5-10 pips profit
        self.max_target_pips = 10
        self.atr_multiplier = 0.5  # Tight risk
        self.fib_zone_tolerance = 0.236  # 23.6% pullback only
        self.order_block_lookback = 5  # Recent order blocks
        self.max_trades_per_symbol = 5  # Limit concurrent scalps
    
    def detect_signal(self, symbol: str, candles_dict: Dict) -> Optional[StrategySignal]:
        """
        Scalping signal: Tight order block + FVG on M5, micro-BOS on M1
        """
        try:
            # Require both M1 and M5 data
            if 'M1' not in candles_dict or 'M5' not in candles_dict:
                return None
            
            m1_candles = candles_dict['M1']
            m5_candles = candles_dict['M5']
            
            # Import here to avoid circular imports
            from signal_detection import (
                detect_order_block, get_best_fvg, detect_liquidity_grab,
                detect_mss, is_bos
            )
            
            # ✓ Step 1: M5 confirmation - Order Block or FVG
            has_ob = detect_order_block(symbol, m5_candles, 'buy')
            has_fvg = get_best_fvg(symbol, m5_candles, 'buy')
            
            if not (has_ob or has_fvg):
                logger.debug(f"[{symbol}] Scalping: No OB/FVG on M5")
                return None
            
            # ✓ Step 2: M1 confirmation - Micro BOS or Liquidity grab
            direction = 'buy' if has_ob or has_fvg else 'sell'
            micro_bos = is_bos(m1_candles)
            liq_grab = detect_liquidity_grab(m1_candles, direction)
            
            if not (micro_bos or liq_grab):
                logger.debug(f"[{symbol}] Scalping: No micro-BOS/liq-grab on M1")
                return None
            
            # Get current price
            current_price = m1_candles.iloc[-1]['close'] if hasattr(m1_candles, 'iloc') else m1_candles[-1]['close']
            
            # ✓ Step 3: Calculate tight stops and targets
            stop_loss = current_price - (self.min_stop_loss_pips * 0.0001)  # 3 pips down
            take_profit = current_price + (self.target_pips * 0.0001)  # 5 pips up
            
            confidence = 85.0 if (has_ob and has_fvg and liq_grab) else 75.0
            
            reason = f"Scalping: OB={bool(has_ob)}, FVG={bool(has_fvg)}, LiqGrab={bool(liq_grab)}"
            
            return StrategySignal(
                direction='buy',
                entry_price=float(current_price),
                stop_loss=float(stop_loss),
                take_profit=float(take_profit),
                confidence=confidence,
                reason=reason,
                required_timeframes={'entry': 'M1', 'confirmation': 'M5'}
            )
        
        except Exception as e:
            logger.error(f"[{symbol}] Scalping signal error: {e}")
            return None
    
    def calculate_position_size(self, account_balance: float, risk_pct: float, entry: float, stop_loss: float) -> float:
        """Scalping: Smaller position size, tighter risk"""
        # Use 50% of normal risk for scalping
        scalping_risk = risk_pct * 0.5
        
        if stop_loss == 0 or entry == 0:
            return 0.01
        
        risk_amount = (account_balance * scalping_risk) / 100
        pip_difference = abs(entry - stop_loss) * 10000
        
        if pip_difference == 0:
            return 0.01
        
        position_size = risk_amount / pip_difference
        # Scalp smaller: 0.01 - 0.5 lots
        return max(0.01, min(position_size, 0.5))
    
    def get_strategy_params(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'entry_tf': self.entry_tf,
            'confirmation_tf': self.confirmation_tf,
            'stop_loss_pips': f"{self.min_stop_loss_pips}-{self.max_stop_loss_pips}",
            'target_pips': f"{self.target_pips}-{self.max_target_pips}",
            'max_trades_per_symbol': self.max_trades_per_symbol,
            'trade_duration': 'Minutes',
            'trades_per_day': '10-50',
            'risk_management': 'Tight stops, quick exits',
        }


class DayTradingStrategy(TradingStrategy):
    """
    Day Trading Strategy - Multiple trades per day
    
    Characteristics:
    - Timeframe: M5-M15
    - Hold time: Hours
    - Target: 20-50 pips per trade
    - Trades per day: 2-5
    - SMC focus: Order blocks on M15, confluence zones
    
    Logic:
    1. Entry TF: M5 (balanced entry)
    2. Confirmation TF: M15 (strong market structure)
    3. Moderate stops (10-15 pips)
    4. Medium profit targets (20-50 pips)
    5. Uses full fibonacci levels + SMC confluence
    """
    
    def __init__(self):
        self.name = 'Day Trading'
        self.entry_tf = 'M5'
        self.confirmation_tf = 'M15'
        self.min_stop_loss_pips = 10
        self.max_stop_loss_pips = 15
        self.target_pips = 20
        self.max_target_pips = 50
        self.atr_multiplier = 1.0  # Standard risk
        self.fib_zone_tolerance = 0.618  # Full fibonacci levels (23.6%-61.8%)
        self.order_block_lookback = 10
        self.max_trades_per_symbol = 3
        self.confluence_minimum = 2  # Require at least 2 confluences
    
    def detect_signal(self, symbol: str, candles_dict: Dict) -> Optional[StrategySignal]:
        """
        Day trading signal: Multiple SMC confluences (OB + FVG + LiqGrab)
        """
        try:
            if 'M5' not in candles_dict or 'M15' not in candles_dict:
                return None
            
            m5_candles = candles_dict['M5']
            m15_candles = candles_dict['M15']
            
            from signal_detection import (
                detect_order_block, get_best_fvg, detect_liquidity_grab,
                fib_pullback_zone_from_swing
            )
            
            # ✓ Step 1: M15 structure and OB
            ob_m15 = detect_order_block(symbol, m15_candles, 'buy')
            fvg_m15 = get_best_fvg(symbol, m15_candles, 'buy')
            
            # ✓ Step 2: M5 confirmation
            liq_grab_m5 = detect_liquidity_grab(m5_candles, 'buy')
            
            # ✓ Step 3: Fibonacci confluence
            fib_zone = fib_pullback_zone_from_swing(m15_candles, 'buy')
            
            # Count confluences
            confluences = sum([bool(ob_m15), bool(fvg_m15), bool(liq_grab_m5)])
            
            if confluences < self.confluence_minimum:
                logger.debug(f"[{symbol}] Day Trading: Only {confluences} confluences (need {self.confluence_minimum})")
                return None
            
            current_price = m5_candles.iloc[-1]['close'] if hasattr(m5_candles, 'iloc') else m5_candles[-1]['close']
            
            # ✓ Step 4: Calculate stops and targets
            stop_loss = current_price - (self.min_stop_loss_pips * 0.0001)  # 10-15 pips
            take_profit = current_price + (self.target_pips * 0.0001)  # 20-50 pips
            
            confidence = 70.0 + (confluences * 10)  # Higher confidence with more confluences
            
            reason = f"Day Trading: OB={bool(ob_m15)}, FVG={bool(fvg_m15)}, LiqGrab={bool(liq_grab_m5)}, Confluences={confluences}"
            
            return StrategySignal(
                direction='buy',
                entry_price=float(current_price),
                stop_loss=float(stop_loss),
                take_profit=float(take_profit),
                confidence=confidence,
                reason=reason,
                required_timeframes={'entry': 'M5', 'confirmation': 'M15'}
            )
        
        except Exception as e:
            logger.error(f"[{symbol}] Day Trading signal error: {e}")
            return None
    
    def calculate_position_size(self, account_balance: float, risk_pct: float, entry: float, stop_loss: float) -> float:
        """Day trading: Standard position sizing"""
        if stop_loss == 0 or entry == 0:
            return 0.01
        
        risk_amount = (account_balance * risk_pct) / 100
        pip_difference = abs(entry - stop_loss) * 10000
        
        if pip_difference == 0:
            return 0.01
        
        position_size = risk_amount / pip_difference
        # Day trade: 0.1 - 2.0 lots
        return max(0.1, min(position_size, 2.0))
    
    def get_strategy_params(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'entry_tf': self.entry_tf,
            'confirmation_tf': self.confirmation_tf,
            'stop_loss_pips': f"{self.min_stop_loss_pips}-{self.max_stop_loss_pips}",
            'target_pips': f"{self.target_pips}-{self.max_target_pips}",
            'confluence_minimum': self.confluence_minimum,
            'max_trades_per_symbol': self.max_trades_per_symbol,
            'trade_duration': 'Hours',
            'trades_per_day': '2-5',
            'risk_management': 'SMC confluence confirmation',
        }


class PositionalTradingStrategy(TradingStrategy):
    """
    Positional (Swing) Trading Strategy - Long-term holds
    
    Characteristics:
    - Timeframe: M15-H1
    - Hold time: Days to weeks
    - Target: 100-500 pips per trade
    - Trades per week: 1-3
    - SMC focus: Major order blocks, support/resistance zones
    
    Logic:
    1. Entry TF: M15 (confirmed multi-timeframe setup)
    2. Confirmation TF: H1 (strong daily bias)
    3. Wide stops (30-50 pips)
    4. Large profit targets (100+ pips)
    5. Risk/reward minimum 1:3
    6. Holds until TP or structural break
    """
    
    def __init__(self):
        self.name = 'Positional'
        self.entry_tf = 'M15'
        self.confirmation_tf = 'H1'
        self.min_stop_loss_pips = 30
        self.max_stop_loss_pips = 50
        self.target_pips = 100
        self.max_target_pips = 500
        self.atr_multiplier = 1.5  # Wider risk tolerance
        self.fib_zone_tolerance = 0.786  # Deep retracement (78.6% allowed)
        self.order_block_lookback = 20  # Older but stronger OBs
        self.max_trades_per_symbol = 1  # One position per symbol max
        self.min_risk_reward = 3.0  # Require 1:3 minimum
    
    def detect_signal(self, symbol: str, candles_dict: Dict) -> Optional[StrategySignal]:
        """
        Positional signal: Strong multi-timeframe confluence on major OBs
        """
        try:
            if 'M15' not in candles_dict or 'H1' not in candles_dict:
                return None
            
            m15_candles = candles_dict['M15']
            h1_candles = candles_dict['H1']
            
            from signal_detection import (
                detect_order_block, get_best_fvg, detect_mss,
                fib_pullback_zone_from_swing
            )
            
            # ✓ Step 1: H1 (Daily bias)
            mss_h1 = detect_mss(h1_candles)  # Market structure shift on H1
            ob_h1 = detect_order_block(symbol, h1_candles, 'buy')
            
            if mss_h1 != 'buy' or not ob_h1:
                logger.debug(f"[{symbol}] Positional: No H1 setup (MSS={mss_h1}, OB={bool(ob_h1)})")
                return None
            
            # ✓ Step 2: M15 entry confirmation
            fvg_m15 = get_best_fvg(symbol, m15_candles, 'buy')
            ob_m15 = detect_order_block(symbol, m15_candles, 'buy')
            
            if not (fvg_m15 or ob_m15):
                logger.debug(f"[{symbol}] Positional: No M15 entry (FVG={bool(fvg_m15)}, OB={bool(ob_m15)})")
                return None
            
            # ✓ Step 3: Check risk/reward
            current_price = m15_candles.iloc[-1]['close'] if hasattr(m15_candles, 'iloc') else m15_candles[-1]['close']
            stop_loss = current_price - (self.min_stop_loss_pips * 0.0001)
            take_profit = current_price + (self.target_pips * 0.0001)
            
            actual_risk_reward = (take_profit - current_price) / abs(current_price - stop_loss)
            
            if actual_risk_reward < self.min_risk_reward:
                logger.debug(f"[{symbol}] Positional: RR {actual_risk_reward:.2f} < {self.min_risk_reward}")
                return None
            
            confidence = 90.0  # High confidence for multi-timeframe setup
            reason = f"Positional: H1 MSS={mss_h1}, OB={bool(ob_h1)}, M15 FVG={bool(fvg_m15)}, RR={actual_risk_reward:.2f}"
            
            return StrategySignal(
                direction='buy',
                entry_price=float(current_price),
                stop_loss=float(stop_loss),
                take_profit=float(take_profit),
                confidence=confidence,
                reason=reason,
                required_timeframes={'entry': 'M15', 'confirmation': 'H1', 'bias': 'Daily'}
            )
        
        except Exception as e:
            logger.error(f"[{symbol}] Positional signal error: {e}")
            return None
    
    def calculate_position_size(self, account_balance: float, risk_pct: float, entry: float, stop_loss: float) -> float:
        """Positional: Fewer but larger positions"""
        if stop_loss == 0 or entry == 0:
            return 0.1
        
        risk_amount = (account_balance * risk_pct) / 100
        pip_difference = abs(entry - stop_loss) * 10000
        
        if pip_difference == 0:
            return 0.1
        
        position_size = risk_amount / pip_difference
        # Positional: 0.5 - 5.0 lots
        return max(0.5, min(position_size, 5.0))
    
    def get_strategy_params(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'entry_tf': self.entry_tf,
            'confirmation_tf': self.confirmation_tf,
            'stop_loss_pips': f"{self.min_stop_loss_pips}-{self.max_stop_loss_pips}",
            'target_pips': f"{self.target_pips}-{self.max_target_pips}",
            'min_risk_reward': f"1:{self.min_risk_reward}",
            'max_trades_per_symbol': self.max_trades_per_symbol,
            'trade_duration': 'Days to Weeks',
            'trades_per_week': '1-3',
            'risk_management': 'Multi-timeframe confluence, strict R:R',
        }


class StrategyFactory:
    """Factory to get the right strategy for a user"""
    
    _strategies = {
        'scalping': ScalpingStrategy,
        'day_trading': DayTradingStrategy,
        'positional': PositionalTradingStrategy,
    }
    
    @classmethod
    def get_strategy(cls, strategy_name: str) -> TradingStrategy:
        """Get strategy instance by name"""
        strategy_class = cls._strategies.get(strategy_name.lower())
        if not strategy_class:
            logger.warning(f"Unknown strategy {strategy_name}, defaulting to scalping")
            return ScalpingStrategy()
        return strategy_class()
    
    @classmethod
    def get_available_strategies(cls) -> Dict[str, TradingStrategy]:
        """Get all available strategies"""
        return {
            name: strategy_class()
            for name, strategy_class in cls._strategies.items()
        }
