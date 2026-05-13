# Quick Start - Trading Platform

Get up and running in 5 minutes!

## TL;DR - Terminal Commands

### Terminal 1: Start Django Backend

```bash
cd c:\Users\larry\OneDrive\Desktop\scalping
python -m venv venv
venv\Scripts\activate
pip install -r requirements_django.txt
python manage.py migrate
python manage.py runserver
```

**Result:** Django running at `http://localhost:8000`

### Terminal 2: Start Frontend Server

```bash
cd c:\Users\larry\OneDrive\Desktop\scalping\frontend
python -m http.server 8080
```

**Result:** Frontend running at `http://localhost:8080`

### Step 3: Open Browser

```
http://localhost:8080
```

## First Time Setup Only

```bash
# Create admin user (run once)
python manage.py createsuperuser
# Follow prompts to create username/password
```

## Regular Usage

After first setup, just run the 3 commands above (Terminals 1 & 2, then open browser).

## Features Available

✅ **User Accounts** - Register & login
✅ **3 Trading Strategies** - Scalping, Day Trading, Positional
✅ **Signal Detection** - AI-powered SMC analysis
✅ **Trade Execution** - Execute trades from dashboard
✅ **Performance Tracking** - Real-time P&L, win rate, statistics
✅ **Dark UI** - Professional trading interface

## Common Tasks

### Change API Endpoint
Edit `frontend/js/config.js` line 1:
```javascript
const CONFIG = {
    API_BASE: 'http://localhost:8000/api',  // ← Change here
```

### Use Different Ports
```bash
# Django on port 8001
python manage.py runserver 8001

# Frontend on port 8081
python -m http.server 8081
```

### Reset Database (Deletes All Data!)
```bash
del db.sqlite3
python manage.py migrate
```

## Troubleshooting

| Issue | Fix |
|-------|-----|
| CORS Error | Restart Django server |
| Port 8000/8080 in use | Use different ports above |
| Blank frontend page | Open DevTools (F12) for errors |
| 404 API errors | Verify Django running at localhost:8000 |
| Database locked | Kill Django, delete db.sqlite3, run migrations |

## Project Structure

```
scalping/
├── manage.py                    ← Django control
├── requirements_django.txt      ← Install: pip install -r this
├── db.sqlite3                   ← Database (auto-created)
├── trading/                     ← Backend logic
├── users/                       ← User/auth
├── bot/                         ← Bot core
└── frontend/                    ← Frontend SPA
    ├── index.html              ← Open this in browser
    ├── js/config.js            ← Change API URL here
    └── README.md               ← Full frontend docs
```

## API Endpoints

All API calls go through `http://localhost:8000/api`:

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | /users/register/ | Create account |
| POST | /users/login/ | Login user |
| GET | /users/me/ | Get current user |
| POST | /detect-signal/ | Detect trading signal |
| POST | /execute-trade/ | Execute trade |
| GET | /trading/trades/ | List all trades |
| GET | /trading/trades/statistics/ | Get stats |
| POST | /trading/strategies/select/ | Change strategy |

## Next Steps

1. Read [FRONTEND_INTEGRATION.md](FRONTEND_INTEGRATION.md) for detailed setup
2. Read [frontend/README.md](frontend/README.md) for frontend features
3. Check [trading/strategies.py](trading/strategies.py) to understand SMC logic
4. Customize strategies for your trading style

---

**Ready? Start the servers and open http://localhost:8080! 🚀**
