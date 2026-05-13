from django.contrib import admin
from .models import UserProfile, BrokerAccount

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'account_balance', 'account_status', 'created_at']
    list_filter = ['account_status', 'created_at']
    search_fields = ['user__username', 'user__email']

@admin.register(BrokerAccount)
class BrokerAccountAdmin(admin.ModelAdmin):
    list_display = ['user', 'broker_type', 'is_verified', 'connection_status']
    list_filter = ['broker_type', 'is_verified']
    search_fields = ['user__username']
