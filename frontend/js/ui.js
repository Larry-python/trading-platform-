// UI Service
const UI = {
    showAlert(message, type = 'info', duration = CONFIG.ALERT_DURATION) {
        const container = document.getElementById('alerts');
        const id = 'alert-' + Date.now();
        
        const alertEl = document.createElement('div');
        alertEl.id = id;
        alertEl.className = `alert ${type}`;
        alertEl.innerHTML = `
            ${this.getAlertIcon(type)} ${message}
            <span class="alert-close" onclick="UI.closeAlert('${id}')">×</span>
        `;
        
        container.appendChild(alertEl);
        
        setTimeout(() => this.closeAlert(id), duration);
    },
    
    closeAlert(id) {
        const el = document.getElementById(id);
        if (el) el.remove();
    },
    
    getAlertIcon(type) {
        const icons = {
            success: '✓',
            error: '✕',
            warning: '⚠',
            info: 'ℹ'
        };
        return icons[type] || 'ℹ';
    },
    
    showLoading() {
        return `<div class="loader"></div>`;
    },
    
    renderPage(html) {
        document.getElementById('app').innerHTML = html;
    },
    
    formatPrice(price) {
        return parseFloat(price).toFixed(5);
    },
    
    formatDate(dateString) {
        return new Date(dateString).toLocaleString();
    },
    
    formatCurrency(value) {
        return '$' + parseFloat(value).toFixed(2);
    }
};

// Template helpers
const TEMPLATES = {
    header(user) {
        return `
            <div class="header">
                <h1>🤖 Trading Platform</h1>
                <div class="header-right">
                    <div class="user-info">
                        <div>Welcome</div>
                        <div class="username">${user.username}</div>
                    </div>
                    <button class="btn btn-danger btn-small" onclick="AUTH.logout()">Logout</button>
                </div>
            </div>
        `;
    },
    
    loginPage() {
        return `
            <div class="page active" id="page-login">
                <div class="auth-container">
                    <div class="auth-box">
                        <h2>🔐 Login</h2>
                        <form onsubmit="APP.handleLogin(event)">
                            <div class="form-group">
                                <label>Username</label>
                                <input type="text" id="login-username" placeholder="Enter username" required>
                            </div>
                            <div class="form-group">
                                <label>Password</label>
                                <input type="password" id="login-password" placeholder="Enter password" required>
                            </div>
                            <button type="submit" class="btn" style="width: 100%;">Login</button>
                        </form>
                        <div class="auth-link">
                            Don't have an account? <a onclick="APP.setCurrentPage('register')">Register here</a>
                        </div>
                    </div>
                </div>
            </div>
        `;
    },
    
    registerPage() {
        return `
            <div class="page active" id="page-register">
                <div class="auth-container">
                    <div class="auth-box">
                        <h2>📝 Create Account</h2>
                        <form onsubmit="APP.handleRegister(event)">
                            <div class="form-group">
                                <label>Username</label>
                                <input type="text" id="register-username" placeholder="Choose username" required>
                            </div>
                            <div class="form-group">
                                <label>Email</label>
                                <input type="email" id="register-email" placeholder="your@email.com" required>
                            </div>
                            <div class="form-group">
                                <label>Password</label>
                                <input type="password" id="register-password" placeholder="Create password" required>
                            </div>
                            <div class="form-group">
                                <label>Confirm Password</label>
                                <input type="password" id="register-password2" placeholder="Confirm password" required>
                            </div>
                            <button type="submit" class="btn" style="width: 100%;">Register</button>
                        </form>
                        <div class="auth-link">
                            Already have an account? <a onclick="APP.setCurrentPage('login')">Login here</a>
                        </div>
                    </div>
                </div>
            </div>
        `;
    },
    
    dashboardPage(user) {
        return `
            ${this.header(user)}
            <div class="page active" id="page-dashboard">
                <div class="container">
                    <h2 style="margin-bottom: 30px;">📊 Trading Dashboard</h2>
                    
                    <!-- Stats -->
                    <div id="dashboard-stats"></div>
                    
                    <!-- Strategy Selection -->
                    <div class="card" style="margin-bottom: 30px;">
                        <div class="card-title">🔄 Select Strategy</div>
                        <div id="strategy-selector"></div>
                    </div>
                    
                    <!-- Trade Section -->
                    <div class="grid-2">
                        <div class="card">
                            <div class="card-title">🔍 Detect Signal</div>
                            <div class="form-group">
                                <label>Symbol</label>
                                <input type="text" id="signal-symbol" value="EURUSD" placeholder="EURUSD">
                            </div>
                            <button class="btn" onclick="APP.detectSignal()" style="width: 100%;">Detect Signal</button>
                            <div id="signal-result"></div>
                        </div>
                        
                        <div class="card">
                            <div class="card-title">💥 Execute Trade</div>
                            <div class="trade-form">
                                <div class="form-group">
                                    <label>Symbol</label>
                                    <input type="text" id="trade-symbol" value="EURUSD" placeholder="EURUSD">
                                </div>
                                <div class="form-row">
                                    <div class="form-group">
                                        <label>Direction</label>
                                        <select id="trade-direction">
                                            <option value="buy">🟢 Buy</option>
                                            <option value="sell">🔴 Sell</option>
                                        </select>
                                    </div>
                                    <div class="form-group">
                                        <label>Entry</label>
                                        <input type="number" id="trade-entry" value="1.0850" step="0.00001">
                                    </div>
                                </div>
                                <div class="form-row">
                                    <div class="form-group">
                                        <label>Stop Loss</label>
                                        <input type="number" id="trade-sl" value="1.0820" step="0.00001">
                                    </div>
                                    <div class="form-group">
                                        <label>Take Profit</label>
                                        <input type="number" id="trade-tp" value="1.0950" step="0.00001">
                                    </div>
                                </div>
                                <button class="btn" onclick="APP.executeTrade()" style="width: 100%;">Execute Trade</button>
                            </div>
                        </div>
                    </div>
                    
                    <!-- Trades Table -->
                    <div class="card trades-section">
                        <div class="card-title">📋 Recent Trades</div>
                        <div id="trades-table"></div>
                    </div>
                    
                    <!-- Statistics -->
                    <div class="grid-2" style="margin-top: 30px;">
                        <div class="card">
                            <div class="card-title">📊 Statistics</div>
                            <div id="statistics"></div>
                        </div>
                        <div class="card">
                            <div class="card-title">⚙️ System Status</div>
                            <div id="system-status"></div>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }
};
