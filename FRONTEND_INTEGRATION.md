# Complete Integration Guide - Trading Bot with Frontend

This guide walks you through setting up and running the complete trading platform with both Django backend and standalone HTML5 frontend.

## Architecture Overview

```
┌─────────────────────────────────────────────┐
│         Frontend (HTML5/CSS3/JS)            │
│     http://localhost:8080 (Standalone)      │
│  - Login/Register                           │
│  - Strategy Selection                       │
│  - Signal Detection                         │
│  - Trade Execution                          │
│  - Dashboard & Analytics                    │
└──────────────┬──────────────────────────────┘
               │ REST API (JSON)
               │ JWT Authentication
               ▼
┌─────────────────────────────────────────────┐
│      Django Backend (Python)                │
│    http://localhost:8000/api                │
│  - User Management & JWT Auth               │
│  - Trading Strategy Logic (SMC)             │
│  - Signal Detection & Execution             │
│  - Database (SQLite/PostgreSQL)             │
│  - Broker Integration (MT5)                 │
└─────────────────────────────────────────────┘
```

## Prerequisites

- **Python** 3.8+
- **Node.js** (optional, for http-server)
- **Git** (optional, for cloning)
- **Windows/Mac/Linux** - all platforms supported

## Setup Instructions

### Step 1: Set Up Python Environment

```bash
# Navigate to project directory
cd c:\Users\larry\OneDrive\Desktop\scalping

# Create virtual environment (Windows)
python -m venv venv
venv\Scripts\activate

# Create virtual environment (Mac/Linux)
python3 -m venv venv
source venv/bin/activate
```

### Step 2: Install Django Dependencies

```bash
# Install from requirements
pip install -r requirements_django.txt

# If you don't have requirements_django.txt, install manually:
pip install django==4.2.10
pip install djangorestframework==3.14.0
pip install django-cors-headers==4.3.1
pip install djangorestframework-simplejwt==5.5.1
pip install python-dateutil==2.8.2
```

### Step 3: Set Up Django Database

```bash
# Run migrations
python manage.py migrate

# Create superuser (for admin panel)
python manage.py createsuperuser
# Follow prompts to create admin account

# Run system checks
python manage.py check
# Should show: System check identified no issues (0 silenced)
```

### Step 4: Start Django Backend

```bash
# Start development server
python manage.py runserver

# Should see:
# Starting development server at http://127.0.0.1:8000/
# Quit the server with CONTROL-C.
```

**Backend is now running at:** `http://localhost:8000`

### Step 5: Start Frontend Server

**In a new terminal window:**

```bash
# Option A: Using Python 3 (easiest)
cd c:\Users\larry\OneDrive\Desktop\scalping\frontend
python -m http.server 8080

# Option B: Using Python 2
python -m SimpleHTTPServer 8080

# Option C: Using Node.js (if installed)
npx http-server -p 8080

# Option D: Using PHP
php -S localhost:8080
```

**Frontend is now running at:** `http://localhost:8080`

### Step 6: Verify Everything Works

1. **Open browser:** `http://localhost:8080`
2. **Register new account:**
   - Choose username
   - Enter email
   - Set password
   - Click Register
3. **Login:**
   - Use credentials just created
   - Dashboard should load
4. **Check API:**
   - Open browser DevTools (F12)
   - Go to Network tab
   - Perform any action
   - Should see successful API calls to localhost:8000

## Configuration

### Frontend Configuration (`frontend/js/config.js`)

If your Django backend is on different host/port:

```javascript
const CONFIG = {
    API_BASE: 'http://localhost:8000/api',  // Change this line
    ALERT_DURATION: 5000,
    REFRESH_INTERVAL: 30000
};
```

### Django Configuration (`trading/settings.py`)

For production deployment, update CORS:

```python
# Allow frontend domain
CORS_ALLOWED_ORIGINS = [
    "http://localhost:8080",
    "https://yourdomain.com",  # Production URL
]
```

## Usage Examples

### Example 1: Register and Login

```
1. Go to http://localhost:8080
2. Click "Register here"
3. Fill form:
   - Username: trader1
   - Email: trader1@example.com
   - Password: SecurePass123
4. Click "Register"
5. Redirected to login
6. Login with credentials
7. Dashboard loads with stats
```

### Example 2: Change Trading Strategy

