# Multi-Strategy Trading System

Complete documentation for the Django multi-strategy trading platform with SMC logic.

## Overview

Your bot now supports **three distinct trading strategies**, each optimized for different market conditions and trading styles:

1. **Scalping** - Fast, frequent trades (minutes)
2. **Day Trading** - Multiple trades per day (hours)
3. **Positional Trading** - Swing trades (days-weeks)

All strategies use **Smart Money Concepts (SMC)** to detect entries:
- Order Blocks (OB)
- Fair Value Gaps (FVG)
- Liquidity Sweeps
- Market Structure Shifts (MSS)

---

## Strategy Comparison

### 1. SCALPING 🔥

**When to use:** Active traders, high volume, rapid execution

| Aspect | Details |
|--------|---------|
| **Timeframes** | M1 (entry) + M5 (confirmation) |
| **Hold Time** | Minutes |
| **Target** | 5-10 pips per trade |
| **Stop Loss** | 3-5 pips (tight) |
| **Max Trades/Day** | 10-50 |
| **Position Size** | 0.01 - 0.5 lots |
| **Risk Level** | Low |
| **Best For** | Full-time traders, fast reflexes |

**SMC Logic:**
```
M1 (Entry):  Micro-BOS + Liquidity grab
M5 (Confirm): Order Block + FVG
→ Enter with tight 5-pip target
```

**When it's effective:**
- During high liquidity hours (market opens)
- Trending markets with clear structure
- When you're actively monitoring

**Risks:**
- High commission impact (many trades)
- Requires constant attention
- Slippage can hurt tight stops

---

### 2. DAY TRADING ⚖️

**When to use:** Full-time traders, balanced risk/reward, multiple setups

| Aspect | Details |
|--------|---------|
| **Timeframes** | M5 (entry) + M15 (confirmation) |
| **Hold Time** | Hours |
| **Target** | 20-50 pips per trade |
| **Stop Loss** | 10-15 pips (moderate) |
| **Max Trades/Day** | 2-5 |
| **Position Size** | 0.1 - 2.0 lots |
| **Risk Level** | Medium |
| **Best For** | Active traders, 4-8 hour commitment |

**SMC Logic:**
```
M15 (Bias):      Order Block + MSS
M5 (Entry):      Confluence of 2+ signals
Requires:        OB + FVG + Liquidity grab
→ 20-50 pips target with 10-15 pip stop
```

**When it's effective:**
- Mix of trend and range days
- Good for EUR/USD and GBP/USD
- European and US sessions

**Advantages:**
- Balanced risk/reward (1:2-1:3)
- Fewer trades = lower costs
- Time to analyze before entry

---

### 3. POSITIONAL 🎯

**When to use:** Part-time traders, swing trades, long holds

| Aspect | Details |
|--------|---------|
| **Timeframes** | M15 (entry) + H1 (bias) + Daily (confirmation) |
| **Hold Time** | Days to weeks |
| **Target** | 100-500 pips per trade |
| **Stop Loss** | 30-50 pips (wide) |
| **Max Trades/Week** | 1-3 |
| **Position Size** | 0.5 - 5.0 lots |
| **Risk Level** | Medium-High |
| **Best For** | Part-time traders, swing traders |

**SMC Logic:**
```
Daily (Macro):   Identify major trend
H1 (Confirm):    Order Block + MSS
M15 (Entry):     FVG + confluence
Risk/Reward:     Minimum 1:3
→ Hold for 100+ pips target
```

**When it's effective:**
- Strong trend days (breakouts)
- High-impact news setups
- Structural support/resistance zones

**Advantages:**
- Huge profit potential (100+ pips)
- Can trade part-time
- Let winners run

**Risks:**
- Wider stops = higher loss if wrong
- Need patience (days to weeks)
- Overnight gaps

---

## API Endpoints

### User Strategy Selection

**View available strategies:**
```bash
GET /api/trading/strategies/available/
```

Response:
```json
{
  "scalping": {
    "name": "Scalping",
    "parameters": {
      "entry_tf": "M1",
      "confirmation_tf": "M5",
      "stop_loss_pips": "3-5",
      "target_pips": "5-10",
      "trades_per_day": "10-50"
    }
  },
  "day_trading": {...},
  "positional": {...}
}
```

**Get current user's strategy:**
```bash
GET /api/trading/strategies/current/
```

**Select/change strategy:**
```bash
POST /api/trading/strategies/select/
{
  "strategy": "day_trading"
}
```

**Compare all strategies:**
```bash
GET /api/trading/strategies/comparison/
```

