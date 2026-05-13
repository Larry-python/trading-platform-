from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import Symbol, MarketData
from .serializers import SymbolSerializer, MarketDataSerializer

class SymbolViewSet(viewsets.ReadOnlyModelViewSet):
    """Browse available trading symbols"""
    queryset = Symbol.objects.all()
    serializer_class = SymbolSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['category']
    
    @action(detail=True, methods=['get'])
    def candles(self, request, pk=None):
        """Get candles for a specific symbol"""
        symbol = self.get_object()
        timeframe = request.query_params.get('timeframe', 'M5')
        limit = int(request.query_params.get('limit', 100))
        
        candles = MarketData.objects.filter(symbol=symbol, timeframe=timeframe).order_by('-timestamp')[:limit]
        serializer = MarketDataSerializer(candles, many=True)
        return Response(serializer.data)
