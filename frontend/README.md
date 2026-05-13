# Trading Platform Frontend

A standalone, modern HTML5/CSS3/JavaScript SPA (Single Page Application) for trading with multi-strategy support (Scalping, Day Trading, Positional).

## Features

✅ **Responsive Design** - Works on desktop, tablet, and mobile
✅ **Authentication** - User login/registration with JWT tokens  
✅ **Multi-Strategy Support** - Switch between Scalping, Day Trading, and Positional strategies
✅ **Signal Detection** - Real-time signal detection based on SMC logic (Order Blocks, FVGs, Liquidity Sweeps)
✅ **Trade Execution** - Execute trades directly from the dashboard
✅ **Trade History** - View all trades with status and statistics
✅ **Dashboard Analytics** - Track P&L, win rate, and performance metrics
✅ **Dark Theme** - Professional dark UI with accent colors

## Getting Started

### Prerequisites

- A Django backend running at `http://localhost:8000`
- Python 3.8+
- No build process required - pure HTML/CSS/JavaScript

### Installation

1. **Clone/Download the Frontend**
```bash
cd frontend
```

2. **Start a Local Web Server**

**Using Python 3:**
```bash
python -m http.server 8080
```

**Using Python 2:**
```bash
python -m SimpleHTTPServer 8080
```

**Using Node.js (http-server):**
```bash
npx http-server -p 8080
```

**Using PHP:**
```bash
php -S localhost:8080
```

3. **Open in Browser**
```
http://localhost:8080
```

## Configuration

Edit `js/config.js` to change API endpoint and other settings:

```javascript
const CONFIG = {
    API_BASE: 'http://localhost:8000/api',  // Change this if API is elsewhere
    ALERT_DURATION: 5000,
    REFRESH_INTERVAL: 30000
};
```

## Project Structure

```
frontend/
├── index.html              # Main entry point
├── css/
│   ├── style.css          # Global styles, forms, tables, modals
│   └── dashboard.css      # Dashboard-specific components
├── js/
│   ├── config.js          # Configuration & constants
│   ├── api.js             # API client (fetch wrappers)
│   ├── auth.js            # Authentication logic
│   ├── ui.js              # UI rendering functions
│   └── app.js             # Main app controller & router
└── README.md              # This file
```

## Module Architecture

### config.js
Centralized configuration containing:
- API base URL
- Trading strategies definitions (Scalping, Day Trading, Positional)
- Page names and constants

### api.js
API client providing methods:
- `login(username, password)` - User authentication
- `register(username, email, password)` - Create account
- `detectSignal(symbol, candles)` - Detect trading signals
- `executeTrade(symbol, direction, entry, sl, tp)` - Execute trades
- `selectStrategy(strategy)` - Switch trading strategy
- `getTrades()` - Fetch trade history
- `getStatistics()` - Get performance statistics

### auth.js
Authentication service managing:
- JWT token storage & retrieval
- Login/logout flow
- Session persistence
- Authentication checks

### ui.js
UI rendering with:
- Template functions for pages (login, register, dashboard)
- Alert system
- Price/date/currency formatting
- Component rendering helpers

### app.js
Main application controller:
- Page routing
- Dashboard refresh logic
- Event handlers for trades & signals
- Strategy selection

## Usage Workflow

### 1. **Login/Register**
- Create new account or login with existing credentials
- JWT token stored in localStorage automatically

### 2. **Select Strategy**
- Choose from 3 trading strategies:
  - **Scalping**: Fast trades on M1-M5, loose confluence
  - **Day Trading**: Medium-term trades on M5-M15, 2+ signal requirement
  - **Positional**: Long-term trades on M15-Daily, strict 1:3 R:R

### 3. **Detect Signals**
- Enter symbol (e.g., EURUSD)
- Click "Detect Signal" to analyze chart patterns
- View signal details: direction, entry, SL, TP, confidence

### 4. **Execute Trades**
- Fill trade form with:
  - Symbol
  - Direction (Buy/Sell)
  - Entry, Stop Loss, Take Profit prices
- Click "Execute Trade"
- Trade appears in history immediately

### 5. **Monitor Performance**
- Dashboard shows real-time stats:
  - Account balance
  - Total P&L
  - Win rate
  - Trades by strategy
- Auto-refreshes every 30 seconds

## API Integration

The frontend expects a Django REST API at `API_BASE/api` with these endpoints:

```
POST   /users/login/                    - User authentication
POST   /users/register/                 - Create account
GET    /users/me/                       - Get current user
POST   /detect-signal/                  - Detect trading signal
POST   /execute-trade/                  - Execute trade
GET    /trading/trades/                 - List trades
GET    /trading/trades/statistics/      - Get stats
GET    /trading/strategies/available/   - Get strategy list
GET    /trading/strategies/current/     - Get current strategy
POST   /trading/strategies/select/      - Switch strategy
```

See Django backend documentation for request/response formats.

## Authentication

The frontend uses JWT (JSON Web Tokens) for authentication:

1. User logs in with username/password
2. Backend returns `access` and `refresh` tokens
3. Tokens stored in localStorage
4. `Authorization: Bearer <token>` header on all API requests
5. Invalid tokens trigger automatic logout

## Browser Compatibility

- Chrome/Chromium 90+
- Firefox 88+
- Safari 14+
- Edge 90+

## CSS Variables (Theming)

Modify colors by editing `:root` in `css/style.css`:

```css
:root {
    --primary: #2a9d8f;        /* Main theme color */
    --primary-dark: #1e7e74;
    --bg-dark: #0f1419;        /* Main background */
    --bg-card: #1a1f2e;        /* Card backgrounds */
    --border-color: #2a3f5f;
    --text-light: #e0e0e0;
    --text-muted: #999;
    --success: #4caf50;
    --error: #f44336;
    --warning: #ffa726;
}
```

## Troubleshooting

**CORS Errors?**
- Ensure backend has `django-cors-headers` installed
- Check `CORS_ALLOWED_ORIGINS` in Django settings

**Login fails?**
- Verify API_BASE URL in config.js
- Check backend is running on expected port
- Verify user credentials are correct

**Trades not appearing?**
- Check network tab for API errors
- Verify JWT token is valid
- Dashboard auto-refreshes every 30 seconds

**Blank page?**
- Open browser console (F12) for JavaScript errors
- Check that all JS files loaded (Network tab)
- Verify web server is serving files correctly

## Development

### Adding New Features

1. Add UI templates in `js/ui.js` using TEMPLATES object
2. Add API methods in `js/api.js`
3. Add page logic in `js/app.js`
4. Add styles in `css/dashboard.css` or `css/style.css`

### Debugging

Open browser Developer Tools (F12):
- **Console**: See JavaScript errors and logs
- **Network**: Check API requests/responses
- **Application**: View localStorage and cookies
- **Elements**: Inspect HTML and CSS

## Performance Tips

- Dashboard refreshes every 30 seconds (configurable in config.js)
- Trades table loads last 50 trades (paginate if needed)
- Statistics cached until next refresh
- No external dependencies = fast load time

## License

Part of the Trading Platform project. See main README for license details.

## Support

For issues or questions:
1. Check browser console for errors
2. Verify API endpoint connectivity
3. Check backend logs for API errors
4. Review configuration in config.js
