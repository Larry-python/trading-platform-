from rest_framework import serializers
from .models import Trade, TradingSignal, DailyStats

class TradeSerializer(serializers.ModelSerializer):
    pips = serializers.ReadOnlyField()
    roi = serializers.ReadOnlyField()
    
    class Meta:
        model = Trade
        fields = ['id', 'symbol', 'trade_type', 'volume', 'entry_price', 'exit_price',
                 'stop_loss', 'take_profit', 'status', 'profit_loss', 'pips', 'roi',
                 'created_at', 'closed_at']

class TradingSignalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradingSignal
        fields = ['id', 'symbol', 'signal_type', 'direction', 'strength', 'entry_price',
                 'timeframe', 'is_executed', 'created_at']

class DailyStatsSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyStats
        fields = ['date', 'trades_count', 'wins', 'losses', 'daily_pnl', 'daily_drawdown']
