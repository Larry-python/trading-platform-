"""
MT5 Login Verification Module

This module provides utilities to check if MT5 login is successful independently,
without interfering with the main trading session.
"""

import os
import time
from dataclasses import dataclass
from typing import Optional

import MetaTrader5 as mt5
from dotenv import load_dotenv


@dataclass
class LoginStatus:
    """Result of MT5 login verification."""
    success: bool
    message: str
    account_info: Optional[dict] = None
    error_details: Optional[str] = None
    timestamp: float = 0.0

    def __str__(self) -> str:
        status_str = "✓ SUCCESS" if self.success else "✗ FAILED"
        output = f"{status_str}: {self.message}\n"
        
        if self.account_info:
            output += "\n--- Account Information ---\n"
            for key, value in self.account_info.items():
                output += f"  {key}: {value}\n"
        
        if self.error_details:
            output += f"\n--- Error Details ---\n{self.error_details}\n"
        
        return output


class MT5LoginChecker:
    """Check MT5 login status independently."""

    def __init__(self, env_file: Optional[str] = None):
        """
        Initialize the login checker.
        
        Args:
            env_file: Path to .env file. If None, uses default from project root.
        """
        if env_file is None:
            # Try to locate .env in project root
            env_file = os.path.join(os.path.dirname(__file__), "..", ".env")
        
        self.env_file = env_file
        self.login = None
        self.password = None
        self.server = None
        self.terminal_path = None
        self._load_credentials()

    def _load_credentials(self) -> None:
        """Load MT5 credentials from environment."""
        if os.path.exists(self.env_file):
            load_dotenv(self.env_file)
        else:
            raise FileNotFoundError(f"Environment file not found: {self.env_file}")

        self.login = os.getenv("MT5_ACCOUNT")
        self.password = os.getenv("MT5_PASSWORD")
        self.server = os.getenv("MT5_SERVER")
        self.terminal_path = os.getenv("PATH")

        if not all([self.login, self.password, self.server]):
            raise ValueError(
                "Missing required MT5 credentials in .env file. "
                "Please ensure MT5_ACCOUNT, MT5_PASSWORD, and MT5_SERVER are set."
            )

    def check_login(self, timeout_secs: float = 10.0) -> LoginStatus:
        """
        Check if MT5 login is successful.
        
        Args:
            timeout_secs: Maximum time to wait for initialization.
        
        Returns:
            LoginStatus object with results.
        """
        timestamp = time.time()
        status = LoginStatus(success=False, message="", timestamp=timestamp)
        
        try:
            # Prepare initialization kwargs
            init_kwargs = {
                "login": int(self.login),
                "password": str(self.password),
                "server": str(self.server),
            }
            
            if self.terminal_path and os.path.exists(self.terminal_path):
                init_kwargs["path"] = self.terminal_path
            
            # Attempt initialization
            init_success = mt5.initialize(**init_kwargs)
            
            if not init_success:
                status.message = f"MT5 initialization failed"
                status.error_details = f"Code: {mt5.last_error()}"
                return status
            
            # Try to get account info to verify login
            account_info = mt5.account_info()
            
            if account_info is None:
                status.message = "Initialization succeeded but account info is None"
                status.error_details = f"Last error: {mt5.last_error()}"
                mt5.shutdown()
                return status
            
            # Verify we got the correct account
            if account_info.login != int(self.login):
                status.message = f"Account mismatch: expected {self.login}, got {account_info.login}"
                mt5.shutdown()
                return status
            
            # Success! Extract account info
            status.success = True
            status.message = f"Login successful for account {account_info.login}"
            status.account_info = {
                "Account": account_info.login,
                "Name": account_info.name,
                "Server": account_info.server,
                "Balance": f"${account_info.balance:,.2f}",
                "Equity": f"${account_info.equity:,.2f}",
                "Margin": f"${account_info.margin:,.2f}",
                "Free Margin": f"${account_info.margin_free:,.2f}",
                "Margin Level": f"{account_info.margin_level:.2f}%",
                "Currency": account_info.currency,
                "Leverage": f"1:{account_info.leverage}",
                "Account Type": self._get_account_type(account_info.trade_mode),
            }
            
        except Exception as e:
            status.message = f"Exception during login check: {str(e)}"
            status.error_details = str(e)
        
        finally:
            # Always cleanup
            try:
                mt5.shutdown()
            except Exception:
                pass
        
        return status

    @staticmethod
    def _get_account_type(trade_mode: int) -> str:
        """Convert trade mode integer to readable string."""
        trade_modes = {
            0: "Demo",
            1: "Real",
            2: "Contest",
        }
        return trade_modes.get(trade_mode, f"Unknown ({trade_mode})")

    def check_login_with_retry(
        self, 
        max_retries: int = 3, 
        retry_delay_secs: float = 2.0
    ) -> LoginStatus:
        """
        Check MT5 login with automatic retries.
        
        Args:
            max_retries: Number of attempts.
            retry_delay_secs: Delay between retries.
        
        Returns:
            LoginStatus object with results.
        """
        for attempt in range(1, max_retries + 1):
            status = self.check_login()
            
            if status.success:
                return status
            
            if attempt < max_retries:
                print(f"Attempt {attempt}/{max_retries} failed. Retrying in {retry_delay_secs}s...")
                time.sleep(retry_delay_secs)
        
        # All retries exhausted
        return status


def check_mt5_login_simple(env_file: Optional[str] = None) -> LoginStatus:
    """
    Convenience function to check MT5 login in one call.
    
    Args:
        env_file: Path to .env file. If None, uses default.
    
    Returns:
        LoginStatus object with results.
    """
    try:
        checker = MT5LoginChecker(env_file=env_file)
        return checker.check_login()
    except Exception as e:
        return LoginStatus(
            success=False,
            message=f"Failed to initialize checker: {str(e)}",
            error_details=str(e),
            timestamp=time.time()
        )


if __name__ == "__main__":
    """
    Run this module directly to check MT5 login status.
    
    Usage:
        python -m bot.mt5_login_checker
        or
        python bot/mt5_login_checker.py
    """
    print("=" * 60)
    print("MT5 LOGIN CHECKER")
    print("=" * 60)
    print()
    
    try:
        checker = MT5LoginChecker()
        
        print("🔍 Checking MT5 login with retry...\n")
        status = checker.check_login_with_retry(max_retries=3, retry_delay_secs=2.0)
        
        print(status)
        
        if status.success:
            print("✓ MT5 login verification PASSED")
            exit(0)
        else:
            print("✗ MT5 login verification FAILED")
            exit(1)
            
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        exit(2)
    except ValueError as e:
        print(f"ERROR: {e}")
        exit(3)