```
1. On dashboard, see "Select Strategy" section
2. Click on "Scalping" card to switch
3. Confirm selection
4. Card highlights with primary color
5. Strategy changed for this user profile
```

### Example 3: Detect Trading Signal

```
1. In "Detect Signal" box, ensure symbol is "EURUSD"
2. Click "Detect Signal" button
3. Wait for analysis (backend runs SMC logic)
4. See results:
   - ✓ Signal Found!
   - Direction: BUY
   - Entry: 1.08450
   - SL: 1.08200
   - TP: 1.08950
   - Confidence: 85%
```

### Example 4: Execute Trade

```
1. In "Execute Trade" box, fill:
   - Symbol: EURUSD
   - Direction: Buy
   - Entry: 1.08450
   - Stop Loss: 1.08200
   - Take Profit: 1.08950
2. Click "Execute Trade"
3. Trade executes immediately
4. Appears in "Recent Trades" table
5. Statistics update
```

## API Endpoints Reference

### User Management

```
POST /api/users/register/
{
    "username": "trader1",
    "email": "trader@example.com",
    "password": "SecurePass123"
}
Returns: { "id": 1, "username": "trader1", "email": "..." }

POST /api/users/login/
{
    "username": "trader1",
    "password": "SecurePass123"
}
Returns: { "access": "jwt_token_here", "refresh": "refresh_token" }

GET /api/users/me/
Headers: { "Authorization": "Bearer jwt_token_here" }
Returns: { "id": 1, "username": "trader1", "profile": {...} }
```

### Trading Signals

```
POST /api/detect-signal/
{
    "symbol": "EURUSD",
    "candles": { "M1": [...], "M5": [...], "M15": [...], "H1": [...] }
}
Returns: {
    "found": true,
    "signal": {
        "direction": "buy",
        "entry_price": 1.08450,
        "stop_loss": 1.08200,
        "take_profit": 1.08950,
        "confidence": 85
    }
}
```

### Trade Execution

```
POST /api/execute-trade/
{
    "symbol": "EURUSD",
    "direction": "buy",
    "entry": 1.08450,
    "stop_loss": 1.08200,
    "take_profit": 1.08950
}
Returns: {
    "ticket": 123456,
    "symbol": "EURUSD",
    "trade_type": "buy",
    "entry_price": 1.08450,
    "status": "open",
    "opened_at": "2024-01-15T10:30:00Z"
}
```

### Strategy Management

```
GET /api/trading/strategies/available/
Returns: [
    { "name": "Scalping", "value": "scalping", ... },
    { "name": "Day Trading", "value": "day_trading", ... },
    { "name": "Positional", "value": "positional", ... }
]

POST /api/trading/strategies/select/
{ "strategy": "scalping" }
Returns: { "success": true, "strategy": "scalping" }

GET /api/trading/strategies/current/
Returns: { "strategy": "scalping" }
```

### Trades & Statistics

```
GET /api/trading/trades/
Returns: {
    "results": [
        {
            "id": 1,
            "symbol": "EURUSD",
            "trade_type": "buy",
            "entry_price": 1.08450,
            "stop_loss": 1.08200,
            "take_profit": 1.08950,
            "status": "closed",
            "strategy": "scalping",
            "opened_at": "2024-01-15T10:30:00Z"
        }
    ]
}

GET /api/trading/trades/statistics/
Returns: {
    "total_trades": 25,
    "total_pnl": 500.00,
    "daily_pnl": 50.00,
    "win_rate": 68.0,
    "by_strategy": {
        "scalping": { "count": 15, "wins": 10, "pnl": 300 },
        "day_trading": { "count": 10, "wins": 7, "pnl": 200 }
    }
}
```

## Troubleshooting

### Problem: CORS Error in Browser Console

```
Access to XMLHttpRequest at 'http://localhost:8000/api/users/login/' 
from origin 'http://localhost:8080' has been blocked by CORS policy
```

**Solution:**
1. Verify `django-cors-headers` is installed: `pip list | grep cors`
2. Check Django `settings.py` includes CORS middleware
3. Restart Django server: `python manage.py runserver`

### Problem: 404 Not Found on API Endpoints

```
GET http://localhost:8000/api/users/login/ 404 Not Found
```

**Solution:**
1. Verify Django backend is running (`python manage.py runserver`)
2. Check frontend config.js API_BASE is correct
3. Verify database migrations ran: `python manage.py migrate`
4. Check Django URL routing includes API endpoints

