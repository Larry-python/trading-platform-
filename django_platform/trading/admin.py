from django.contrib import admin
from .models import Trade, TradingSignal, DailyStats

@admin.register(Trade)
class TradeAdmin(admin.ModelAdmin):
    list_display = ['user', 'symbol', 'trade_type', 'status', 'entry_price', 'profit_loss', 'created_at']
    list_filter = ['status', 'trade_type', 'created_at']
    search_fields = ['user__username', 'symbol']
    readonly_fields = ['profit_loss', 'ticket']

@admin.register(TradingSignal)
class TradingSignalAdmin(admin.ModelAdmin):
    list_display = ['user', 'symbol', 'signal_type', 'direction', 'strength', 'created_at']
    list_filter = ['signal_type', 'is_executed']
    search_fields = ['user__username', 'symbol']

@admin.register(DailyStats)
class DailyStatsAdmin(admin.ModelAdmin):
    list_display = ['user', 'date', 'trades_count', 'wins', 'losses', 'daily_pnl']
    list_filter = ['date']
    search_fields = ['user__username']