### Signal Detection

**Detect signal using user's strategy:**
```bash
POST /api/detect-signal/
{
  "symbol": "EURUSD",
  "candles": {
    "M1": [...candles...],
    "M5": [...candles...],
    "M15": [...candles...],
    "H1": [...candles...]
  }
}
```

Response:
```json
{
  "found": true,
  "signal": {
    "direction": "buy",
    "entry_price": 1.0850,
    "stop_loss": 1.0820,
    "take_profit": 1.0950,
    "confidence": 85.0,
    "reason": "Day Trading: OB=true, FVG=true, LiqGrab=true, Confluences=3",
    "required_timeframes": {
      "entry": "M5",
      "confirmation": "M15"
    }
  }
}
```

### Execute Signal

**Execute detected signal as trade:**
```bash
POST /api/execute-signal/
{
  "symbol": "EURUSD",
  "signal": {
    "direction": "buy",
    "entry_price": 1.0850,
    "stop_loss": 1.0820,
    "take_profit": 1.0950,
    "confidence": 85.0
  }
}
```

### View Trades by Strategy

**Get trades for specific strategy:**
```bash
GET /api/trading/trades/by_strategy/?strategy=scalping
GET /api/trading/trades/by_strategy/?strategy=day_trading
GET /api/trading/trades/by_strategy/?strategy=positional
```

**View statistics by strategy:**
```bash
GET /api/trading/trades/statistics/
```

Response:
```json
{
  "total_trades": 150,
  "wins": 87,
  "losses": 63,
  "win_rate": 58.0,
  "total_pnl": 3450.50,
  "by_strategy": {
    "scalping": {
      "count": 50,
      "wins": 32,
      "losses": 18,
      "pnl": 850.00
    },
    "day_trading": {
      "count": 80,
      "wins": 45,
      "losses": 35,
      "pnl": 1750.50
    },
    "positional": {
      "count": 20,
      "wins": 10,
      "losses": 10,
      "pnl": 850.00
    }
  }
}
```

---

## How Strategies Use SMC

### Scalping Entry Logic
```python
1. GET M5 data
   ├─ Find Order Block (recent, tight)
   └─ Find Fair Value Gap
   
2. GET M1 data
   ├─ Detect Micro Break of Structure (BOS)
   └─ Detect Liquidity Grab
   
3. IF (OB or FVG) AND (micro-BOS or liq-grab)
   └─ ENTER with tight 5-pip stop
```

### Day Trading Entry Logic
```python
1. GET M15 data
   ├─ Find Order Block
   └─ Find Fair Value Gap
   
2. GET M5 data
   └─ Confirm with Liquidity Grab
   
3. IF 2+ confluences (OB + FVG + Liq)
   └─ ENTER with 10-15 pip stop
```

### Positional Entry Logic
```python
1. GET H1 data
   ├─ Detect Market Structure Shift (MSS=buy)
   └─ Find Major Order Block
   
2. GET M15 data
   └─ Confirm FVG + OB
   
3. IF H1 MSS confirmed AND M15 entry setup
   ├─ Check Risk/Reward ≥ 1:3
   └─ ENTER with 30-50 pip stop, 100+ target
```

---

## Position Sizing by Strategy

All strategies use **risk-based position sizing**:

```
Position Size = (Account Balance × Risk%) / (Entry - Stop Loss) in pips

But adjusted per strategy:
```

### Scalping
```
Risk% = 0.5 × Your Setting  (half normal)
Example: If risk_percentage = 2%, scalps use 1%
Result: 0.01 - 0.5 lots
```

### Day Trading
```
Risk% = 1.0 × Your Setting  (normal)
Example: If risk_percentage = 2%, day trades use 2%
Result: 0.1 - 2.0 lots
```

### Positional
```
Risk% = 1.0 × Your Setting  (normal)
But requires 1:3 minimum R:R
Example: If risk_percentage = 2%, positional trades use 2%
Result: 0.5 - 5.0 lots
```

---

## Choosing Your Strategy

### Choose SCALPING if:
✅ You can trade 4-8 hours actively  
✅ You want to make 10-50 trades/day  
✅ You're comfortable with tight entry/exit  
✅ You have fast internet/low latency  
✅ You prefer small, frequent wins  

### Choose DAY TRADING if:
✅ You can trade 4-8 hours daily  
✅ You prefer 2-5 quality trades/day  
✅ You want balanced risk/reward  
✅ You like analyzing before entry  
✅ You're full-time trader  

