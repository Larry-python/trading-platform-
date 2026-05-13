from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from broker.broker_interface import get_broker
from trading.service import TradingService
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
import logging

logger = logging.getLogger(__name__)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def execute_trade_api(request):
    """API endpoint to execute a trade"""
    
    symbol = request.data.get('symbol')
    direction = request.data.get('direction')  # 'up' or 'down'
    entry = float(request.data.get('entry'))
    stop_loss = float(request.data.get('stop_loss'))
    take_profit = float(request.data.get('take_profit'))
    
    try:
        # Get broker for user
        broker_account = request.user.broker_account
        broker = get_broker(broker_account.broker_type,
                           login=broker_account.login,
                           password=broker_account.password,
                           server=broker_account.server)
        
        broker.connect()
        
        # Execute trade
        trading_service = TradingService(request.user, broker)
        trade = trading_service.execute_trade(symbol, direction, entry, stop_loss, take_profit)
        
        if trade:
            return Response({'message': 'Trade executed', 'ticket': str(trade.ticket)}, status=status.HTTP_201_CREATED)
        else:
            return Response({'error': 'Trade execution failed'}, status=status.HTTP_400_BAD_REQUEST)
    
    except Exception as e:
        logger.error(f"Trade execution error: {e}")
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def broker_status(request):
    """Check broker connection status"""
    try:
        broker_account = request.user.broker_account
        broker = get_broker(broker_account.broker_type,
                           login=broker_account.login,
                           password=broker_account.password,
                           server=broker_account.server)
        
        is_connected = broker.connect()
        account_info = broker.get_account_info() if is_connected else None
        
        return Response({
            'connected': is_connected,
            'broker_type': broker_account.broker_type,
            'account_info': account_info,
        })
    except Exception as e:
        logger.error(f"Broker status check error: {e}")
        return Response({'error': str(e), 'connected': False}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def toggle_bot(request):
    """Enable/disable trading bot for user"""
    profile = request.user.profile
    profile.is_bot_active = request.data.get('active', not profile.is_bot_active)
    profile.save()
    
    return Response({'is_bot_active': profile.is_bot_active})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def detect_strategy_signal(request):
    """
    Detect trading signal using the user's selected strategy.
    
    Request body:
    {
        "symbol": "EURUSD",
        "candles": {
            "M1": [...candles...],
            "M5": [...candles...],
            "M15": [...candles...],
            "H1": [...candles...]
        }
    }
    """
    try:
        symbol = request.data.get('symbol')
        candles_dict = request.data.get('candles', {})
        
        if not symbol or not candles_dict:
            return Response(
                {'error': 'Missing symbol or candles data'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Get broker and trading service
        broker_account = request.user.broker_account
        broker = get_broker(broker_account.broker_type,
                           login=broker_account.login,
                           password=broker_account.password,
                           server=broker_account.server)
        
        trading_service = TradingService(request.user, broker)
        
        # Detect signal using strategy
        signal = trading_service.detect_strategy_signal(symbol, candles_dict)
        
        if signal:
            return Response({
                'found': True,
                'signal': {
                    'direction': signal.direction,
                    'entry_price': signal.entry_price,
                    'stop_loss': signal.stop_loss,
                    'take_profit': signal.take_profit,
                    'confidence': signal.confidence,
                    'reason': signal.reason,
                    'required_timeframes': signal.required_timeframes,
                }
            })
        else:
            return Response({
                'found': False,
                'message': f'No signal detected for {symbol}',
            })
    
    except Exception as e:
        logger.error(f"Signal detection error: {e}")
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def execute_strategy_signal(request):
    """
    Execute a detected strategy signal as a real trade.
    
    Request body:
    {
        "symbol": "EURUSD",
        "signal": {
            "direction": "buy",
            "entry_price": 1.0850,
            "stop_loss": 1.0820,
            "take_profit": 1.0950,
            "confidence": 85.0
        }
    }
    """
    try:
        symbol = request.data.get('symbol')
        signal_data = request.data.get('signal')
        
        if not symbol or not signal_data:
            return Response(
                {'error': 'Missing symbol or signal data'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        from trading.strategies import StrategySignal
        
        # Create signal object
        signal = StrategySignal(
            direction=signal_data.get('direction'),
            entry_price=signal_data.get('entry_price'),
            stop_loss=signal_data.get('stop_loss'),
            take_profit=signal_data.get('take_profit'),
            confidence=signal_data.get('confidence', 75.0),
            reason=signal_data.get('reason', 'Manual execution'),
            required_timeframes=signal_data.get('required_timeframes', {})
        )
        
        # Get broker and execute
        broker_account = request.user.broker_account
        broker = get_broker(broker_account.broker_type,
                           login=broker_account.login,
                           password=broker_account.password,
                           server=broker_account.server)
        
        broker.connect()
        
        trading_service = TradingService(request.user, broker)
        trade = trading_service.execute_signal(signal, symbol)
        
        if trade:
            return Response({
                'message': 'Trade executed',
                'ticket': str(trade.ticket),
                'trade': {
                    'symbol': trade.symbol,
                    'type': trade.trade_type,
                    'entry': str(trade.entry_price),
                    'stop_loss': str(trade.stop_loss),
                    'take_profit': str(trade.take_profit),
                    'strategy': trade.strategy,
                }
            }, status=status.HTTP_201_CREATED)
        else:
            return Response(
                {'error': 'Trade execution failed'},
                status=status.HTTP_400_BAD_REQUEST
            )
    
    except Exception as e:
        logger.error(f"Strategy signal execution error: {e}")
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Template Views

@require_http_methods(["GET"])
def home_view(request):
    """Render home page"""
    return render(request, 'home.html')


@require_http_methods(["GET"])
def api_docs_view(request):
    """Render API documentation page"""
    return render(request, 'api_docs.html')


@require_http_methods(["GET"])
def dashboard_view(request):
    """Render trading dashboard"""
    return render(request, 'dashboard.html')


@require_http_methods(["GET"])
def login_view(request):
    """Render login page"""
    return render(request, 'login.html')


@require_http_methods(["GET"])
def register_view(request):
    """Render registration page"""
    return render(request, 'register.html')
