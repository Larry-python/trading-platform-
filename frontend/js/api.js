// API Service
const API = {
    async request(method, endpoint, data = null) {
        const token = AUTH.getToken();
        const headers = {
            'Content-Type': 'application/json'
        };
        
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }
        
        const options = {
            method,
            headers,
            timeout: CONFIG.API_TIMEOUT
        };
        
        if (data) {
            options.body = JSON.stringify(data);
        }
        
        try {
            const response = await fetch(`${CONFIG.API_BASE}${endpoint}`, options);
            
            if (response.status === 401) {
                AUTH.logout();
                return null;
            }
            
            const result = await response.json();
            
            if (!response.ok) {
                throw new Error(result.error || result.detail || 'API Error');
            }
            
            return result;
        } catch (error) {
            console.error('API Error:', error);
            throw error;
        }
    },
    
    get(endpoint) {
        return this.request('GET', endpoint);
    },
    
    post(endpoint, data) {
        return this.request('POST', endpoint, data);
    },
    
    // Auth endpoints
    async login(username, password) {
        return this.post('/users/login/', { username, password });
    },
    
    async register(username, email, password) {
        return this.post('/users/register/', { username, email, password });
    },
    
    async getCurrentUser() {
        return this.get('/users/me/');
    },
    
    // Trading endpoints
    async detectSignal(symbol, candles) {
        return this.post('/detect-signal/', { symbol, candles });
    },
    
    async executeTrade(symbol, direction, entry, stop_loss, take_profit) {
        return this.post('/execute-trade/', { 
            symbol, direction, entry, stop_loss, take_profit 
        });
    },
    
    async selectStrategy(strategy) {
        return this.post('/trading/strategies/select/', { strategy });
    },
    
    async getStrategies() {
        return this.get('/trading/strategies/available/');
    },
    
    async getCurrentStrategy() {
        return this.get('/trading/strategies/current/');
    },
    
    async getTrades() {
        return this.get('/trading/trades/');
    },
    
    async getStatistics() {
        return this.get('/trading/trades/statistics/');
    },
    
    async getBrokerStatus() {
        return this.get('/broker-status/');
    }
};
