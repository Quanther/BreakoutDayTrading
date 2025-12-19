import uuid
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from datetime import datetime, timedelta
import threading
import time
from typing import List, Dict, Callable
import logging
import json
import pandas as pd
from ibapi.contract import Contract
from ibapi.order import Order
from config import Config, Trade, OrderType, OrderStatus, CandleData
import os

class Trader(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.positions = {}
        self.orders = {}
        self.active_trades = {}
        self.historical_data = {}
        self.next_order_id = 1
        
    def connect_ibkr(self):
        """Connect to IBKR API"""
        try:
            self.connect(Config.IBKR_HOST, Config.IBKR_PORT, Config.IBKR_CLIENT_ID + 1)
            thread = threading.Thread(target=self.run)
            thread.daemon = True
            thread.start()
            time.sleep(2)
            return self.isConnected()
        except Exception as e:
            logging.error(f"Failed to connect to IBKR: {e}")
            return False
    
    def nextValidId(self, orderId):
        """Receive next valid order ID"""
        self.next_order_id = orderId
    
    def create_stock_contract(self, symbol: str) -> Contract:
        """Create stock contract for IBKR"""
        contract = Contract()
        contract.symbol = symbol
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.currency = "USD"
        return contract
    
    def analyze_entry_signal(self, symbol: str) -> bool:
        """
        Analyze entry criteria based on the strategy:
        - First candle to make new high (apex of bull flag/flat top pattern)
        - Early entry possible near psychological levels or surge in buying
        - Entry offsets risk of bull trap/false breakout
        """
        # Get 5-minute candle data
        candles = self.get_5min_candles(symbol)
        if len(candles) < 20:  # Need enough data
            return False
        
        current_candle = candles[-1]
        previous_candles = candles[-20:-1]  # Last 19 candles
        
        # Check if current candle makes new high
        recent_high = max([c.high for c in previous_candles])
        if current_candle.high <= recent_high:
            return False
        
        # Check for bull flag pattern (consolidation before breakout)
        # This is a simplified check - could be more sophisticated
        consolidation_range = recent_high - min([c.low for c in previous_candles[-10:]])
        if consolidation_range > recent_high * 0.05:  # Too wide range
            return False
        
        # Check volume surge
        avg_volume = sum([c.volume for c in previous_candles]) / len(previous_candles)
        if current_candle.volume < avg_volume * 1.5:  # Need 50% above average
            return False
        
        return True
    
    def calculate_position_size(self, price: float, stop_loss: float) -> int:
        """Calculate position size based on risk management"""
        account_value = 100000  # Would get from IBKR account
        risk_amount = account_value * Config.RISK_PER_TRADE
        
        risk_per_share = abs(price - stop_loss)
        if risk_per_share == 0:
            return 0
        
        position_size = int(risk_amount / risk_per_share)
        return min(position_size, Config.MAX_POSITION_SIZE)
    
    def place_buy_order(self, symbol: str, quantity: int, price: float) -> str:
        """Place buy order with stop loss and take profit"""
        contract = self.create_stock_contract(symbol)
        
        # Main buy order
        order = Order()
        order.action = "BUY"
        order.totalQuantity = quantity
        order.orderType = "MKT"  # Market order for quick entry
        
        trade_id = str(uuid.uuid4())
        order_id = self.next_order_id
        self.next_order_id += 1
        
        # Calculate stop loss and take profit
        stop_loss = price * (1 - Config.STOP_LOSS_PERCENT)
        take_profit = price * (1 + Config.TAKE_PROFIT_PERCENT)
        
        # Create trade record
        trade = Trade(
            id=trade_id,
            symbol=symbol,
            order_type=OrderType.BUY,
            quantity=quantity,
            entry_price=price,
            entry_time=datetime.now(),
            stop_loss=stop_loss,
            take_profit=take_profit
        )
        
        self.active_trades[trade_id] = trade
        self.placeOrder(order_id, contract, order)
        
        # Place stop loss order
        self.place_stop_loss_order(symbol, quantity, stop_loss)
        
        logging.info(f"Placed buy order for {quantity} shares of {symbol} at ${price}")
        return trade_id
    
    def place_stop_loss_order(self, symbol: str, quantity: int, stop_price: float):
        """Place stop loss order"""
        contract = self.create_stock_contract(symbol)
        
        order = Order()
        order.action = "SELL"
        order.totalQuantity = quantity
        order.orderType = "STP"
        order.auxPrice = stop_price
        
        order_id = self.next_order_id
        self.next_order_id += 1
        
        self.placeOrder(order_id, contract, order)
    
    def manage_position(self, trade_id: str):
        """
        Manage position based on strategy rules:
        - Watch price immediately after entry, timing may be off if moves down
        - Hold starter position with stop at low of pattern
        - Consider adding near support if trade goes red
        - Target high of day, risk of double top increases if larger pullback
        """
        if trade_id not in self.active_trades:
            return
        
        trade = self.active_trades[trade_id]
        current_price = self.get_current_price(trade.symbol)
        
        # Check if stop loss hit
        if current_price <= trade.stop_loss:
            self.exit_position(trade_id, "Stop Loss Hit")
            return
        
        # Check if take profit hit
        if current_price >= trade.take_profit:
            self.exit_position(trade_id, "Take Profit Hit")
            return
        
        # Trail stop loss if profitable
        if current_price > trade.entry_price * 1.02:  # 2% profit
            new_stop = current_price * 0.95  # Trail by 5%
            if new_stop > trade.stop_loss:
                trade.stop_loss = new_stop
                logging.info(f"Trailing stop for {trade.symbol} to ${new_stop}")
    
    def exit_position(self, trade_id: str, reason: str):
        """Exit position and record trade data"""
        if trade_id not in self.active_trades:
            return
        
        trade = self.active_trades[trade_id]
        current_price = self.get_current_price(trade.symbol)
        
        # Place sell order
        contract = self.create_stock_contract(trade.symbol)
        order = Order()
        order.action = "SELL"
        order.totalQuantity = trade.quantity
        order.orderType = "MKT"
        
        order_id = self.next_order_id
        self.next_order_id += 1
        
        self.placeOrder(order_id, contract, order)
        
        # Update trade record
        trade.exit_price = current_price
        trade.exit_time = datetime.now()
        trade.pnl = (current_price - trade.entry_price) * trade.quantity
        trade.status = OrderStatus.FILLED
        trade.notes = reason
        
        # Save 5-minute candle data for backtracking
        self.save_trade_data(trade)
        
        # Send exit notification
        from main import trading_system  # Import the global instance
        if hasattr(trading_system, 'notifier'):
            trading_system.notifier.send_trade_notification(trade, "EXIT")
        
        # Move to historical trades
        del self.active_trades[trade_id]
        
        logging.info(f"Exited {trade.symbol}: {reason}, PnL: ${trade.pnl:.2f}")
    
    def get_5min_candles(self, symbol: str, days: int = 1) -> List[CandleData]:
        """Get 5-minute candle data"""
        contract = self.create_stock_contract(symbol)
        
        # Request historical data
        req_id = len(self.historical_data) + 1
        end_time = datetime.now().strftime("%Y%m%d %H:%M:%S")
        
        self.reqHistoricalData(
            req_id, contract, end_time,
            f"{days} D", "5 mins", "TRADES", 1, 1, False, []
        )
        
        # Wait for data (simplified - in production use proper callback handling)
        time.sleep(2)
        
        return self.historical_data.get(req_id, [])
    
    def historicalData(self, reqId, bar):
        """Receive historical data"""
        if reqId not in self.historical_data:
            self.historical_data[reqId] = []
        
        candle = CandleData(
            symbol="",  # Would need to track symbol by reqId
            timestamp=datetime.strptime(bar.date, "%Y%m%d %H:%M:%S"),
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume
        )
        
        self.historical_data[reqId].append(candle)
    
    def get_current_price(self, symbol: str) -> float:
        """Get current market price"""
        # In a real implementation, this would use real-time market data
        # Placeholder for now
        return 10.0
    
    def save_trade_data(self, trade: Trade):
        """Save trade data and 5-minute candles to file"""
        # Create data directory if it doesn't exist
        os.makedirs(Config.DATA_DIR, exist_ok=True)
        
        # Save trade summary
        trade_file = f"{Config.DATA_DIR}/trades.json"
        trade_data = {
            'id': trade.id,
            'symbol': trade.symbol,
            'entry_price': trade.entry_price,
            'exit_price': trade.exit_price,
            'entry_time': trade.entry_time.isoformat(),
            'exit_time': trade.exit_time.isoformat() if trade.exit_time else None,
            'quantity': trade.quantity,
            'pnl': trade.pnl,
            'notes': trade.notes
        }
        
        # Append to trades file
        trades = []
        if os.path.exists(trade_file):
            with open(trade_file, 'r') as f:
                trades = json.load(f)
        
        trades.append(trade_data)
        
        with open(trade_file, 'w') as f:
            json.dump(trades, f, indent=2)
        
        # Save 5-minute candle data for this trade
        candles = self.get_5min_candles(trade.symbol)
        candle_file = f"{Config.DATA_DIR}/{trade.symbol}_{trade.id}_candles.json"
        
        candle_data = []
        for candle in candles:
            candle_data.append({
                'timestamp': candle.timestamp.isoformat(),
                'open': candle.open,
                'high': candle.high,
                'low': candle.low,
                'close': candle.close,
                'volume': candle.volume
            })
        
        with open(candle_file, 'w') as f:
            json.dump(candle_data, f, indent=2)
        
        logging.info(f"Saved trade data for {trade.symbol}")