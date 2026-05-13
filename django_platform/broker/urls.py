from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import SymbolViewSet

router = DefaultRouter()
router.register(r'symbols', SymbolViewSet, basename='symbol')

urlpatterns = [
    path('', include(router.urls)),
]
