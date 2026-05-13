#!/usr/bin/env python
"""
API Quick Reference - Common cURL examples for testing
"""

"""
=== AUTHENTICATION ===

1. Register new user
curl -X POST http://localhost:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"username":"trader1","email":"trader@example.com","password":"securepass123"}'

Response: {"id":1,"username":"trader1","email":"trader@example.com","profile":{...},"broker_account":{...}}


2. Login (get access token)
curl -X POST http://localhost:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"trader1","password":"securepass123"}'

Response: {"access":"eyJ0eXAiOiJKV1QiLCJhbGc...","refresh":"eyJ0eXAiOiJKV1QiLCJhbGc..."}

Save the access token!


3. Refresh expired token
curl -X POST http://localhost:8000/api/auth/refresh/ \
  -H "Content-Type: application/json" \
  -d '{"refresh":"YOUR_REFRESH_TOKEN"}'


=== USER PROFILE (Requires Authorization Header) ===

Bearer token: Authorization: Bearer <YOUR_ACCESS_TOKEN>

4. Get current user profile
curl -X GET http://localhost:8000/api/auth/me/ \
  -H "Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGc..."

Response: {"id":1,"username":"trader1","email":"trader@example.com","profile":{"account_balance":"10000.00",...}}


5. Update trading settings
curl -X POST http://localhost:8000/api/auth/profile/update/ \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"daily_loss_limit":"500","risk_percentage":"2.5"}'


=== TRADING ===

6. List all trades
curl -X GET http://localhost:8000/api/trading/trades/ \
  -H "Authorization: Bearer YOUR_TOKEN"

Query parameters:
  ?status=open
  ?status=closed
  ?symbol=EURUSD
  ?trade_type=buy
  ?page=1


7. Get open trades only
curl -X GET http://localhost:8000/api/trading/trades/open_trades/ \
  -H "Authorization: Bearer YOUR_TOKEN"


8. Get trading statistics
curl -X GET http://localhost:8000/api/trading/trades/statistics/ \
  -H "Authorization: Bearer YOUR_TOKEN"

Response: {
  "total_trades": 50,
  "wins": 33,
  "losses": 17,
  "win_rate": 66.0,
  "total_pnl": 2450.50,
  "avg_trade": 49.01
}


9. Get daily statistics
curl -X GET http://localhost:8000/api/trading/stats/ \
  -H "Authorization: Bearer YOUR_TOKEN"

Query: ?date=2024-01-15


=== BROKER & MARKET DATA ===

10. Get broker connection status
curl -X GET http://localhost:8000/api/broker-status/ \
  -H "Authorization: Bearer YOUR_TOKEN"

Response: {
  "connected": true,
  "broker_type": "sandbox",
  "account_info": {
    "balance": 10000.0,
    "equity": 10245.5,
    "margin": 500.0,
    "free_margin": 9745.5
  }
}


11. List available symbols
curl -X GET http://localhost:8000/api/broker/symbols/ \
  -H "Authorization: Bearer YOUR_TOKEN"

Query: ?category=forex


12. Get candles for a symbol
curl -X GET "http://localhost:8000/api/broker/symbols/1/candles/?timeframe=M5&limit=100" \
  -H "Authorization: Bearer YOUR_TOKEN"


=== TRADING ACTIONS ===

13. Execute a trade
curl -X POST http://localhost:8000/api/execute-trade/ \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "EURUSD",
    "direction": "up",
    "entry": 1.0850,
    "stop_loss": 1.0820,
    "take_profit": 1.0950
  }'

Response: {"message":"Trade executed","ticket":"SANDBOX_1"}


14. Toggle bot on/off
curl -X POST http://localhost:8000/api/toggle-bot/ \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"active":true}'

Response: {"is_bot_active":true}


=== PAGINATION & FILTERING ===

Get page 2 of trades (50 per page by default):
curl -X GET "http://localhost:8000/api/trading/trades/?page=2" \
  -H "Authorization: Bearer YOUR_TOKEN"

Filter by status:
curl -X GET "http://localhost:8000/api/trading/trades/?status=closed" \
  -H "Authorization: Bearer YOUR_TOKEN"

Combine filters:
curl -X GET "http://localhost:8000/api/trading/trades/?status=closed&symbol=EURUSD&page=1" \
  -H "Authorization: Bearer YOUR_TOKEN"


=== USING WITH PYTHON ===

import requests

TOKEN = "your_access_token_here"
BASE_URL = "http://localhost:8000/api"
headers = {"Authorization": f"Bearer {TOKEN}"}

# Get profile
response = requests.get(f"{BASE_URL}/auth/me/", headers=headers)
print(response.json())

# Execute trade
trade_data = {
    "symbol": "EURUSD",
    "direction": "up",
    "entry": 1.0850,
    "stop_loss": 1.0820,
    "take_profit": 1.0950
}
response = requests.post(f"{BASE_URL}/execute-trade/", json=trade_data, headers=headers)
print(response.json())


=== USING WITH JAVASCRIPT ===

const TOKEN = "your_access_token_here";
const BASE_URL = "http://localhost:8000/api";

// Get profile
fetch(`${BASE_URL}/auth/me/`, {
  headers: { "Authorization": `Bearer ${TOKEN}` }
})
.then(r => r.json())
.then(data => console.log(data));

// Execute trade
fetch(`${BASE_URL}/execute-trade/`, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${TOKEN}`,
    "Content-Type": "application/json"
  },
  body: JSON.stringify({
    symbol: "EURUSD",
    direction: "up",
    entry: 1.0850,
    stop_loss: 1.0820,
    take_profit: 1.0950
  })
})
.then(r => r.json())
.then(data => console.log(data));


=== ERROR HANDLING ===

401 Unauthorized: Token missing or expired - call refresh endpoint
403 Forbidden: You don't have permission - check token
400 Bad Request: Invalid data - check request body
500 Server Error: Check logs - python manage.py ...


=== INTERACTIVE API ===

Visit: http://localhost:8000/api/docs/
(Swagger UI - try requests from browser)


=== ADMIN PANEL ===

http://localhost:8000/admin/
(Create superuser: python manage.py createsuperuser)


=== TESTING FLOW ===

1. Register:
   curl -X POST http://localhost:8000/api/auth/register/ \
     -H "Content-Type: application/json" \
     -d '{"username":"test","email":"test@test.com","password":"test123"}'

2. Login (get token):
   curl -X POST http://localhost:8000/api/auth/login/ \
     -H "Content-Type: application/json" \
     -d '{"username":"test","password":"test123"}'

3. Save access token

4. Check broker status:
   curl -X GET http://localhost:8000/api/broker-status/ \
     -H "Authorization: Bearer ACCESS_TOKEN"

5. Execute test trade:
   curl -X POST http://localhost:8000/api/execute-trade/ \
     -H "Authorization: Bearer ACCESS_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"symbol":"EURUSD","direction":"up","entry":1.0850,"stop_loss":1.0820,"take_profit":1.0950}'

6. Check trades:
   curl -X GET http://localhost:8000/api/trading/trades/ \
     -H "Authorization: Bearer ACCESS_TOKEN"

7. Get stats:
   curl -X GET http://localhost:8000/api/trading/trades/statistics/ \
     -H "Authorization: Bearer ACCESS_TOKEN"

Done! Your API is working!
"""
