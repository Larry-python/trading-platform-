// Configuration
const CONFIG = {
    // Change this to your API URL
    API_BASE: 'http://localhost:8000/api',
    
    // App version
    VERSION: '1.0.0',
    
    // Timeouts
    ALERT_DURATION: 5000,
    API_TIMEOUT: 30000,
    REFRESH_INTERVAL: 30000,
    
    // Trade defaults
    TRADE_DEFAULTS: {
        symbol: 'EURUSD',
        entry: 1.0850,
        stop_loss: 1.0820,
        take_profit: 1.0950
    }
};

// Constants
const STRATEGIES = {
    scalping: {
        name: 'Scalping',
        icon: '⚡',
        entry_tf: 'M1',
        confirm_tf: 'M5',
        target_pips: '5-10',
        trades_per_day: '10-50'
    },
    day_trading: {
        name: 'Day Trading',
        icon: '📊',
        entry_tf: 'M5',
        confirm_tf: 'M15',
        target_pips: '20-50',
        trades_per_day: '2-5'
    },
    positional: {
        name: 'Positional',
        icon: '🏛️',
        entry_tf: 'M15',
        confirm_tf: 'H1',
        target_pips: '100+',
        trades_per_week: '1-3'
    }
};

// Page names
const PAGES = {
    LOGIN: 'login',
    REGISTER: 'register',
    DASHBOARD: 'dashboard'
};
