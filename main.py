import logging
import time
from datetime import datetime
import threading
import os
from config import Config
from scanner import Scanner
from trader import Trader
from notifications import NotificationManager
from visualizer import TradingVisualizer
from web_dashboard import WebDashboard

def setup_logging():
    """Setup logging configuration"""
    os.makedirs(Config.DATA_DIR, exist_ok=True)
    logging.basicConfig(
        level=Config.LOG_LEVEL,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(f'{Config.DATA_DIR}/trading.log'),
            logging.StreamHandler()
        ]
    )

class TradingSystem:
    def __init__(self):
        self.scanner = Scanner()
        self.trader = Trader()
        self.notifier = NotificationManager()
        self.visualizer = TradingVisualizer()
        self.dashboard = None
        self.running = False
    
    def start(self, enable_dashboard=True, dashboard_port=8000):
        """Start the trading system with optional web dashboard"""
        logging.info("Starting trading system...")
        
        # Connect to IBKR
        if not self.scanner.connect_ibkr():
            logging.error("Failed to connect scanner to IBKR")
            return
        
        if not self.trader.connect_ibkr():
            logging.error("Failed to connect trader to IBKR")
            return
        
        logging.info("Connected to IBKR successfully")
        
        # Start web dashboard in separate thread
        if enable_dashboard:
            self.dashboard = WebDashboard(self)
            dashboard_thread = threading.Thread(
                target=self.dashboard.run,
                args=("0.0.0.0", dashboard_port),
                daemon=True
            )
            dashboard_thread.start()
            logging.info(f"Web dashboard started at http://localhost:{dashboard_port}")
        
        self.running = True
        
        # Main trading loop
        while self.running:
            try:
                self.trading_cycle()
                time.sleep(60)  # Run every minute
            except KeyboardInterrupt:
                logging.info("Received shutdown signal")
                self.stop()
            except Exception as e:
                logging.error(f"Error in trading cycle: {e}")
                time.sleep(60)
    
    def trading_cycle(self):
        """Main trading cycle"""
        current_time = datetime.now()
        
        # Only trade during market hours (9:30 AM - 4:00 PM ET)
        if not self.is_market_open(current_time):
            return
        
        # Scan for opportunities
        logging.info("Scanning for trading opportunities...")
        candidates = self.scanner.scan_top_gainers()
        filtered_candidates = self.scanner.apply_custom_filters(candidates)
        
        logging.info(f"Found {len(filtered_candidates)} candidates")
        
        # Send scan notification if candidates found
        if filtered_candidates:
            self.notifier.send_scan_notification(filtered_candidates)
        
        # Analyze each candidate
        for stock in filtered_candidates:
            if self.trader.analyze_entry_signal(stock.symbol):
                # Calculate position size
                position_size = self.trader.calculate_position_size(
                    stock.price, 
                    stock.price * (1 - Config.STOP_LOSS_PERCENT)
                )
                
                if position_size > 0:
                    # Place buy order
                    trade_id = self.trader.place_buy_order(
                        stock.symbol, position_size, stock.price
                    )
                    
                    # Send entry notification
                    trade = self.trader.active_trades[trade_id]
                    self.notifier.send_trade_notification(trade, "ENTRY")
                    
                    logging.info(f"Initiated trade {trade_id} for {stock.symbol}")
        
        # Manage existing positions
        for trade_id in list(self.trader.active_trades.keys()):
            self.trader.manage_position(trade_id)
    
    def is_market_open(self, current_time: datetime) -> bool:
        """Check if market is open"""
        # Simplified check - would need proper market calendar
        weekday = current_time.weekday()
        if weekday >= 5:  # Weekend
            return False
        
        market_open = current_time.replace(hour=9, minute=30, second=0)
        market_close = current_time.replace(hour=16, minute=0, second=0)
        
        return market_open <= current_time <= market_close
    
    def stop(self):
        """Stop the trading system"""
        logging.info("Stopping trading system...")
        self.running = False
        
        # Close all positions if needed
        for trade_id in list(self.trader.active_trades.keys()):
            self.trader.exit_position(trade_id, "System Shutdown")
        
        # Disconnect from IBKR
        self.scanner.disconnect()
        self.trader.disconnect()
        
        logging.info("Trading system stopped")

if __name__ == "__main__":
    setup_logging()
    
    # Global trading system instance
    trading_system = TradingSystem()
    
    # Configure notifications (add your tokens/webhooks)
    # trading_system.notifier.telegram_token = "YOUR_TELEGRAM_BOT_TOKEN"
    # trading_system.notifier.telegram_chat_id = "YOUR_TELEGRAM_CHAT_ID"
    # trading_system.notifier.discord_webhook = "YOUR_DISCORD_WEBHOOK_URL"
    # trading_system.notifier.slack_webhook = "YOUR_SLACK_WEBHOOK_URL"
    
    # Start system with web dashboard
    trading_system.start(enable_dashboard=True, dashboard_port=8000)