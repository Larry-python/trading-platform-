from django.db import models

class Symbol(models.Model):
    """Available trading symbols"""
    name = models.CharField(max_length=20, unique=True)
    description = models.CharField(max_length=200)
    category = models.CharField(max_length=50, choices=[
        ('forex', 'Forex'),
        ('crypto', 'Cryptocurrency'),
        ('commodity', 'Commodity'),
    ])
    bid = models.FloatField(null=True)
    ask = models.FloatField(null=True)
    spread = models.FloatField(null=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return self.name

class MarketData(models.Model):
    """OHLC market data"""
    symbol = models.ForeignKey(Symbol, on_delete=models.CASCADE)
    timeframe = models.CharField(max_length=10, choices=[
        ('M1', 'Minute'),
        ('M5', '5 Minutes'),
        ('M15', '15 Minutes'),
        ('H1', 'Hour'),
        ('D1', 'Daily'),
    ])
    open_price = models.FloatField()
    high = models.FloatField()
    low = models.FloatField()
    close = models.FloatField()
    volume = models.FloatField()
    timestamp = models.DateTimeField(db_index=True)
    
    class Meta:
        unique_together = ['symbol', 'timeframe', 'timestamp']
        ordering = ['-timestamp']
    
    def __str__(self):
        return f"{self.symbol.name} {self.timeframe} {self.timestamp}"
