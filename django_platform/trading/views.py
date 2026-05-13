from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Q
from .models import Trade, TradingSignal, DailyStats
from .serializers import TradeSerializer, TradingSignalSerializer, DailyStatsSerializer
from .strategies import StrategyFactory


class TradeViewSet(viewsets.ModelViewSet):
    """Manage user trades"""
    serializer_class = TradeSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['status', 'symbol', 'trade_type', 'strategy']
    
    def get_queryset(self):
        return Trade.objects.filter(user=self.request.user).order_by('-created_at')
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """Get trading statistics"""
        trades = self.get_queryset().filter(status='closed')
        total = trades.count()
        wins = trades.filter(profit_loss__gt=0).count()
        losses = trades.filter(profit_loss__lt=0).count()
        total_pnl = sum(t.profit_loss for t in trades)
        
        # Stats by strategy
        strategy_stats = {}
        for strategy in [s[0] for s in Trade.Strategy.choices]:
            strategy_trades = trades.filter(strategy=strategy)
            if strategy_trades.exists():
                strategy_stats[strategy] = {
                    'count': strategy_trades.count(),
                    'wins': strategy_trades.filter(profit_loss__gt=0).count(),
                    'losses': strategy_trades.filter(profit_loss__lt=0).count(),
                    'pnl': sum(t.profit_loss or 0 for t in strategy_trades),
                }
        
        return Response({
            'total_trades': total,
            'wins': wins,
            'losses': losses,
            'win_rate': (wins / total * 100) if total > 0 else 0,
            'total_pnl': float(total_pnl),
            'avg_trade': float(total_pnl / total) if total > 0 else 0,
            'by_strategy': strategy_stats,
        })
    
    @action(detail=False, methods=['get'])
    def open_trades(self, request):
        """Get open trades only"""
        trades = self.get_queryset().filter(status='open')
        serializer = self.get_serializer(trades, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def by_strategy(self, request):
        """Get trades filtered by strategy"""
        strategy = request.query_params.get('strategy')
        if strategy:
            trades = self.get_queryset().filter(strategy=strategy)
        else:
            trades = self.get_queryset()
        
        serializer = self.get_serializer(trades, many=True)
        return Response(serializer.data)


class TradingSignalViewSet(viewsets.ReadOnlyModelViewSet):
    """View trading signals"""
    serializer_class = TradingSignalSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return TradingSignal.objects.filter(user=self.request.user).order_by('-created_at')


class DailyStatsViewSet(viewsets.ReadOnlyModelViewSet):
    """View daily statistics"""
    serializer_class = DailyStatsSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return DailyStats.objects.filter(user=self.request.user).order_by('-date')


class StrategyViewSet(viewsets.ViewSet):
    """Strategy management - view, select, and compare strategies"""
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def available(self, request):
        """Get all available strategies with parameters"""
        strategies = StrategyFactory.get_available_strategies()
        result = {}
        for name, strategy in strategies.items():
            result[name] = {
                'name': strategy.name,
                'parameters': strategy.get_strategy_params(),
                'description': strategy.__doc__,
            }
        return Response(result)
    
    @action(detail=False, methods=['get'])
    def current(self, request):
        """Get current user's selected strategy"""
        from trading.service import TradingService
        from broker.broker_interface import get_broker
        
        user = request.user
        broker = get_broker('sandbox')
        service = TradingService(user, broker)
        
        return Response(service.get_strategy_info())
    
    @action(detail=False, methods=['post'])
    def select(self, request):
        """Select/change trading strategy"""
        strategy_name = request.data.get('strategy')
        
        if strategy_name not in ['scalping', 'day_trading', 'positional']:
            return Response(
                {'error': f'Unknown strategy: {strategy_name}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        user = request.user
        user.profile.trading_strategy = strategy_name
        user.profile.save()
        
        return Response({
            'message': f"Strategy changed to {strategy_name}",
            'strategy': strategy_name,
            'profile': {
                'trading_strategy': user.profile.trading_strategy,
            }
        })
    
    @action(detail=False, methods=['get'])
    def comparison(self, request):
        """Compare all strategies side-by-side"""
        strategies = StrategyFactory.get_available_strategies()
        
        comparison = {
            'strategies': {},
            'summary': {
                'scalping': {
                    'risk_level': 'Low',
                    'best_for': 'Active traders, high volume',
                    'hold_time': 'Minutes',
                },
                'day_trading': {
                    'risk_level': 'Medium',
                    'best_for': 'Full-time traders, multiple setups',
                    'hold_time': 'Hours',
                },
                'positional': {
                    'risk_level': 'Medium-High',
                    'best_for': 'Part-time traders, swing setups',
                    'hold_time': 'Days-Weeks',
                },
            }
        }
        
        for name, strategy in strategies.items():
            comparison['strategies'][name] = {
                'name': strategy.name,
                'params': strategy.get_strategy_params(),
                'doc': strategy.__doc__,
            }
        
        return Response(comparison)
