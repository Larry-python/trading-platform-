from django.db import models
from django.contrib.auth.models import User
from enum import Enum

class UserProfile(models.Model):
    """Extended user profile for trading platform"""
    
    class AccountStatus(models.TextChoices):
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'
        CLOSED = 'closed', 'Closed'
    
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    account_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    initial_balance = models.DecimalField(max_digits=12, decimal_places=2, default=1000.00)
    daily_loss_limit = models.DecimalField(max_digits=12, decimal_places=2, default=100.00)
    account_status = models.CharField(max_length=20, choices=AccountStatus.choices, default=AccountStatus.ACTIVE)
    risk_percentage = models.FloatField(default=2.0)  # % of account per trade
    is_bot_active = models.BooleanField(default=False)
    
    # Strategy selection
    STRATEGY_CHOICES = [
        ('scalping', 'Scalping - Fast, multiple small profits (M1-M5)'),
        ('day_trading', 'Day Trading - Several trades per day (M5-M15)'),
        ('positional', 'Positional Trading - Swing trades, hold days/weeks (M15+)'),
    ]
    trading_strategy = models.CharField(max_length=20, choices=STRATEGY_CHOICES, default='scalping')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.user.username} - ${self.account_balance}"

    @property
    def total_profit_loss(self):
        """Calculate total P&L from trades"""
        from trading.models import Trade
        trades = Trade.objects.filter(user=self.user, status='closed')
        return sum(trade.profit_loss for trade in trades)

    @property
    def win_rate(self):
        """Calculate win rate percentage"""
        from trading.models import Trade
        trades = Trade.objects.filter(user=self.user, status='closed')
        if not trades.exists():
            return 0
        wins = trades.filter(profit_loss__gt=0).count()
        return (wins / trades.count()) * 100


class BrokerAccount(models.Model):
    """Store user's broker credentials"""
    
    class BrokerChoice(models.TextChoices):
        MT5 = 'mt5', 'MetaTrader 5'
        IC_MARKETS = 'ic_markets', 'IC Markets'
        SANDBOX = 'sandbox', 'Sandbox (Demo)'
    
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='broker_account')
    broker_type = models.CharField(max_length=20, choices=BrokerChoice.choices, default=BrokerChoice.SANDBOX)
    login = models.CharField(max_length=50, blank=True, null=True)
    password = models.CharField(max_length=255, blank=True, null=True)  # Ideally encrypted
    server = models.CharField(max_length=100, blank=True, null=True)
    is_verified = models.BooleanField(default=False)
    last_connection = models.DateTimeField(null=True, blank=True)
    connection_status = models.CharField(max_length=20, default='disconnected')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.user.username} - {self.broker_type}"
