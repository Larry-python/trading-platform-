from django.urls import path
from .views import (
    execute_trade_api, broker_status, toggle_bot,
    detect_strategy_signal, execute_strategy_signal
)

urlpatterns = [
    path('execute-trade/', execute_trade_api, name='execute_trade'),
    path('broker-status/', broker_status, name='broker_status'),
    path('toggle-bot/', toggle_bot, name='toggle_bot'),
    path('detect-signal/', detect_strategy_signal, name='detect_signal'),
    path('execute-signal/', execute_strategy_signal, name='execute_signal'),
]
