# Scalping Trading Bot

A sophisticated algorithmic trading bot for scalping strategies using MetaTrader5, featuring fib pullback and momentum-based signals with comprehensive risk management.

## Features

- **Fib Pullback Engine**: Advanced fibonacci retracement-based entry signals
- **Momentum Confirmation**: Multi-candle momentum validation
- **Risk Management**: Daily loss limits, correlation-based position clustering, account risk percentage
- **Multi-Asset Support**: Forex, commodities, and cryptocurrencies
- **Backtesting**: Walk-forward out-of-sample testing
- **Live Monitoring**: Telegram notifications and structured logging
- **Execution Safety**: Intent deduplication, order pre-flight checks, MT5 session management

## Prerequisites

- Python 3.8+
- MetaTrader5 terminal installed and configured
- Active trading account with MT5 API access
- Telegram bot token (optional, for notifications)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd scalping
```

2. Create a virtual environment:
```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Install MetaTrader5 terminal and ensure it's running.

## Configuration

1. Copy `.env.example` to `.env` and fill in your credentials:
```env
MT5_ACCOUNT=your_account_number
MT5_PASSWORD=your_password
MT5_SERVER=your_server
MT5_PATH=path/to/terminal.exe  # Optional
TELEGRAM_TOKEN=your_bot_token  # Optional
TELEGRAM_CHAT_ID=your_chat_id  # Optional
EMAIL=your_myfxbook_email  # Optional
PASSWORD=your_myfxbook_password  # Optional
```

2. Adjust trading parameters in `trading.py` or create a config file:
   - `ACCOUNT_RISK_PCT`: Risk percentage per trade
   - `MAX_DAILY_LOSS_PCT`: Maximum daily drawdown
   - `SYMBOLS`: List of symbols to trade
   - `ENTRY_TF`: Entry timeframe
   - `RISK_REWARD`: Risk-reward ratio

## Usage

### Backtesting

Run backtests to evaluate strategy performance:

```bash
python trading.py  # With BACKTEST_MODE = True
```

### Live Trading

Start the live trading bot:

```bash
python trading.py
```

The bot will:
- Scan configured symbols every `POLL_INTERVAL_SECS`
- Detect signals using fib pullback + momentum
- Place orders with proper risk management
- Send Telegram notifications for trades
- Log all events to `logs/`

### Testing

Run the test suite:

```bash
pytest tests/
```

## Architecture

- `trading.py`: Main entry point and orchestration
- `scanner.py`: Market scanning and data retrieval
- `signal_engine.py`: Signal detection algorithms
- `trade_executor.py`: Order execution and position management
- `bot/`: Core trading components
  - `risk_manager.py`: Risk controls and limits
  - `mt5_session.py`: MT5 connection management
  - `execution_state.py`: Trade lifecycle tracking
  - `logger_setup.py`: Logging configuration
  - `fib_backtest.py`: Backtesting utilities

## Risk Warnings

- This bot trades with real money. Use at your own risk.
- Always backtest strategies thoroughly.
- Start with small position sizes.
- Monitor the bot's performance closely.
- Ensure your MT5 terminal is secure and up-to-date.

## Troubleshooting

### Common Issues

1. **MT5 Connection Failed**: Ensure MT5 terminal is running and credentials are correct.
2. **Import Errors**: Install all dependencies from `requirements.txt`.
3. **No Signals**: Check symbol availability and market conditions.
4. **Telegram Not Working**: Verify bot token and chat ID.

### Logs

Check `logs/` directory for detailed logs. Enable structured logging by setting `USE_STRUCTURED_LOGGING = True`.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## License

[Add your license here]</content>
<parameter name="filePath">c:\Users\larry\OneDrive\Desktop\scalping\README.md