from dataclasses import dataclass, field
from typing import Optional
import os

@dataclass
class StockData:
    symbol: str
    price: float
    volume: int
    avg_volume: int
    market_cap: float = 0.0
    shares_outstanding: int = 0
    percentage_change: float = 0.0
    high: float = 0.0
    low: float = 0.0
    bid: float = 0.0
    ask: float = 0.0
    float_shares: int = 0
    five_min_change: float = 0.0
    five_min_volume: int = 0
    one_min_change: float = 0.0
    one_min_volume: int = 0
    three_min_change: float = 0.0
    three_min_volume: int = 0
    prev_close: float = 0.0
    open_price: float = 0.0
    has_news: bool = False
    news_headline: str = ""
    timestamp: str = ""
    short_interest: float = 0.0
    short_ratio: float = 0.0
    
    @property
    def rel_volume(self) -> float:
        """Calculate relative volume (Vol/AvgVol)"""
        if self.avg_volume > 0:
            return self.volume / self.avg_volume
        return 0.0
    
    @property
    def one_min_rel_volume(self) -> float:
        """1-min volume as percentage of daily volume"""
        if self.volume > 0:
            return (self.one_min_volume / self.volume) * 100
        return 0.0
    
    @property
    def three_min_rel_volume(self) -> float:
        """3-min volume as percentage of daily volume"""
        if self.volume > 0:
            return (self.three_min_volume / self.volume) * 100
        return 0.0
    
    @property
    def five_min_delta_pct(self) -> float:
        """Calculate 5min delta as percentage of total delta"""
        if self.percentage_change > 0:
            return (self.five_min_change / self.percentage_change) * 100
        return 0.0
    
    @property
    def one_min_delta_pct(self) -> float:
        """Calculate 1min delta as percentage of total delta"""
        if self.percentage_change > 0:
            return (self.one_min_change / self.percentage_change) * 100
        return 0.0
    
    @property
    def three_min_delta_pct(self) -> float:
        """Calculate 3min delta as percentage of total delta"""
        if self.percentage_change > 0:
            return (self.three_min_change / self.percentage_change) * 100
        return 0.0
    
    @property
    def five_min_volume_pct(self) -> float:
        """Calculate 5min volume as percentage of total volume"""
        if self.volume > 0:
            return (self.five_min_volume / self.volume) * 100
        return 0.0
    
    @property
    def spread(self) -> float:
        """Calculate bid-ask spread"""
        if self.bid > 0 and self.ask > 0:
            return self.ask - self.bid
        return 0.0
    
    @property
    def spread_pct(self) -> float:
        """Calculate bid-ask spread as percentage"""
        if self.bid > 0 and self.ask > 0:
            mid = (self.bid + self.ask) / 2
            if mid > 0:
                return (self.spread / mid) * 100
        return 0.0
    
    @property
    def day_range_pct(self) -> float:
        """Calculate today's range as percentage"""
        if self.low > 0 and self.high > 0 and self.low < self.high:
            return ((self.high - self.low) / self.low) * 100
        return 0.0
    
    @property
    def price_vs_high_pct(self) -> float:
        """Calculate how close price is to day's high"""
        if self.high > 0 and self.price > 0:
            return (self.price / self.high) * 100
        return 0.0
    
    def meets_premium_criteria(self) -> int:
        """
        Check how many premium criteria are met (0-5)
        Returns count of criteria met for color gradation
        """
        count = 0
        
        # 1) 10%+ increase from previous day
        if self.percentage_change >= 10.0:
            count += 1
        
        # 2) Vol >= 5 times avg vol
        if self.rel_volume >= 5.0:
            count += 1
        
        # 3) $2 <= price <= $20
        if 2.0 <= self.price <= 20.0:
            count += 1
        
        # 4) Float <= 10M
        if self.float_shares > 0 and self.float_shares <= 10_000_000:
            count += 1
        
        # 5) Has news
        if self.has_news:
            count += 1
        
        return count

@dataclass
class HistoricalData:
    """Store historical data for ML training"""
    symbol: str
    timestamp: str
    trigger_time: str
    ohlcv_data: list  # List of 1min candles (O, H, L, C, V)
    macd_data: list
    rsi_data: list
    level2_snapshots: list
    time_and_sales: list

class Config:
    # IBKR Connection
    IBKR_HOST = os.getenv('IBKR_HOST', '127.0.0.1')
    IBKR_PORT = int(os.getenv('IBKR_PORT', 4001))  # 7497 for TWS paper, 4001 for IB Gateway paper
    IBKR_CLIENT_ID = int(os.getenv('IBKR_CLIENT_ID', 1))
    
    # Scanner Filters
    MIN_PRICE = 1.0
    MAX_PRICE = 30.0
    MIN_VOLUME = 100000
    MAX_SHARES_OUTSTANDING = 100_000_000
    MAX_FLOAT = 50_000_000
    
    # Gainer Criteria
    GAINER_MIN_PCT_CHANGE = 10.0
    
    # Scanner Criteria (5-min momentum)
    SCANNER_FIVE_MIN_PCT_CHANGE = 5.0
    SCANNER_CHECK_INTERVAL = 10  # seconds
    
    # Historical Data Collection
    HISTORICAL_PRE_TRIGGER_MINUTES = 10
    HISTORICAL_POST_TRIGGER_MINUTES = 10
    BAR_SIZE = "1 min"
    
    # Premium Criteria for Color Coding
    PREMIUM_MIN_PCT_CHANGE = 10.0
    PREMIUM_MIN_REL_VOL = 5.0
    PREMIUM_MIN_PRICE = 2.0
    PREMIUM_MAX_PRICE = 20.0
    PREMIUM_MAX_FLOAT = 10_000_000
    
    # Web Server
    WEB_HOST = '0.0.0.0'
    WEB_PORT = 5000
    
    # Data Storage
    DATA_DIR = 'scanner_data'
    HISTORICAL_DATA_DIR = os.path.join(DATA_DIR, 'historical')
    
    @classmethod
    def ensure_directories(cls):
        """Create necessary directories"""
        os.makedirs(cls.DATA_DIR, exist_ok=True)
        os.makedirs(cls.HISTORICAL_DATA_DIR, exist_ok=True)