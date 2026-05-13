// Main App Controller
const APP = {
    currentPage: PAGES.LOGIN,
    currentUser: null,
    currentStrategy: 'scalping',
    refreshInterval: null,
    
    async init() {
        // Check if user is authenticated
        const isAuth = await AUTH.checkAuth();
        
        if (isAuth) {
            await this.loadDashboard();
        } else {
            this.setCurrentPage(PAGES.LOGIN);
        }
    },
    
    setCurrentPage(page) {
        this.currentPage = page;
        
        if (page === PAGES.LOGIN) {
            UI.renderPage(TEMPLATES.loginPage());
        } else if (page === PAGES.REGISTER) {
            UI.renderPage(TEMPLATES.registerPage());
        } else if (page === PAGES.DASHBOARD) {
            this.loadDashboard();
        }
    },
    
    async loadDashboard() {
        try {
            const user = await API.getCurrentUser();
            this.currentUser = user;
            this.currentStrategy = user.profile.trading_strategy;
            
            UI.renderPage(TEMPLATES.dashboardPage(user));
            
            await this.refreshDashboard();
            
            // Auto-refresh every 30 seconds
            if (this.refreshInterval) clearInterval(this.refreshInterval);
            this.refreshInterval = setInterval(() => this.refreshDashboard(), CONFIG.REFRESH_INTERVAL);
        } catch (error) {
            AUTH.logout();
        }
    },
    
    async refreshDashboard() {
        await this.updateStats();
        await this.updateStrategySelector();
        await this.updateTrades();
        await this.updateStatistics();
        this.updateSystemStatus();
    },
    
    async updateStats() {
        try {
            const stats = await API.getStatistics();
            const html = `
                <div class="dashboard-header">
                    <div class="stat-card">
                        <div class="stat-label">💰 Account Balance</div>
                        <div class="stat-value">$10,000.00</div>
                        <div class="stat-change">↑ +$${(stats.daily_pnl || 0).toFixed(2)}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">📈 Total Trades</div>
                        <div class="stat-value">${stats.total_trades || 0}</div>
                        <div class="stat-change positive">Win Rate: ${(stats.win_rate || 0).toFixed(1)}%</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">💹 Total P&L</div>
                        <div class="stat-value ${(stats.total_pnl || 0) >= 0 ? 'stat-positive' : 'stat-negative'}">
                            $${(stats.total_pnl || 0).toFixed(2)}
                        </div>
                        <div class="stat-change positive">Today: $${(stats.daily_pnl || 0).toFixed(2)}</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-label">🎯 Active Strategy</div>
                        <div class="stat-value" style="text-transform: capitalize;">${this.currentStrategy.replace('_', ' ')}</div>
                        <div class="stat-change">Confidence: 0%</div>
                    </div>
                </div>
            `;
            document.getElementById('dashboard-stats').innerHTML = html;
        } catch (error) {
            console.error('Error updating stats:', error);
        }
    },
    
    async updateStrategySelector() {
        try {
            const html = `
                <div class="strategy-grid">
                    ${Object.entries(STRATEGIES).map(([key, strategy]) => `
                        <div class="strategy-option ${key === this.currentStrategy ? 'selected' : ''}" 
                             onclick="APP.selectStrategy('${key}')">
                            <div class="strategy-name">${strategy.icon} ${strategy.name}</div>
                            <div class="strategy-details">
                                <div class="strategy-detail">
                                    <div>Entry TF</div>
                                    <div class="strategy-detail-value">${strategy.entry_tf}</div>
                                </div>
                                <div class="strategy-detail">
                                    <div>Target</div>
                                    <div class="strategy-detail-value">${strategy.target_pips}</div>
                                </div>
                                <div class="strategy-detail">
                                    <div>Trades</div>
                                    <div class="strategy-detail-value">${strategy.trades_per_day || strategy.trades_per_week}</div>
                                </div>
                            </div>
                        </div>
                    `).join('')}
                </div>
            `;
            document.getElementById('strategy-selector').innerHTML = html;
        } catch (error) {
            console.error('Error updating strategies:', error);
        }
    },
    
    async selectStrategy(strategy) {
        try {
            await API.selectStrategy(strategy);
            this.currentStrategy = strategy;
            await this.updateStrategySelector();
            UI.showAlert(`Strategy changed to ${strategy}`, 'success');
        } catch (error) {
            UI.showAlert('Error changing strategy: ' + error.message, 'error');
        }
    },
    
    async detectSignal() {
        const symbol = document.getElementById('signal-symbol').value;
        const resultEl = document.getElementById('signal-result');
        
        if (!symbol) {
            UI.showAlert('Please enter a symbol', 'error');
            return;
        }
        
        resultEl.innerHTML = `<div style="text-align: center;">${UI.showLoading()} Detecting signal...</div>`;
        resultEl.classList.add('show');
        
        try {
            const result = await API.detectSignal(symbol, {});
            
            if (result.found) {
                resultEl.innerHTML = `
                    <div class="signal-result show">
                        <div class="signal-found">✓ Signal Found!</div>
                        <div class="signal-info">
                            <div class="signal-info-row">
                                <span class="signal-info-label">Direction:</span>
                                <span class="signal-info-value">${result.signal.direction.toUpperCase()}</span>
                            </div>
                            <div class="signal-info-row">
                                <span class="signal-info-label">Entry:</span>
                                <span class="signal-info-value">${UI.formatPrice(result.signal.entry_price)}</span>
                            </div>
                            <div class="signal-info-row">
                                <span class="signal-info-label">SL:</span>
                                <span class="signal-info-value">${UI.formatPrice(result.signal.stop_loss)}</span>
                            </div>
                            <div class="signal-info-row">
                                <span class="signal-info-label">TP:</span>
                                <span class="signal-info-value">${UI.formatPrice(result.signal.take_profit)}</span>
                            </div>
                            <div class="signal-info-row">
                                <span class="signal-info-label">Confidence:</span>
                                <span class="signal-info-value">${result.signal.confidence}%</span>
                            </div>
                        </div>
                    </div>
                `;
            } else {
                resultEl.innerHTML = `
                    <div class="signal-result show">
                        <div class="signal-not-found">⚠ No signal detected</div>
                    </div>
                `;
            }
        } catch (error) {
            resultEl.innerHTML = `
                <div class="signal-result show">
                    <div class="signal-error">✕ Error: ${error.message}</div>
                </div>
            `;
        }
    },
    
    async executeTrade() {
        const symbol = document.getElementById('trade-symbol').value;
        const direction = document.getElementById('trade-direction').value;
        const entry = parseFloat(document.getElementById('trade-entry').value);
        const sl = parseFloat(document.getElementById('trade-sl').value);
        const tp = parseFloat(document.getElementById('trade-tp').value);
        
        if (!symbol || !entry || !sl || !tp) {
            UI.showAlert('Please fill all fields', 'error');
            return;
        }
        
        try {
            const result = await API.executeTrade(symbol, direction, entry, sl, tp);
            UI.showAlert(`Trade executed! Ticket: ${result.ticket}`, 'success');
            await this.updateTrades();
        } catch (error) {
            UI.showAlert('Error: ' + error.message, 'error');
        }
    },
    
    async updateTrades() {
        try {
            const result = await API.getTrades();
            const trades = result.results || [];
            
            if (trades.length === 0) {
                document.getElementById('trades-table').innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">📭</div>
                        <div class="empty-state-text">No trades yet</div>
                    </div>
                `;
                return;
            }
            
            const html = `
                <div class="trades-container">
                    <table class="table">
                        <thead>
                            <tr>
                                <th>Symbol</th>
                                <th>Type</th>
                                <th>Entry</th>
                                <th>SL</th>
                                <th>TP</th>
                                <th>Strategy</th>
                                <th>Status</th>
                                <th>Time</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${trades.map(trade => `
                                <tr>
                                    <td>${trade.symbol}</td>
                                    <td>${trade.trade_type.toUpperCase()}</td>
                                    <td>${UI.formatPrice(trade.entry_price)}</td>
                                    <td>${UI.formatPrice(trade.stop_loss)}</td>
                                    <td>${UI.formatPrice(trade.take_profit)}</td>
                                    <td>${trade.strategy}</td>
                                    <td><span class="badge badge-${trade.status}">${trade.status.toUpperCase()}</span></td>
                                    <td>${UI.formatDate(trade.opened_at)}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            `;
            document.getElementById('trades-table').innerHTML = html;
        } catch (error) {
            console.error('Error updating trades:', error);
        }
    },
    
    async updateStatistics() {
        try {
            const stats = await API.getStatistics();
            const html = `
                <div class="stats-breakdown">
                    <div class="stat-item">
                        <span class="stat-item-label">Total P&L</span>
                        <span class="stat-item-value">${UI.formatCurrency(stats.total_pnl || 0)}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-item-label">Today's P&L</span>
                        <span class="stat-item-value">${UI.formatCurrency(stats.daily_pnl || 0)}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-item-label">Win Rate</span>
                        <span class="stat-item-value">${(stats.win_rate || 0).toFixed(1)}%</span>
                    </div>
                    ${Object.entries(stats.by_strategy || {}).map(([strategy, data]) => `
                        <div style="border-top: 1px solid var(--border-color); margin-top: 10px; padding-top: 10px;">
                            <strong style="text-transform: capitalize;">${strategy}</strong>
                            <div class="stat-item">
                                <span class="stat-item-label">Trades</span>
                                <span class="stat-item-value">${data.count}</span>
                            </div>
                            <div class="stat-item">
                                <span class="stat-item-label">Wins</span>
                                <span class="stat-item-value">${data.wins}</span>
                            </div>
                            <div class="stat-item">
                                <span class="stat-item-label">P&L</span>
                                <span class="stat-item-value">${UI.formatCurrency(data.pnl)}</span>
                            </div>
                        </div>
                    `).join('')}
                </div>
            `;
            document.getElementById('statistics').innerHTML = html;
        } catch (error) {
            console.error('Error updating statistics:', error);
        }
    },
    
    updateSystemStatus() {
        const html = `
            <div class="system-status">
                <div class="status-indicator">
                    <div class="status-dot"></div>
                    <span class="status-text">API Status</span>
                    <span class="status-value">🟢 Online</span>
                </div>
                <div class="status-indicator">
                    <div class="status-dot"></div>
                    <span class="status-text">Broker Connection</span>
                    <span class="status-value">🟢 Connected</span>
                </div>
                <div class="status-indicator">
                    <div class="status-dot"></div>
                    <span class="status-text">Database</span>
                    <span class="status-value">🟢 Active</span>
                </div>
                <div class="stat-item">
                    <span class="stat-item-label">Last Sync</span>
                    <span class="stat-item-value">${new Date().toLocaleTimeString()}</span>
                </div>
            </div>
        `;
        document.getElementById('system-status').innerHTML = html;
    },
    
    async handleLogin(event) {
        event.preventDefault();
        
        const username = document.getElementById('login-username').value;
        const password = document.getElementById('login-password').value;
        
        if (await AUTH.login(username, password)) {
            await this.loadDashboard();
        }
    },
    
    async handleRegister(event) {
        event.preventDefault();
        
        const username = document.getElementById('register-username').value;
        const email = document.getElementById('register-email').value;
        const password = document.getElementById('register-password').value;
        const password2 = document.getElementById('register-password2').value;
        
        if (password !== password2) {
            UI.showAlert('Passwords do not match', 'error');
            return;
        }
        
        if (await AUTH.register(username, email, password)) {
            this.setCurrentPage(PAGES.LOGIN);
        }
    }
};

// Start app when DOM is ready
document.addEventListener('DOMContentLoaded', () => APP.init());
