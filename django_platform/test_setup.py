#!/usr/bin/env python
"""
Quick test script to validate Django platform setup
Run after migrations: python test_setup.py
"""

import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'trading_platform.settings')
django.setup()

from django.contrib.auth.models import User
from users.models import UserProfile, BrokerAccount
from broker.models import Symbol
from broker.broker_interface import get_broker

def test_database():
    """Test database connectivity"""
    print("✓ Testing database connectivity...")
    try:
        users = User.objects.count()
        print(f"  ✓ Database OK - {users} users in system")
        return True
    except Exception as e:
        print(f"  ✗ Database error: {e}")
        return False

def test_broker_interface():
    """Test broker abstraction layer"""
    print("✓ Testing broker interface...")
    try:
        # Test sandbox broker
        broker = get_broker('sandbox')
        if broker.connect():
            print("  ✓ Sandbox broker OK")
            account = broker.get_account_info()
            print(f"    - Balance: ${account['balance']}")
            broker.disconnect()
        else:
            print("  ✗ Sandbox broker failed")
            return False
        return True
    except Exception as e:
        print(f"  ✗ Broker interface error: {e}")
        return False

def test_api_endpoints():
    """Test API endpoints"""
    print("✓ Testing API endpoints...")
    try:
        from django.test import Client
        client = Client()
        
        # Check schema endpoint
        response = client.get('/api/schema/')
        if response.status_code == 200:
            print("  ✓ API schema endpoint OK")
        else:
            print(f"  ✗ API schema failed: {response.status_code}")
            return False
        
        return True
    except Exception as e:
        print(f"  ✗ API endpoint error: {e}")
        return False

def test_sample_symbols():
    """Check if sample symbols exist"""
    print("✓ Checking sample symbols...")
    try:
        count = Symbol.objects.count()
        if count > 0:
            print(f"  ✓ Found {count} symbols")
            symbols = Symbol.objects.values('name', 'category')[:3]
            for sym in symbols:
                print(f"    - {sym['name']} ({sym['category']})")
        else:
            print("  ℹ No symbols created yet - run: python manage.py shell")
            print("    from broker.models import Symbol")
            print("    Symbol.objects.create(name='EURUSD', description='Euro/USD', category='forex')")
        return True
    except Exception as e:
        print(f"  ✗ Symbol check error: {e}")
        return False

def main():
    print("=" * 50)
    print("Django Trading Platform - Setup Validation")
    print("=" * 50)
    print()
    
    tests = [
        test_database,
        test_broker_interface,
        test_api_endpoints,
        test_sample_symbols,
    ]
    
    results = []
    for test in tests:
        try:
            results.append(test())
        except Exception as e:
            print(f"✗ Test failed: {e}")
            results.append(False)
        print()
    
    print("=" * 50)
    passed = sum(results)
    total = len(results)
    print(f"Results: {passed}/{total} tests passed")
    
    if all(results):
        print()
        print("🎉 Setup complete! Your platform is ready.")
        print()
        print("Next steps:")
        print("  1. Start server: python manage.py runserver")
        print("  2. Admin panel: http://localhost:8000/admin")
        print("  3. API docs: http://localhost:8000/api/docs/")
        print("  4. Example dashboard: frontend_example/dashboard.html")
        print()
        print("Test the API:")
        print("  POST /api/auth/register/")
        print("  POST /api/auth/login/")
        print("  GET /api/trading/trades/")
        print("  POST /api/execute-trade/")
    else:
        print()
        print("⚠️  Some tests failed. Check errors above.")
        sys.exit(1)

if __name__ == '__main__':
    main()
