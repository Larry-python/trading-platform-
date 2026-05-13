# ✅ Installation & Verification Checklist

Use this checklist to verify your trading platform is set up correctly.

## Prerequisites

- [ ] Python 3.8+ installed (`python --version`)
- [ ] Virtual environment support available
- [ ] Can run terminal/command prompt
- [ ] Browser (Chrome, Firefox, Safari, Edge)
- [ ] ~500MB free disk space

## Step 1: Backend Setup

### Python Environment
- [ ] Navigated to: `c:\Users\larry\OneDrive\Desktop\scalping`
- [ ] Created virtual environment: `python -m venv venv`
- [ ] Activated venv: `venv\Scripts\activate` (Windows) or `source venv/bin/activate` (Mac/Linux)
- [ ] Prompt shows `(venv)` prefix

### Django Installation
- [ ] Installed requirements: `pip install -r requirements_django.txt`
- [ ] Installation succeeded (no errors)
- [ ] Packages installed:
  - [ ] django==4.2.10
  - [ ] djangorestframework==3.14.0
  - [ ] django-cors-headers==4.3.1
  - [ ] djangorestframework-simplejwt==5.5.1

### Database Setup
- [ ] Ran migrations: `python manage.py migrate`
- [ ] Migrations completed successfully
- [ ] Database file created: `db.sqlite3`
- [ ] Verified no errors in system check: `python manage.py check`

### Create Admin User (Optional)
- [ ] Ran: `python manage.py createsuperuser`
- [ ] Created username/password/email
- [ ] Can access: `http://localhost:8000/admin`

## Step 2: Backend Verification

### Start Backend Server
- [ ] Terminal shows: `Starting development server at http://127.0.0.1:8000/`
- [ ] No errors in server output
- [ ] Can access: `http://localhost:8000`
- [ ] Django welcome page appears (or admin panel)

### Verify Database
- [ ] `db.sqlite3` file exists in project root
- [ ] File size > 100KB (created successfully)

### Verify Django Apps
- [ ] System check shows: `0 issues`
- [ ] No migration warnings
- [ ] App registry loaded successfully

## Step 3: Frontend Setup

### Frontend Files
- [ ] Directory exists: `frontend/`
- [ ] Files present:
  - [ ] `index.html`
  - [ ] `js/config.js`
  - [ ] `js/api.js`
  - [ ] `js/auth.js`
  - [ ] `js/ui.js`
  - [ ] `js/app.js`
  - [ ] `css/style.css`
  - [ ] `css/dashboard.css`

### Frontend Configuration
- [ ] Opened `frontend/js/config.js`
- [ ] Verified `API_BASE: 'http://localhost:8000/api'`
- [ ] No syntax errors in config.js

## Step 4: Frontend Server

### Start Web Server
- [ ] Navigated to: `frontend/` directory
- [ ] Started server: `python -m http.server 8080` (or alternative)
- [ ] Terminal shows: `Serving HTTP on ...`
- [ ] No errors starting server

### Verify Frontend Server
- [ ] Can access: `http://localhost:8080`
- [ ] Page loads without errors
- [ ] Check browser console (F12) - no critical errors

## Step 5: System Tests

### Run Diagnostics
- [ ] Opened: `http://localhost:8080/test.html`
- [ ] All 4 tests show as PASS:
  - [ ] ✓ Frontend Files
  - [ ] ✓ Backend Connection
  - [ ] ✓ CORS Policy
  - [ ] ✓ Configuration

### If Any Test Fails
- [ ] Note which test failed
- [ ] Check error message
- [ ] See troubleshooting section in `FRONTEND_INTEGRATION.md`

## Step 6: Application Testing

### Frontend Loads
- [ ] Opened: `http://localhost:8080/index.html`
- [ ] Page displays without errors
- [ ] Shows login form or dashboard
- [ ] Browser console clean (F12)

### User Registration
- [ ] Clicked "Register here"
- [ ] Filled in test account:
  - [ ] Username: `testuser`
  - [ ] Email: `test@example.com`
  - [ ] Password: `TestPass123`
- [ ] Registration succeeded
- [ ] Redirected to login page

### User Login
- [ ] Entered test credentials
- [ ] Login succeeded
- [ ] Dashboard appeared
- [ ] JWT token stored in localStorage
- [ ] No authentication errors

