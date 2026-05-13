from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TradeViewSet, TradingSignalViewSet, DailyStatsViewSet, StrategyViewSet

router = DefaultRouter()
router.register(r'trades', TradeViewSet, basename='trade')
router.register(r'signals', TradingSignalViewSet, basename='signal')
router.register(r'stats', DailyStatsViewSet, basename='stats')
router.register(r'strategies', StrategyViewSet, basename='strategy')

urlpatterns = [
    path('', include(router.urls)),
]
