from django.db import models
from django.contrib.auth.models import User
from decimal import Decimal

class Trade(models.Model):
    """Individual trade record"""
    
    class TradeStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        OPEN = 'open', 'Open'
        CLOSED = 'closed', 'Closed'
        CANCELLED = 'cancelled', 'Cancelled'
    
    class TradeType(models.TextChoices):
        BUY = 'buy', 'Buy'
        SELL = 'sell', 'Sell'
    
    class Strategy(models.TextChoices):
        SCALPING = 'scalping', 'Scalping'
        DAY_TRADING = 'day_trading', 'Day Trading'
        POSITIONAL = 'positional', 'Positional Trading'
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='trades')
    symbol = models.CharField(max_length=20)
    trade_type = models.CharField(max_length=10, choices=TradeType.choices)
    volume = models.DecimalField(max_digits=10, decimal_places=2)
    entry_price = models.DecimalField(max_digits=12, decimal_places=5)
    exit_price = models.DecimalField(max_digits=12, decimal_places=5, null=True, blank=True)
    stop_loss = models.DecimalField(max_digits=12, decimal_places=5, null=True, blank=True)
    take_profit = models.DecimalField(max_digits=12, decimal_places=5, null=True, blank=True)
    status = models.CharField(max_length=20, choices=TradeStatus.choices, default=TradeStatus.PENDING)
    ticket = models.CharField(max_length=50, unique=True, null=True, blank=True)
    profit_loss = models.DecimalField(max_digits=12, decimal_places=2, default=0, null=True, blank=True)
    commission = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    strategy = models.CharField(max_length=20, choices=Strategy.choices, default=Strategy.SCALPING)
    created_at = models.DateTimeField(auto_now_add=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'status']), models.Index(fields=['created_at'])]
    
    def __str__(self):
        return f"{self.user.username} - {self.symbol} {self.trade_type} @ {self.entry_price}"
    
    @property
    def pips(self):
        """Calculate pips for forex pairs"""
        if self.exit_price and self.entry_price:
            return (self.exit_price - self.entry_price) * 10000
        return None
    
    @property
    def roi(self):
        """Calculate return on investment percentage"""
        if self.exit_price and self.entry_price:
            return ((self.exit_price - self.entry_price) / self.entry_price) * 100
        return None


class TradingSignal(models.Model):
    """Detected trading signals (entries)"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='signals')
    symbol = models.CharField(max_length=20)
    signal_type = models.CharField(max_length=20, choices=[
        ('fib_pullback', 'Fib Pullback'),
        ('momentum', 'Momentum'),
        ('breakout', 'Breakout'),
    ])
    direction = models.CharField(max_length=10, choices=[('up', 'Up'), ('down', 'Down')])
    strength = models.FloatField(default=0.0)  # 0-100 confidence score
    entry_price = models.DecimalField(max_digits=12, decimal_places=5)
    timeframe = models.CharField(max_length=10)
    is_executed = models.BooleanField(default=False)
    trade = models.OneToOneField(Trade, on_delete=models.SET_NULL, null=True, blank=True, related_name='signal')
    created_at = models.DateTimeField(auto_now_add=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.symbol} {self.signal_type} {self.direction}"


class DailyStats(models.Model):
    """Daily trading statistics per user"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='daily_stats')
    date = models.DateField()
    trades_count = models.IntegerField(default=0)
    wins = models.IntegerField(default=0)
    losses = models.IntegerField(default=0)
    daily_pnl = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    daily_drawdown = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['user', 'date']
        ordering = ['-date']
    
    def __str__(self):
        return f"{self.user.username} - {self.date}"
