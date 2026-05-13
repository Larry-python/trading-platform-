from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.contrib.auth.models import User
from .models import UserProfile, BrokerAccount
from .serializers import UserSerializer, UserDetailSerializer, BrokerAccountSerializer, UserProfileSerializer

class UserViewSet(viewsets.ViewSet):
    """User registration and profile management"""
    
    def create(self, request):
        """Register new user"""
        username = request.data.get('username')
        email = request.data.get('email')
        password = request.data.get('password')
        
        if User.objects.filter(username=username).exists():
            return Response({'error': 'Username already exists'}, status=status.HTTP_400_BAD_REQUEST)
        
        user = User.objects.create_user(username=username, email=email, password=password)
        profile = UserProfile.objects.create(user=user)
        broker_account = BrokerAccount.objects.create(user=user)
        
        serializer = UserDetailSerializer(user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    
    @action(detail=False, methods=['get'], permission_classes=[IsAuthenticated])
    def me(self, request):
        """Get current user profile"""
        serializer = UserDetailSerializer(request.user)
        return Response(serializer.data)
    
    @action(detail=False, methods=['post'], permission_classes=[IsAuthenticated])
    def update_profile(self, request):
        """Update user profile settings"""
        profile = request.user.profile
        profile.daily_loss_limit = request.data.get('daily_loss_limit', profile.daily_loss_limit)
        profile.risk_percentage = request.data.get('risk_percentage', profile.risk_percentage)
        profile.save()
        
        serializer = UserProfileSerializer(profile)
        return Response(serializer.data)
