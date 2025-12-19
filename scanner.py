import pandas as pd
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.scanner import ScannerSubscription
from ibapi.common import TickerId, BarData
import threading
import time
from typing import List, Dict, Callable
import logging
from datetime import datetime, timedelta
import json
import xml.etree.ElementTree as ET
from config import Config, StockData, HistoricalData

class Scanner(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.scanner_data = []
        self.news_data = {}
        self.market_data = {}
        self.fundamental_data = {}
        self.historical_bars = {}
        self.price_history = {}  # Track price changes over time
        self.volume_history = {}  # Track volume over time
        self.level2_data = {}
        self.time_and_sales = {}
        self.is_scanning = False
        self.connection_ready = False
        self.data_requests = {}
        self.req_id_counter = 10000
        self.symbol_to_req_id = {}
        self.req_id_to_symbol = {}
        self.triggered_stocks = set()  # Track stocks that triggered scanner
        self.scanner_metadata = {}  # Store additional scanner data
        
    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=""):
        if errorCode == 502:
            logging.error("⚠️ TWS/IB Gateway Connection Failed!")
        elif errorCode == 200:
            logging.warning(f"No security definition for request {reqId}")
        elif errorCode not in [2104, 2106, 2158]:  # Ignore market data farm messages
            logging.error(f"Error {errorCode}: {errorString}")
    
    def nextValidId(self, orderId):
        logging.info(f"Connection ready! Next order ID: {orderId}")
        self.connection_ready = True
        self.req_id_counter = orderId

    def connect_ibkr(self):
        try:
            logging.info(f"Connecting to IBKR at {Config.IBKR_HOST}:{Config.IBKR_PORT}")
            self.connect(Config.IBKR_HOST, Config.IBKR_PORT, Config.IBKR_CLIENT_ID)
            thread = threading.Thread(target=self.run)
            thread.daemon = True
            thread.start()
            
            max_wait = 10
            wait_time = 0
            while not self.connection_ready and wait_time < max_wait:
                time.sleep(1)
                wait_time += 1
            
            if self.connection_ready:
                logging.info("✅ Connected to IBKR successfully!")
                return True
            else:
                logging.error("⚠️ Connection timeout")
                return False
                
        except Exception as e:
            logging.error(f"Failed to connect to IBKR: {e}")
            return False
    
    def get_next_req_id(self):
        self.req_id_counter += 1
        return self.req_id_counter
    
    def tickPrice(self, reqId: TickerId, tickType, price: float, attrib):
        if reqId not in self.market_data:
            self.market_data[reqId] = {}
            
        if tickType == 1:  # Bid
            self.market_data[reqId]['bid'] = price
        elif tickType == 2:  # Ask
            self.market_data[reqId]['ask'] = price
        elif tickType == 4:  # Last
            self.market_data[reqId]['last_price'] = price
            self.update_price_history(reqId, price)
        elif tickType == 6:  # High
            self.market_data[reqId]['high'] = price
        elif tickType == 7:  # Low
            self.market_data[reqId]['low'] = price
        elif tickType == 9:  # Close
            self.market_data[reqId]['prev_close'] = price
    
    def tickSize(self, reqId: TickerId, tickType, size: int):
        if reqId not in self.market_data:
            self.market_data[reqId] = {}
            
        if tickType == 0:  # Bid size
            self.market_data[reqId]['bid_size'] = size
        elif tickType == 3:  # Ask size
            self.market_data[reqId]['ask_size'] = size
        elif tickType == 5:  # Last size
            self.market_data[reqId]['last_size'] = size
        elif tickType == 8:  # Volume
            self.market_data[reqId]['volume'] = size
            self.update_volume_history(reqId, size)
    
    def tickGeneric(self, reqId: TickerId, tickType, value: float):
        if reqId not in self.market_data:
            self.market_data[reqId] = {}
            
        if tickType == 21:  # Average volume
            self.market_data[reqId]['avg_volume'] = value
    
    def fundamentalData(self, reqId: TickerId, data: str):
        self.fundamental_data[reqId] = data
    
    def historicalData(self, reqId: TickerId, bar: BarData):
        """Receive historical bar data"""
        if reqId not in self.historical_bars:
            self.historical_bars[reqId] = []
        
        bar_dict = {
            'date': bar.date,
            'open': bar.open,
            'high': bar.high,
            'low': bar.low,
            'close': bar.close,
            'volume': bar.volume
        }
        self.historical_bars[reqId].append(bar_dict)
    
    def historicalDataEnd(self, reqId: int, start: str, end: str):
        """Historical data request completed"""
        symbol = self.req_id_to_symbol.get(reqId, "Unknown")
        bars = len(self.historical_bars.get(reqId, []))
        logging.info(f"Historical data complete for {symbol}: {bars} bars")
    
    def updateMktDepth(self, reqId: TickerId, position: int, operation: int,
                       side: int, price: float, size: int):
        """Level 2 market depth data"""
        if reqId not in self.level2_data:
            self.level2_data[reqId] = {'bids': {}, 'asks': {}}
        
        book = 'bids' if side == 1 else 'asks'
        
        if operation == 0:  # Insert
            self.level2_data[reqId][book][position] = {'price': price, 'size': size}
        elif operation == 1:  # Update
            self.level2_data[reqId][book][position] = {'price': price, 'size': size}
        elif operation == 2:  # Delete
            if position in self.level2_data[reqId][book]:
                del self.level2_data[reqId][book][position]
    
    def tickByTickAllLast(self, reqId: int, tickType: int, time: int, price: float,
                          size: int, tickAttribLast, exchange: str, specialConditions: str):
        """Time and Sales data"""
        if reqId not in self.time_and_sales:
            self.time_and_sales[reqId] = []
        
        # Handle IBKR timestamp format safely
        try:
            if time > 10**10:  # Timestamp in milliseconds
                time_obj = datetime.fromtimestamp(time / 1000)
            else:
                time_obj = datetime.fromtimestamp(time)
            time_str = time_obj.isoformat()
        except (OSError, ValueError, OverflowError):
            time_str = datetime.now().isoformat()
        
        self.time_and_sales[reqId].append({
            'time': time_str,
            'price': price,
            'size': size,
            'exchange': exchange
        })
        
        # Keep only last 1000 trades
        if len(self.time_and_sales[reqId]) > 1000:
            self.time_and_sales[reqId] = self.time_and_sales[reqId][-1000:]
    
    def tickNews(self, tickerId: int, timeStamp: int, providerCode: str,
                 articleId: str, headline: str, extraData: str):
        """News headlines"""
        symbol = self.req_id_to_symbol.get(tickerId)
        if symbol:
            if symbol not in self.news_data:
                self.news_data[symbol] = []
            
            # Handle IBKR timestamp format (sometimes in milliseconds or invalid)
            try:
                # IBKR may send timestamp in seconds or milliseconds
                if timeStamp > 10**10:  # If timestamp is in milliseconds
                    time_obj = datetime.fromtimestamp(timeStamp / 1000)
                else:
                    time_obj = datetime.fromtimestamp(timeStamp)
                time_str = time_obj.isoformat()
            except (OSError, ValueError, OverflowError) as e:
                # If timestamp is invalid, use current time
                logging.warning(f"Invalid timestamp {timeStamp} for {symbol}: {e}")
                time_str = datetime.now().isoformat()
            
            self.news_data[symbol].append({
                'time': time_str,
                'provider': providerCode,
                'headline': headline,
                'article_id': articleId
            })
    
    def update_price_history(self, reqId: int, price: float):
        """Track price for short-term change calculations"""
        if reqId not in self.price_history:
            self.price_history[reqId] = []
        
        self.price_history[reqId].append({
            'time': datetime.now(),
            'price': price
        })
        
        # Keep only last 10 minutes
        cutoff = datetime.now() - timedelta(minutes=10)
        self.price_history[reqId] = [
            p for p in self.price_history[reqId] if p['time'] > cutoff
        ]
    
    def update_volume_history(self, reqId: int, volume: int):
        """Track volume for short-term volume calculations"""
        if reqId not in self.volume_history:
            self.volume_history[reqId] = []
        
        self.volume_history[reqId].append({
            'time': datetime.now(),
            'volume': volume
        })
        
        # Keep only last 10 minutes
        cutoff = datetime.now() - timedelta(minutes=10)
        self.volume_history[reqId] = [
            v for v in self.volume_history[reqId] if v['time'] > cutoff
        ]
    
    def get_timeframe_change(self, reqId: int, minutes: int) -> float:
        """Calculate percentage change over specified timeframe"""
        if reqId not in self.price_history or len(self.price_history[reqId]) < 2:
            return 0.0
        
        prices = self.price_history[reqId]
        cutoff = datetime.now() - timedelta(minutes=minutes)
        
        old_prices = [p for p in prices if p['time'] <= cutoff]
        if not old_prices:
            return 0.0
        
        old_price = old_prices[-1]['price']
        current_price = prices[-1]['price']
        
        if old_price > 0:
            return ((current_price - old_price) / old_price) * 100
        return 0.0
    
    def get_timeframe_volume(self, reqId: int, minutes: int) -> int:
        """Calculate volume over specified timeframe"""
        if reqId not in self.volume_history or len(self.volume_history[reqId]) < 2:
            return 0
        
        volumes = self.volume_history[reqId]
        cutoff = datetime.now() - timedelta(minutes=minutes)
        
        # Get volumes before and after cutoff
        old_volumes = [v for v in volumes if v['time'] <= cutoff]
        
        if not old_volumes or not volumes:
            return 0
        
        old_volume = old_volumes[-1]['volume']
        current_volume = volumes[-1]['volume']
        
        # Return the difference (volume added in timeframe)
        return max(0, current_volume - old_volume)
    
    def get_contract_details(self, symbol: str) -> Contract:
        contract = Contract()
        contract.symbol = symbol
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.currency = "USD"
        contract.primaryExchange = "NASDAQ"  # Try NASDAQ first, then NYSE
        return contract
    
    def request_market_data(self, contract: Contract, streaming: bool = False) -> int:
        """Request real-time market data"""
        req_id = self.get_next_req_id()
        self.data_requests[req_id] = contract.symbol
        self.symbol_to_req_id[contract.symbol] = req_id
        self.req_id_to_symbol[req_id] = contract.symbol
        
        # Request market data with generic tick types
        self.reqMktData(req_id, contract, "233,236,258", streaming, False, [])
        
        # Request fundamental data (async)
        self.reqFundamentalData(req_id, contract, "ReportSnapshot", [])
        
        # Request news headlines
        self.reqMktData(req_id, contract, "mdoff,292", False, False, [])
        
        return req_id
    
    def request_historical_data(self, symbol: str, req_id: int, duration: str = "20 M"):
        """Request historical bar data"""
        contract = self.get_contract_details(symbol)
        end_time = datetime.now().strftime("%Y%m%d %H:%M:%S")
        
        self.reqHistoricalData(
            req_id, contract, end_time,
            duration, Config.BAR_SIZE, "TRADES", 1, 1, False, []
        )
    
    def request_level2_data(self, symbol: str, req_id: int):
        """Request Level 2 market depth"""
        contract = self.get_contract_details(symbol)
        self.reqMktDepth(req_id, contract, 10, False, [])
    
    def request_time_and_sales(self, symbol: str, req_id: int):
        """Request time and sales (tick-by-tick)"""
        contract = self.get_contract_details(symbol)
        self.reqTickByTickData(req_id, contract, "AllLast", 0, True)
    
    def extract_fundamental_data(self, xml_data: str) -> Dict:
        """Extract fundamental metrics from XML"""
        metrics = {
            'float_shares': 0,
            'shares_outstanding': 0,
            'market_cap': 0.0
        }
        
        try:
            root = ET.fromstring(xml_data)
            
            # Extract float shares
            float_elem = root.find(".//PublicFloatShares")
            if float_elem is not None and float_elem.text:
                metrics['float_shares'] = int(float(float_elem.text))
            
            # Extract shares outstanding
            shares_elem = root.find(".//SharesOutstanding")
            if shares_elem is not None and shares_elem.text:
                metrics['shares_outstanding'] = int(float(shares_elem.text))
            
            # Extract market cap
            mcap_elem = root.find(".//MarketCap")
            if mcap_elem is not None and mcap_elem.text:
                metrics['market_cap'] = float(mcap_elem.text)
                
        except Exception as e:
            logging.debug(f"Error parsing fundamental data: {e}")
        
        return metrics
    
    def scan_top_gainers(self) -> List[StockData]:
        """Scan for top gainers using IBKR scanner"""
        scanner_sub = ScannerSubscription()
        scanner_sub.instrument = "STK"
        scanner_sub.locationCode = "STK.US"
        scanner_sub.scanCode = "TOP_PERC_GAIN"
        
        # Use IBKR's built-in filters for better performance
        scanner_sub.abovePrice = Config.MIN_PRICE
        scanner_sub.belowPrice = Config.MAX_PRICE
        scanner_sub.aboveVolume = Config.MIN_VOLUME
        scanner_sub.numberOfRows = 100
        
        self.scanner_data = []
        self.is_scanning = True
        self.reqScannerSubscription(9001, scanner_sub, [], [])
        
        # Wait for scanner results
        timeout = 30
        while self.is_scanning and timeout > 0:
            time.sleep(1)
            timeout -= 1
        
        # Get market data for each symbol
        logging.info(f"Getting market data for {len(self.scanner_data)} symbols...")
        req_ids = []
        
        for stock_data in self.scanner_data:
            contract = self.get_contract_details(stock_data.symbol)
            req_id = self.request_market_data(contract, streaming=False)
            req_ids.append(req_id)
            time.sleep(0.05)  # Small delay to avoid overwhelming API
        
        # Wait for market data
        time.sleep(5)  # Give time for data to arrive
        
        # Update with real market data
        updated_stocks = []
        for stock_data, req_id in zip(self.scanner_data, req_ids):
            market_data = self.market_data.get(req_id, {})
            fundamental_data = self.fundamental_data.get(req_id, "")
            
            current_price = market_data.get('last_price', 0.0)
            prev_close = market_data.get('prev_close', 0.0)
            volume = market_data.get('volume', 0)
            avg_volume = market_data.get('avg_volume', 0)
            
            if current_price <= 0 or prev_close <= 0:
                continue
            
            pct_change = ((current_price - prev_close) / prev_close) * 100
            
            # Skip if doesn't meet minimum % change
            if pct_change < Config.GAINER_MIN_PCT_CHANGE:
                continue
            
            fundamentals = self.extract_fundamental_data(fundamental_data)
            
            # Check for recent news
            has_news = stock_data.symbol in self.news_data and len(self.news_data[stock_data.symbol]) > 0
            news_headline = ""
            if has_news:
                news_headline = self.news_data[stock_data.symbol][0]['headline']
            
            updated_stock = StockData(
                symbol=stock_data.symbol,
                price=current_price,
                volume=volume,
                avg_volume=int(avg_volume) if avg_volume else 0,
                market_cap=fundamentals.get('market_cap', 0.0),
                shares_outstanding=fundamentals.get('shares_outstanding', 0),
                float_shares=fundamentals.get('float_shares', 0),
                percentage_change=pct_change,
                high=market_data.get('high', 0.0),
                low=market_data.get('low', 0.0),
                bid=market_data.get('bid', 0.0),
                ask=market_data.get('ask', 0.0),
                has_news=has_news,
                news_headline=news_headline,
                timestamp=datetime.now().isoformat()
            )
            
            updated_stocks.append(updated_stock)
            self.cancelMktData(req_id)
        
        return updated_stocks
    
    def scannerData(self, reqId, rank, contractDetails, distance, benchmark, projection, legsStr):
        """
        Handle scanner data from IBKR
        
        Available data from scanner:
        - rank: Position in scanner results
        - contractDetails: Full contract details
        - distance: Distance measure (often price-related)
        - benchmark: Benchmark comparison value
        - projection: Projected value
        - legsStr: Combo legs string (for complex instruments)
        """
        contract = contractDetails.contract
        
        # Extract all available data from scanner
        stock_data = StockData(
            symbol=contract.symbol,
            price=distance if distance else 0.0,  # Distance often contains current price
            volume=0,  # Will be updated with real market data
            avg_volume=0,
            market_cap=0.0,
            shares_outstanding=0
        )
        
        # Store additional scanner metadata
        scanner_info = {
            'rank': rank,
            'symbol': contract.symbol,
            'exchange': contract.exchange,
            'primary_exchange': contract.primaryExchange,
            'currency': contract.currency,
            'security_type': contract.secType,
            'distance': distance,  # Often current price or price-related metric
            'benchmark': benchmark,  # Often previous close or benchmark price
            'projection': projection,  # Projected or calculated value
            'contract_id': contract.conId,
            'legs_str': legsStr
        }
        
        # Calculate initial percentage change if we have both distance and benchmark
        if distance and benchmark and benchmark > 0:
            initial_pct_change = ((distance - benchmark) / benchmark) * 100
            stock_data.percentage_change = initial_pct_change
            scanner_info['initial_pct_change'] = initial_pct_change
        
        # Store the scanner info for later reference
        if not hasattr(self, 'scanner_metadata'):
            self.scanner_metadata = {}
        self.scanner_metadata[contract.symbol] = scanner_info
        
        self.scanner_data.append(stock_data)
    
    def scannerDataEnd(self, reqId):
        logging.info(f"Scanner found {len(self.scanner_data)} initial candidates")
        self.is_scanning = False
        self.cancelScannerSubscription(reqId)
    
    def start_momentum_scanner(self, stocks: List[StockData], callback: Callable):
        """Start continuous 5-minute momentum scanner"""
        # Subscribe to streaming data for all stocks
        for stock in stocks:
            contract = self.get_contract_details(stock.symbol)
            req_id = self.request_market_data(contract, streaming=True)
            
            # Initialize price history
            if req_id in self.market_data and 'last_price' in self.market_data[req_id]:
                self.update_price_history(req_id, self.market_data[req_id]['last_price'])
        
        # Start monitoring thread
        def monitor_loop():
            while True:
                time.sleep(Config.SCANNER_CHECK_INTERVAL)
                self.check_momentum_triggers(stocks, callback)
        
        thread = threading.Thread(target=monitor_loop, daemon=True)
        thread.start()
    
    def check_momentum_triggers(self, stocks: List[StockData], callback: Callable):
        """Check for momentum triggers across multiple timeframes"""
        for stock in stocks:
            req_id = self.symbol_to_req_id.get(stock.symbol)
            if not req_id:
                continue
            
            # Get changes across different timeframes
            one_min_change = self.get_timeframe_change(req_id, 1)
            three_min_change = self.get_timeframe_change(req_id, 3)
            five_min_change = self.get_timeframe_change(req_id, 5)
            
            # Get volumes across different timeframes
            one_min_volume = self.get_timeframe_volume(req_id, 1)
            three_min_volume = self.get_timeframe_volume(req_id, 3)
            five_min_volume = self.get_timeframe_volume(req_id, 5)
            
            # Check if meets scanner criteria (5% in 5 minutes)
            if (five_min_change >= Config.SCANNER_FIVE_MIN_PCT_CHANGE and
                stock.symbol not in self.triggered_stocks):
                
                self.triggered_stocks.add(stock.symbol)
                
                # Update stock data with all timeframe info
                market_data = self.market_data.get(req_id, {})
                
                stock.price = market_data.get('last_price', stock.price)
                stock.volume = market_data.get('volume', stock.volume)
                stock.bid = market_data.get('bid', stock.bid)
                stock.ask = market_data.get('ask', stock.ask)
                stock.high = market_data.get('high', stock.high)
                stock.low = market_data.get('low', stock.low)
                
                # Update all timeframe changes
                stock.one_min_change = one_min_change
                stock.three_min_change = three_min_change
                stock.five_min_change = five_min_change
                
                # Update all timeframe volumes
                stock.one_min_volume = one_min_volume
                stock.three_min_volume = three_min_volume
                stock.five_min_volume = five_min_volume
                
                stock.timestamp = datetime.now().isoformat()
                
                # Trigger historical data collection
                self.collect_historical_data(stock)
                
                # Call callback with triggered stock
                callback(stock)
    
    def collect_historical_data(self, stock: StockData):
        """Collect historical data for ML training"""
        try:
            base_req_id = self.get_next_req_id()
            symbol = stock.symbol
            
            # Request historical bars (10 min before + 10 min after)
            hist_req_id = base_req_id
            self.req_id_to_symbol[hist_req_id] = symbol
            self.request_historical_data(symbol, hist_req_id, "20 M")
            
            # Request Level 2 data
            l2_req_id = base_req_id + 1
            self.req_id_to_symbol[l2_req_id] = symbol
            self.request_level2_data(symbol, l2_req_id)
            
            # Request Time and Sales
            ts_req_id = base_req_id + 2
            self.req_id_to_symbol[ts_req_id] = symbol
            self.request_time_and_sales(symbol, ts_req_id)
            
            # Wait for data collection
            time.sleep(2)
            
            # Save data after 10 minutes
            def save_after_delay():
                time.sleep(600)  # 10 minutes
                self.save_historical_data(stock, hist_req_id, l2_req_id, ts_req_id)
            
            thread = threading.Thread(target=save_after_delay, daemon=True)
            thread.start()
            
        except Exception as e:
            logging.error(f"Error collecting historical data for {stock.symbol}: {e}")
    
    def save_historical_data(self, stock: StockData, hist_req_id: int, 
                            l2_req_id: int, ts_req_id: int):
        """Save collected historical data to file"""
        try:
            historical_data = {
                'symbol': stock.symbol,
                'trigger_time': stock.timestamp,
                'trigger_price': stock.price,
                'trigger_5min_change': stock.five_min_change,
                'trigger_daily_change': stock.percentage_change,
                'ohlcv': self.historical_bars.get(hist_req_id, []),
                'level2': self.level2_data.get(l2_req_id, {}),
                'time_and_sales': self.time_and_sales.get(ts_req_id, []),
            }
            
            # Calculate indicators
            if historical_data['ohlcv']:
                df = pd.DataFrame(historical_data['ohlcv'])
                historical_data['macd'] = self.calculate_macd(df)
                historical_data['rsi'] = self.calculate_rsi(df)
            
            # Save to JSON
            filename = f"{stock.symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            filepath = f"{Config.HISTORICAL_DATA_DIR}/{filename}"
            
            with open(filepath, 'w') as f:
                json.dump(historical_data, f, indent=2)
            
            logging.info(f"✅ Saved historical data for {stock.symbol} to {filepath}")
            
            # Clean up
            self.cancelMktDepth(l2_req_id)
            self.cancelTickByTickData(ts_req_id)
            
        except Exception as e:
            logging.error(f"Error saving historical data for {stock.symbol}: {e}")
    
    def calculate_macd(self, df: pd.DataFrame) -> list:
        """Calculate MACD indicator"""
        try:
            exp1 = df['close'].ewm(span=12, adjust=False).mean()
            exp2 = df['close'].ewm(span=26, adjust=False).mean()
            macd = exp1 - exp2
            signal = macd.ewm(span=9, adjust=False).mean()
            histogram = macd - signal
            
            return [{'macd': m, 'signal': s, 'histogram': h} 
                    for m, s, h in zip(macd, signal, histogram)]
        except:
            return []
    
    def calculate_rsi(self, df: pd.DataFrame, period: int = 14) -> list:
        """Calculate RSI indicator"""
        try:
            delta = df['close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            return rsi.tolist()
        except:
            return []