### Dashboard Loads
- [ ] Stats cards visible:
  - [ ] Account Balance
  - [ ] Total Trades
  - [ ] Total P&L
  - [ ] Active Strategy
- [ ] Strategy selector visible with 3 options:
  - [ ] Scalping
  - [ ] Day Trading
  - [ ] Positional
- [ ] Trade execution form visible
- [ ] Trades table visible (empty on first run)

### Strategy Selection
- [ ] Clicked on different strategy
- [ ] Strategy highlighted (selected style)
- [ ] Switched back to original
- [ ] Works smoothly without errors

### Signal Detection
- [ ] Entered symbol: `EURUSD`
- [ ] Clicked "Detect Signal"
- [ ] Got response (signal found or not found)
- [ ] No errors in browser console

### Trade Execution
- [ ] Filled trade form with values
- [ ] Clicked "Execute Trade"
- [ ] Trade appeared in history table (or got feedback)
- [ ] Statistics updated (or attempted update)

### Dashboard Refresh
- [ ] Dashboard auto-refreshes every 30 seconds
- [ ] Stats update periodically
- [ ] No console errors during refresh

## Step 7: API Verification

### Open Network Tab
- [ ] Browser DevTools → Network tab
- [ ] Perform any action
- [ ] See API requests to `localhost:8000`

### Verify API Responses
- [ ] Check requests:
  - [ ] `/api/users/login/` - Status 200
  - [ ] `/api/users/me/` - Status 200
  - [ ] `/api/trading/trades/` - Status 200
- [ ] All responses return JSON
- [ ] No 404 or 500 errors

### Verify JWT Token
- [ ] DevTools → Application → Local Storage
- [ ] Key `token` exists
- [ ] Value is long JWT string
- [ ] Format: `eyJ...` (three parts separated by dots)

## Step 8: Documentation

### Check Documentation
- [ ] Read `QUICKSTART.md` - makes sense
- [ ] Read `FRONTEND_INTEGRATION.md` - comprehensive
- [ ] Read `frontend/README.md` - clear instructions
- [ ] Read `INTEGRATION_COMPLETE.md` - overview

### Configuration Understood
- [ ] Know how to change API endpoint
- [ ] Know how to change port
- [ ] Know how to reset database
- [ ] Know where to find logs

## Step 9: Troubleshooting

### Verify Troubleshooting Steps
- [ ] Know how to check console errors (F12)
- [ ] Know how to check network requests
- [ ] Know how to restart servers
- [ ] Know how to check if ports are in use

### Test Issue Resolution
- [ ] Can kill process on port 8000
- [ ] Can kill process on port 8080
- [ ] Can start servers again
- [ ] Can reset database if needed

## Step 10: Ready for Use!

### All Verified
- [ ] Backend running at `localhost:8000`
- [ ] Frontend running at `localhost:8080`
- [ ] Both servers accessible
- [ ] Can login and use dashboard
- [ ] API calls working correctly
- [ ] No critical errors

### Optional Enhancements
- [ ] Customize theme colors in `css/style.css`
- [ ] Modify strategy parameters in `trading/strategies.py`
- [ ] Connect real broker (MT5) for live data
- [ ] Deploy to production server

## Verification Summary

**Backend:** ✓ Django running, database working, API responding
**Frontend:** ✓ SPA loading, all modules present, UI rendering
**Integration:** ✓ Communication working, JWT auth functioning
**Docs:** ✓ Setup guides available, troubleshooting documented

---

## 🎉 Success Checklist

If ALL boxes are checked:

✅ Your trading platform is fully functional!
✅ Frontend and backend are integrated!
✅ You can start trading!
✅ Refer to QUICKSTART.md for regular usage!

---

## Next Steps

1. **Keep servers running** - They can run 24/7 if needed
2. **Create multiple accounts** - Test with different strategies
3. **Integrate real broker** - Add MT5 connection for live data
4. **Monitor logs** - Check for any errors or warnings
5. **Customize** - Modify for your trading style
6. **Deploy** - Put on production server when ready

## Need Help?

See `FRONTEND_INTEGRATION.md` troubleshooting section for common issues.

---

**Status: READY TO TRADE! 🚀**
