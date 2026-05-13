from rest_framework import serializers
from .models import Symbol, MarketData

class SymbolSerializer(serializers.ModelSerializer):
    class Meta:
        model = Symbol
        fields = ['name', 'description', 'category', 'bid', 'ask', 'spread']

class MarketDataSerializer(serializers.ModelSerializer):
    symbol_name = serializers.CharField(source='symbol.name', read_only=True)
    
    class Meta:
        model = MarketData
        fields = ['symbol_name', 'timeframe', 'open_price', 'high', 'low', 'close', 'volume', 'timestamp']
