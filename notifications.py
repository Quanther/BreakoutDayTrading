import requests
import json
from datetime import datetime
import logging
from typing import Optional
from typing import List
from config import Trade, StockData

class NotificationManager:
    def __init__(self):
        # Configure your preferred notification method
        self.slack_webhook = None  # Add your Slack webhook URL
        self.discord_webhook = None  # Add your Discord webhook URL
        self.telegram_token = None  # Add your Telegram bot token
        self.telegram_chat_id = None  # Add your Telegram chat ID
        
    def send_trade_notification(self, trade: Trade, action: str):
        """Send trade notification to phone"""
        if action == "ENTRY":
            message = f"🟢 TRADE ENTRY\n" \
                     f"Symbol: {trade.symbol}\n" \
                     f"Price: ${trade.entry_price:.2f}\n" \
                     f"Quantity: {trade.quantity}\n" \
                     f"Stop Loss: ${trade.stop_loss:.2f}\n" \
                     f"Take Profit: ${trade.take_profit:.2f}\n" \
                     f"Time: {trade.entry_time.strftime('%H:%M:%S')}"
        
        elif action == "EXIT":
            emoji = "🟢" if trade.pnl > 0 else "🔴"
            message = f"{emoji} TRADE EXIT\n" \
                     f"Symbol: {trade.symbol}\n" \
                     f"Entry: ${trade.entry_price:.2f}\n" \
                     f"Exit: ${trade.exit_price:.2f}\n" \
                     f"P&L: ${trade.pnl:.2f}\n" \
                     f"Notes: {trade.notes}\n" \
                     f"Time: {trade.exit_time.strftime('%H:%M:%S')}"
        
        # Send via multiple channels
        self.send_telegram(message)
        self.send_discord(message)
        self.send_slack(message)
    
    def send_scan_notification(self, candidates: List[StockData]):
        """Send scan results notification"""
        if not candidates:
            return
        
        message = f"📊 SCAN RESULTS - {len(candidates)} candidates found:\n\n"
        
        for stock in candidates[:5]:  # Show top 5
            message += f"• {stock.symbol} - ${stock.price:.2f}\n"
        
        if len(candidates) > 5:
            message += f"... and {len(candidates) - 5} more"
        
        message += f"\nTime: {datetime.now().strftime('%H:%M:%S')}"
        
        self.send_telegram(message)
        self.send_discord(message)
        self.send_slack(message)
    
    def send_telegram(self, message: str):
        """Send message via Telegram"""
        if not self.telegram_token or not self.telegram_chat_id:
            return
        
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        payload = {
            'chat_id': self.telegram_chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        try:
            response = requests.post(url, data=payload, timeout=10)
            if response.status_code == 200:
                logging.info("Telegram notification sent successfully")
            else:
                logging.error(f"Telegram notification failed: {response.status_code}")
        except Exception as e:
            logging.error(f"Telegram notification error: {e}")
    
    def send_discord(self, message: str):
        """Send message via Discord webhook"""
        if not self.discord_webhook:
            return
        
        payload = {
            'content': message,
            'username': 'Trading Bot'
        }
        
        try:
            response = requests.post(
                self.discord_webhook,
                data=json.dumps(payload),
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            if response.status_code == 204:
                logging.info("Discord notification sent successfully")
            else:
                logging.error(f"Discord notification failed: {response.status_code}")
        except Exception as e:
            logging.error(f"Discord notification error: {e}")
    
    def send_slack(self, message: str):
        """Send message via Slack webhook"""
        if not self.slack_webhook:
            return
        
        payload = {
            'text': message,
            'username': 'Trading Bot',
            'icon_emoji': ':chart_with_upwards_trend:'
        }
        
        try:
            response = requests.post(
                self.slack_webhook,
                data=json.dumps(payload),
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            if response.status_code == 200:
                logging.info("Slack notification sent successfully")
            else:
                logging.error(f"Slack notification failed: {response.status_code}")
        except Exception as e:
            logging.error(f"Slack notification error: {e}")