### Choose POSITIONAL if:
✅ You trade part-time (1-2 hours/day)  
✅ You prefer 1-3 trades/week  
✅ You can hold 1-4 weeks per trade  
✅ You want large profits per trade  
✅ You're comfortable with wider stops  

---

## Setting Up Each Strategy

### Database Migration
```bash
python manage.py makemigrations
python manage.py migrate
```

### Python Code Example

1. **Create user:**
```python
from django.contrib.auth.models import User

user = User.objects.create_user(
    username='trader',
    email='trader@example.com',
    password='password'
)
```

2. **Select strategy:**
```python
user.profile.trading_strategy = 'scalping'  # or 'day_trading' or 'positional'
user.profile.save()
```

3. **Get signals:**
```python
from trading.service import TradingService
from broker.broker_interface import get_broker

broker = get_broker('sandbox')
service = TradingService(user, broker)

# Detect signal (strategy auto-selected)
signal = service.detect_strategy_signal('EURUSD', candles_dict)

if signal:
    print(f"Signal: {signal.direction} at {signal.entry_price}")
    print(f"Confidence: {signal.confidence}%")
    
    # Execute if confident
    if signal.confidence > 80:
        trade = service.execute_signal(signal, 'EURUSD')
```

### API Example (cURL)

1. **Get available strategies:**
```bash
curl http://localhost:8000/api/trading/strategies/available/ \
  -H "Authorization: Bearer ACCESS_TOKEN"
```

2. **Select strategy:**
```bash
curl -X POST http://localhost:8000/api/trading/strategies/select/ \
  -H "Authorization: Bearer ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"strategy": "day_trading"}'
```

3. **Detect signal:**
```bash
curl -X POST http://localhost:8000/api/detect-signal/ \
  -H "Authorization: Bearer ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "EURUSD",
    "candles": {
      "M1": [...],
      "M5": [...],
      "M15": [...],
      "H1": [...]
    }
  }'
```

4. **Execute signal:**
```bash
curl -X POST http://localhost:8000/api/execute-signal/ \
  -H "Authorization: Bearer ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "EURUSD",
    "signal": {
      "direction": "buy",
      "entry_price": 1.0850,
      "stop_loss": 1.0820,
      "take_profit": 1.0950,
      "confidence": 85.0
    }
  }'
```

---

## Trade Tracking

Each trade automatically records:
- Strategy used
- Entry timeframe
- Confirmation timeframe
- SMC signals found
- Profit/Loss
- Win rate by strategy

**View trade by strategy:**
```bash
GET /api/trading/trades/?strategy=scalping
GET /api/trading/trades/?strategy=day_trading
GET /api/trading/trades/?strategy=positional
```

---

## Tips for Success

### For Scalping:
- Trade high-liquidity pairs (EURUSD, GBPUSD)
- Trade during active sessions (London, NY)
- Keep stops tight, don't chase
- Take profits quickly

### For Day Trading:
- Trade major sessions (overlap hours)
- Wait for 2+ SMC confluences
- Use 1:2 minimum risk/reward
- Close trades before major releases

### For Positional:
- Use daily chart for bias
- Wait for structural breaks
- Trade counter-trend pullbacks only
- Hold through intraday noise

---

## Troubleshooting

**Signal not detected?**
- Check all required timeframes provided
- Verify candle data has enough history (30+ candles)
- Ensure candle times are in UTC

**Low strategy win rate?**
- Check SMC detection accuracy
- May need tighter filter parameters
- Consider market conditions (sideways vs trending)

**Changing strategy mid-day?**
- New trades use new strategy
- Existing trades keep original strategy
- Check `/api/trading/trades/statistics/` for strategy breakdown

---

## Database Schema

```sql
-- Trade model includes strategy field
CREATE TABLE trading_trade (
  id INTEGER PRIMARY KEY,
  user_id INTEGER,
  symbol VARCHAR(20),
  strategy VARCHAR(20),  -- scalping | day_trading | positional
  entry_price DECIMAL,
  exit_price DECIMAL,
  stop_loss DECIMAL,
  take_profit DECIMAL,
  status VARCHAR(20),
  ...
);

-- User profile includes strategy selection
CREATE TABLE users_userprofile (
  id INTEGER PRIMARY KEY,
  user_id INTEGER,
  trading_strategy VARCHAR(20),  -- scalping | day_trading | positional
  risk_percentage FLOAT,
  daily_loss_limit DECIMAL,
  is_bot_active BOOLEAN,
  ...
);
```

---

**You now have a professional, multi-strategy trading platform integrated with SMC logic!** 🚀

Choose your strategy, let the system detect signals, and execute with confidence.
