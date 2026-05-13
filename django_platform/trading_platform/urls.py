"""
URL configuration for trading_platform.
"""
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from api.views import home_view, api_docs_view, dashboard_view, login_view, register_view

urlpatterns = [
    path('', home_view, name='home'),
    path('dashboard.html', dashboard_view, name='dashboard'),
    path('login.html', login_view, name='login'),
    path('register.html', register_view, name='register'),
    path('admin/', admin.site.urls),
    path('api/', api_docs_view, name='api_docs'),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema')),
    path('api/users/', include('users.urls')),
    path('api/trading/', include('trading.urls')),
    path('api/broker/', include('broker.urls')),
    path('api/', include('api.urls')),
]
