from rest_framework import serializers
from django.contrib.auth.models import User
from .models import UserProfile, BrokerAccount

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name']

class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ['account_balance', 'daily_loss_limit', 'risk_percentage', 'is_bot_active', 
                 'account_status', 'trading_strategy']

class BrokerAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = BrokerAccount
        fields = ['broker_type', 'is_verified', 'last_connection', 'connection_status']
        read_only_fields = ['last_connection', 'connection_status', 'is_verified']

class UserDetailSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer()
    broker_account = BrokerAccountSerializer()
    
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'profile', 'broker_account']