### Problem: Database Locked Error

```
sqlite3.OperationalError: database is locked
```

**Solution:**
1. Kill any running Django processes
2. Delete `db.sqlite3` file (if development)
3. Run migrations again: `python manage.py migrate`
4. Restart Django

### Problem: Port Already in Use

```
Error: Address already in use
```

**Solution:**
```bash
# Kill process on port 8000 (Windows)
netstat -ano | findstr :8000
taskkill /PID <PID> /F

# Kill process on port 8000 (Mac/Linux)
lsof -ti:8000 | xargs kill -9

# OR use different port
python manage.py runserver 8001
python -m http.server 8081
```

### Problem: Django Migrations Failed

```
django.db.migrations.graph.CircularDependencyError
```

**Solution:**
1. Delete `db.sqlite3`
2. Remove all migration files except `__init__.py` in migrations folders
3. Run: `python manage.py makemigrations`
4. Run: `python manage.py migrate`

### Problem: JWT Token Expired

```
401 Unauthorized - Token is invalid or expired
```

**Solution:**
1. Automatic logout triggered in frontend
2. User needs to login again
3. New token issued on login
4. Check token expiration in Django JWT settings

## Performance Optimization

### For Development

```bash
# Run with more verbose logging
python manage.py runserver --verbosity 3

# Run with debugger
python manage.py runserver --nothreading
```

### For Production

```bash
# Use Gunicorn instead of dev server
pip install gunicorn
gunicorn trading_platform.wsgi:application --bind 0.0.0.0:8000

# Use whitenoise for static files
pip install whitenoise
# Add to settings.py middleware
```

## Deployment

### Option 1: Local Network Access

Allow other computers on network to access:

```bash
# Django
python manage.py runserver 0.0.0.0:8000

# Frontend
python -m http.server 8080

# Access from other computer at: http://<your-ip>:8080
```

### Option 2: Docker Deployment

Create `Dockerfile`:
```dockerfile
FROM python:3.11
WORKDIR /app
COPY requirements_django.txt .
RUN pip install -r requirements_django.txt
COPY . .
CMD python manage.py runserver 0.0.0.0:8000
```

### Option 3: Cloud Hosting

Deploy Django to Heroku/Railway/Render and frontend to Vercel/Netlify

## Project File Structure

```
scalping/
├── config.py                      # Configuration
├── requirements.txt               # Original requirements
├── requirements_django.txt        # Django-specific packages
├── manage.py                      # Django management
├── db.sqlite3                     # SQLite database
├── trading/                       # Django app
│   ├── models.py                 # Trade, Strategy models
│   ├── views.py                  # API endpoints
│   ├── serializers.py            # JSON serializers
│   ├── strategies.py             # SMC trading logic
│   ├── service.py                # Business logic
│   └── migrations/
├── users/                         # User app
│   ├── models.py                 # User, UserProfile
│   ├── views.py                  # Auth endpoints
│   └── serializers.py
├── bot/                           # Trading bot logic
│   ├── mt5_session.py
│   ├── risk_manager.py
│   └── execution_state.py
├── frontend/                      # Standalone SPA (NEW)
│   ├── index.html                # Entry point
│   ├── README.md                 # Frontend docs
│   ├── css/
│   │   ├── style.css             # Global styles
│   │   └── dashboard.css         # Dashboard styles
│   ├── js/
│   │   ├── config.js             # Configuration
│   │   ├── api.js                # API client
│   │   ├── auth.js               # Authentication
│   │   ├── ui.js                 # UI components
│   │   └── app.js                # Main app logic
│   └── screenshots/
├── tests/
│   ├── test_trading.py
│   └── test_integration.py
├── logs/                          # Application logs
└── README.md                      # Project documentation
```

## Next Steps

1. **Test the full workflow** - Create account, select strategy, detect signals, execute trades
2. **Customize strategies** - Edit trading/strategies.py for your logic
3. **Add real broker data** - Connect MT5 session for live trading
4. **Deploy to production** - Use Docker/cloud hosting for 24/7 trading
5. **Add WebSocket** (Optional) - Real-time updates instead of polling

## Support & Resources

- Django Docs: https://docs.djangoproject.com/
- DRF Docs: https://www.django-rest-framework.org/
- JWT Auth: https://django-rest-framework-simplejwt.readthedocs.io/
- JavaScript Fetch API: https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API

---

**Happy Trading! 🚀**
