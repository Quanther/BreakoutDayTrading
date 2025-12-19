from flask import Flask, render_template, jsonify
from flask_cors import CORS
import threading
import logging
from scanner import Scanner
from config import Config, StockData
from typing import List
import time

app = Flask(__name__)
CORS(app)

# Global state
scanner = None
gainer_stocks = []
scanner_stocks = []
scanner_lock = threading.Lock()

def update_gainers():
    """Periodically update gainer list"""
    global gainer_stocks
    
    while True:
        try:
            if scanner and scanner.connection_ready:
                logging.info("Scanning for top gainers...")
                stocks = scanner.scan_top_gainers()
                
                with scanner_lock:
                    gainer_stocks = sorted(stocks, 
                                         key=lambda x: x.percentage_change, 
                                         reverse=True)
                
                logging.info(f"Updated gainers: {len(gainer_stocks)} stocks")
        except Exception as e:
            logging.error(f"Error updating gainers: {e}")
        
        time.sleep(300)  # Update every 5 minutes

def on_scanner_trigger(stock: StockData):
    """Callback when scanner detects momentum"""
    global scanner_stocks
    
    with scanner_lock:
        scanner_stocks.insert(0, stock)
        # Keep only last 100 entries
        if len(scanner_stocks) > 100:
            scanner_stocks = scanner_stocks[:100]
    
    logging.info(f"🔥 SCANNER TRIGGER: {stock.symbol} +{stock.five_min_change:.2f}% (5min)")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/gainers')
def get_gainers():
    """Get current gainer list"""
    with scanner_lock:
        data = [{
            'symbol': s.symbol,
            'price': round(s.price, 2),
            'delta': round(s.percentage_change, 2),
            'one_min_delta': round(s.one_min_change, 2),
            'three_min_delta': round(s.three_min_change, 2),
            'five_min_delta': round(s.five_min_change, 2),
            'one_min_delta_pct': round(s.one_min_delta_pct, 2),
            'three_min_delta_pct': round(s.three_min_delta_pct, 2),
            'five_min_delta_pct': round(s.five_min_delta_pct, 2),
            'volume': s.volume,
            'avg_volume': s.avg_volume,
            'rel_volume': round(s.rel_volume, 2),
            'one_min_volume': s.one_min_volume,
            'three_min_volume': s.three_min_volume,
            'five_min_volume': s.five_min_volume,
            'one_min_vol_pct': round(s.one_min_rel_volume, 2),
            'three_min_vol_pct': round(s.three_min_rel_volume, 2),
            'five_min_volume_pct': round(s.five_min_volume_pct, 2),
            'float': s.float_shares,
            'shares_outstanding': s.shares_outstanding,
            'market_cap': s.market_cap,
            'high': round(s.high, 2),
            'low': round(s.low, 2),
            'open': round(s.open_price, 2),
            'prev_close': round(s.prev_close, 2),
            'bid': round(s.bid, 4),
            'ask': round(s.ask, 4),
            'spread': round(s.spread, 4),
            'spread_pct': round(s.spread_pct, 2),
            'day_range_pct': round(s.day_range_pct, 2),
            'price_vs_high_pct': round(s.price_vs_high_pct, 2),
            'short_interest': s.short_interest,
            'short_ratio': round(s.short_ratio, 2),
            'has_news': s.has_news,
            'news_headline': s.news_headline,
            'criteria_met': s.meets_premium_criteria()
        } for s in gainer_stocks]
    
    return jsonify(data)

@app.route('/api/scanner')
def get_scanner():
    """Get scanner triggers"""
    with scanner_lock:
        data = [{
            'time': s.timestamp,
            'symbol': s.symbol,
            'price': round(s.price, 2),
            'delta': round(s.percentage_change, 2),
            'one_min_delta': round(s.one_min_change, 2),
            'three_min_delta': round(s.three_min_change, 2),
            'five_min_delta': round(s.five_min_change, 2),
            'one_min_delta_pct': round(s.one_min_delta_pct, 2),
            'three_min_delta_pct': round(s.three_min_delta_pct, 2),
            'five_min_delta_pct': round(s.five_min_delta_pct, 2),
            'volume': s.volume,
            'avg_volume': s.avg_volume,
            'rel_volume': round(s.rel_volume, 2),
            'one_min_volume': s.one_min_volume,
            'three_min_volume': s.three_min_volume,
            'five_min_volume': s.five_min_volume,
            'one_min_vol_pct': round(s.one_min_rel_volume, 2),
            'three_min_vol_pct': round(s.three_min_rel_volume, 2),
            'five_min_volume_pct': round(s.five_min_volume_pct, 2),
            'float': s.float_shares,
            'shares_outstanding': s.shares_outstanding,
            'market_cap': s.market_cap,
            'high': round(s.high, 2),
            'low': round(s.low, 2),
            'open': round(s.open_price, 2),
            'prev_close': round(s.prev_close, 2),
            'bid': round(s.bid, 4),
            'ask': round(s.ask, 4),
            'spread': round(s.spread, 4),
            'spread_pct': round(s.spread_pct, 2),
            'day_range_pct': round(s.day_range_pct, 2),
            'price_vs_high_pct': round(s.price_vs_high_pct, 2),
            'short_interest': s.short_interest,
            'short_ratio': round(s.short_ratio, 2),
            'has_news': s.has_news,
            'news_headline': s.news_headline,
            'criteria_met': s.meets_premium_criteria()
        } for s in scanner_stocks]
    
    return jsonify(data)

def start_scanner():
    """Initialize and start the scanner"""
    global scanner
    
    Config.ensure_directories()
    
    scanner = Scanner()
    if not scanner.connect_ibkr():
        logging.error("Failed to connect to IBKR")
        return False
    
    # Initial gainer scan
    logging.info("Running initial gainer scan...")
    stocks = scanner.scan_top_gainers()
    
    with scanner_lock:
        gainer_stocks.extend(stocks)
    
    # Start momentum scanner
    logging.info("Starting momentum scanner...")
    scanner.start_momentum_scanner(stocks, on_scanner_trigger)
    
    # Start periodic gainer updates
    gainer_thread = threading.Thread(target=update_gainers, daemon=True)
    gainer_thread.start()
    
    return True

def run_web_server():
    """Run the Flask web server"""
    logging.info(f"Starting web server on {Config.WEB_HOST}:{Config.WEB_PORT}")
    app.run(host=Config.WEB_HOST, port=Config.WEB_PORT, debug=False)

if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    if start_scanner():
        run_web_server()
    else:
        logging.error("Failed to start scanner")