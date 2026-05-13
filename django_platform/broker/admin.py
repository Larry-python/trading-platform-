from django.contrib import admin
from .models import Symbol, MarketData

@admin.register(Symbol)
class SymbolAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'bid', 'ask', 'spread']
    list_filter = ['category']
    search_fields = ['name']

@admin.register(MarketData)
class MarketDataAdmin(admin.ModelAdmin):
    list_display = ['symbol', 'timeframe', 'close', 'timestamp']
    list_filter = ['timeframe', 'symbol']
    search_fields = ['symbol__name']
