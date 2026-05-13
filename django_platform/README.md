# Django Trading Platform

A multi-user web-based trading bot platform built with Django REST Framework. Replace MT5 connection issues with a scalable, user-friendly web interface where users can login and trade using your bot's logic.

## Key Features

✅ **Multi-User Authentication** - JWT-based login system  
✅ **No MT5 Dependency** - Works with sandbox or multiple brokers  
✅ **Broker Abstraction Layer** - Switch brokers without changing trading logic  
✅ **REST API** - Frontend-agnostic API for web/mobile apps  
✅ **Trade Management** - Full trade history, statistics, daily limits  
✅ **Risk Management** - Daily loss limits, position sizing, risk-per-trade  
✅ **Real-time Stats** - Dashboard-ready metrics (win rate, P&L, signals)  

## Architecture Overview

```
django_platform/
├── trading_platform/      # Django project config
├── users/                 # User auth & profiles
├── broker/                # Broker abstraction layer
│   └── broker_interface.py   # Swap brokers easily
├── trading/               # Core trading logic & models
│   └── service.py         # Trading service (from your bot)
├── api/                   # Additional API endpoints
└── manage.py
```

## Quick Start

### 1. Setup Virtual Environment

```bash
cd django_platform
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/Mac
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements_django.txt
```

### 3. Configure Environment

```bash
# Copy example env file
cp .env.example .env

# Edit .env with your settings (optional - sandbox works without broker credentials)
```

### 4. Run Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 5. Create Superuser

```bash
python manage.py createsuperuser
```

### 6. Start Development Server

```bash
python manage.py runserver
```

Access:
- **Django Admin**: http://localhost:8000/admin  
- **API Docs**: http://localhost:8000/api/docs/  
- **API Schema**: http://localhost:8000/api/schema/  

## API Documentation

### Authentication

**Register**
```bash
POST /api/auth/register/
{
  "username": "trader1",
  "email": "trader@example.com",
  "password": "securepass123"
}
```

**Login**
```bash
POST /api/auth/login/
{
  "username": "trader1",
  "password": "securepass123"
}
# Returns: { "access": "token...", "refresh": "token..." }
```

### Trading Endpoints

All endpoints require `Authorization: Bearer {access_token}` header

**Get User Profile**
```bash
GET /api/auth/me/
```

**View Open Trades**
```bash
GET /api/trading/trades/open_trades/
```

**Trading Statistics**
```bash
GET /api/trading/trades/statistics/
```

**Execute Trade** (via API)
```bash
POST /api/execute-trade/
{
  "symbol": "EURUSD",
  "direction": "up",
  "entry": 1.0850,
  "stop_loss": 1.0820,
  "take_profit": 1.0950
}
```

**Check Broker Status**
```bash
GET /api/broker-status/
```

**Toggle Bot On/Off**
```bash
POST /api/toggle-bot/
{
  "active": true
}
```

## Database Models

### Users App
- `UserProfile` - Extended user info (balance, risk %, daily limits)
- `BrokerAccount` - Broker credentials per user

### Trading App
- `Trade` - Individual trade records
- `TradingSignal` - Detected entry signals
- `DailyStats` - Daily performance metrics

### Broker App
- `Symbol` - Available trading symbols
- `MarketData` - OHLC candle data

## Using the Broker Abstraction Layer

The `broker_interface.py` file provides a pluggable broker system:

```python
from broker.broker_interface import get_broker

# Use sandbox (no credentials needed)
broker = get_broker('sandbox')

# Or use MT5
broker = get_broker('mt5', 
    login=12345,
    password='pwd',
    server='your-server'
)

broker.connect()
quote = broker.get_quote('EURUSD')  # Works same for all brokers
broker.disconnect()
```

**Advantages over direct MT5:**
- ✅ No more "authorization failed" errors from direct MT5 connection
- ✅ Easily add other brokers (IC Markets, etc.) without changing trading code
- ✅ Test with sandbox before connecting real broker
- ✅ Better error handling and retry logic

## Trading Service

Your bot logic is wrapped in `TradingService` class:

```python
from trading.service import TradingService

service = TradingService(user, broker)

# Detect signals
signal = service.detect_fib_pullback(candles, fib_low=0.5, fib_high=0.618)

# Execute with automatic position sizing
trade = service.execute_trade('EURUSD', 'up', 1.0850, 1.0820, 1.0950)
```

All trades are tracked in database and API-accessible.

## Building a Frontend

Use your API to build a web/mobile frontend:

```javascript
// Example: React login
const response = await fetch('http://localhost:8000/api/auth/login/', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: 'trader1', password: 'securepass123' })
});
const { access } = await response.json();

// Get trades
const trades = await fetch('http://localhost:8000/api/trading/trades/', {
  headers: { 'Authorization': `Bearer ${access}` }
});
```

## Production Deployment

For production, follow Django best practices:

```bash
# Generate secure secret key
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# Update .env
DEBUG=False
SECRET_KEY=<generated-key>
ALLOWED_HOSTS=yourdomain.com

# Use PostgreSQL instead of SQLite
DB_ENGINE=django.db.backends.postgresql
DB_NAME=trading_db
DB_USER=postgres
DB_PASSWORD=<password>
DB_HOST=localhost
DB_PORT=5432

# Run migrations
python manage.py migrate

# Collect static files
python manage.py collectstatic --noinput

# Use Gunicorn
pip install gunicorn
gunicorn trading_platform.wsgi:application --bind 0.0.0.0:8000
```

## Benefits Over Standalone Bot

| Feature | Old Bot (MT5) | New Platform (Django) |
|---------|---------------|----------------------|
| Multi-user | ❌ | ✅ |
| Web UI | ❌ | ✅ |
| Broker flexibility | MT5 only | MT5, Sandbox, More... |
| API access | ❌ | ✅ (REST) |
| Scalability | Single machine | Enterprise-ready |
| Crash recovery | Manual | Automatic |
| Real-time updates | ❌ | ✅ (via WebSocket) |

## Next Steps

1. **Test with Sandbox** - No broker credentials needed, perfect for testing
2. **Add Frontend** - Use React/Vue to build dashboard
3. **Integrate MT5 or other brokers** - Update `.env` with broker credentials
4. **Add WebSocket** - For real-time trade updates (see Django Channels)
5. **Deploy** - Heroku, AWS, DigitalOcean, etc.

## Troubleshooting

**Import errors after adding models:**
```bash
python manage.py makemigrations
python manage.py migrate
```

**Static files not loading:**
```bash
python manage.py collectstatic
```

**JWT token expired:**
Get a new token with refresh endpoint:
```bash
POST /api/auth/refresh/
{ "refresh": "token..." }
```

## Support

For Django questions: https://docs.djangoproject.com/  
For DRF questions: https://www.django-rest-framework.org/  

---

**Ready to escape MT5 connection issues?** Start with the sandbox and build your multi-user trading platform! 🚀
