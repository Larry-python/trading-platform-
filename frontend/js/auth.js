// Authentication Service
const AUTH = {
    getToken() {
        return localStorage.getItem('token');
    },
    
    getRefreshToken() {
        return localStorage.getItem('refresh');
    },
    
    setToken(access, refresh) {
        localStorage.setItem('token', access);
        if (refresh) {
            localStorage.setItem('refresh', refresh);
        }
    },
    
    isAuthenticated() {
        return !!this.getToken();
    },
    
    async login(username, password) {
        try {
            const result = await API.login(username, password);
            if (result && result.access) {
                this.setToken(result.access, result.refresh);
                return true;
            }
            return false;
        } catch (error) {
            UI.showAlert('Login failed: ' + error.message, 'error');
            return false;
        }
    },
    
    async register(username, email, password) {
        try {
            const result = await API.register(username, email, password);
            if (result && result.id) {
                UI.showAlert('Account created! Please login.', 'success');
                return true;
            }
            return false;
        } catch (error) {
            UI.showAlert('Registration failed: ' + error.message, 'error');
            return false;
        }
    },
    
    logout() {
        localStorage.removeItem('token');
        localStorage.removeItem('refresh');
        APP.setCurrentPage(PAGES.LOGIN);
    },
    
    async checkAuth() {
        if (!this.isAuthenticated()) {
            return false;
        }
        
        try {
            const user = await API.getCurrentUser();
            return !!user;
        } catch (error) {
            this.logout();
            return false;
        }
    }
};
