import pytest
import pandas as pd
import numpy as np
import os
import sys
from unittest.mock import patch, MagicMock

# ensure workspace root is on the module search path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import trading
from scanner import get_entry_df, spread_ok, volatility_ok
from signal_engine import detect_signal
from trade_executor import place_order

class TestIntegration:
    """Integration tests that test multiple components together."""

    @patch('trading.mt5')
    def test_full_signal_detection_flow(self, mock_mt5):
        """Test the complete signal detection flow with mocked MT5."""
        # Setup mock MT5
        mock_mt5.symbol_info.return_value = MagicMock(
            point=0.0001, digits=5, visible=True, trade_stops_level=0
        )
        mock_mt5.symbol_info_tick.return_value = MagicMock(bid=1.23, ask=1.24)
        mock_mt5.symbol_select.return_value = True
        mock_mt5.copy_rates_from_pos.return_value = self._create_mock_rates(200)
        mock_mt5.last_error.return_value = 0

        # Mock configurations
        with patch.multiple('trading',
                          BACKTEST_MODE=True,
                          ENABLE_FIB_PULLBACK_ENGINE=True,
                          ENTRY_TF={'M5': 5}):
            # Test get_entry_df
            tf_name, df = get_entry_df('EURUSD', bars=100)
            assert tf_name is not None
            assert df is not None
            assert len(df) > 0

            # Test filters
            assert spread_ok('EURUSD') == True

            # Create test dataframe
            rng = pd.date_range('2026-01-01', periods=100, freq='min')
            test_df = pd.DataFrame({
                'open': np.linspace(1.0, 1.1, 100),
                'high': np.linspace(1.0, 1.15, 100),
                'low': np.linspace(0.95, 1.05, 100),
                'close': np.linspace(1.0, 1.1, 100)
            }, index=rng)

            assert volatility_ok('EURUSD', test_df) == True

    def _create_mock_rates(self, count):
        """Create mock rates array for MT5 testing."""
        data = np.zeros(count, dtype=[
            ('time', 'i8'), ('open', 'f8'), ('high', 'f8'),
            ('low', 'f8'), ('close', 'f8')
        ])
        now = pd.Timestamp('2026-01-01T00:00:00').timestamp()
        for i in range(count):
            data['time'][i] = int(now + i * 300)  # 5 min intervals
            data['open'][i] = 1.0 + 0.001 * i
            data['high'][i] = 1.0 + 0.002 * i
            data['low'][i] = 1.0 + 0.0005 * i
            data['close'][i] = 1.0 + 0.0012 * i
        return data

    @patch('requests.get')
    def test_network_error_handling(self, mock_get):
        """Test that network errors are handled gracefully."""
        from scanner import get_session_token, high_impact_news_soon

        # Test session token with network error
        mock_get.side_effect = Exception("Network error")
        token = get_session_token('test@example.com', 'password')
        assert token is None

        # Test news check with network error
        news_result = high_impact_news_soon('EURUSD')
        assert news_result == False

    @patch('trading.mt5')
    def test_mt5_disconnection_handling(self, mock_mt5):
        """Test handling of MT5 disconnections."""
        from scanner import resolve_mt5_symbol, spread_ok

        # Test symbol resolution with MT5 error
        mock_mt5.symbol_info.side_effect = Exception("MT5 disconnected")
        result = resolve_mt5_symbol('EURUSD')
        assert result is None

        # Test spread check with MT5 error
        mock_mt5.symbol_info_tick.side_effect = Exception("MT5 disconnected")
        result = spread_ok('EURUSD')
        assert result == False

    @patch('trading.mt5')
    def test_order_execution_with_validation(self, mock_mt5):
        """Test order execution with proper validation."""
        # Setup mock
        mock_mt5.symbol_info.return_value = MagicMock(
            point=0.0001, digits=5, visible=True, trade_stops_level=0
        )
        mock_mt5.symbol_info_tick.return_value = MagicMock(bid=1.23, ask=1.24)
        mock_mt5.order_send.return_value = MagicMock(retcode=10009)  # TRADE_RETCODE_DONE

        # Test order placement
        result = place_order('EURUSD', 'buy', 0.01, 1.24, 1.22, 1.26)
        assert result is not None

    def test_data_validation(self):
        """Test data validation functions."""
        from scanner import _ensure_df

        # Test with None
        assert _ensure_df(None) is None

        # Test with DataFrame
        df = pd.DataFrame({'a': [1, 2, 3]})
        assert _ensure_df(df) is df

        # Test with dict
        df_dict = {'M5': df}
        result = _ensure_df(df_dict, 'M5')
        assert result is df

    def test_error_recovery(self):
        """Test error recovery mechanisms."""
        from scanner import _base_symbol, symbol_matches_list

        # Test symbol parsing
        assert _base_symbol('EURUSD.m') == 'EURUSD'
        assert _base_symbol('XAUUSD.i') == 'XAUUSD'

        # Test symbol matching
        symbols_list = ['EURUSD', 'GBPUSD']
        assert symbol_matches_list('EURUSD', symbols_list) == True
        assert symbol_matches_list('AUDUSD', symbols_list) == False

if __name__ == "__main__":
    pytest.main([__file__])