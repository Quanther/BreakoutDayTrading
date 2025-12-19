# scanner_test.py - Fixed version with better connection handling
import logging
import time
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.scanner import ScannerSubscription
import threading

class TestScanner(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.scanner_data = []
        self.is_connected = False
        self.connection_ready = False
        
    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=""):
        """Handle connection errors"""
        if errorCode == 502:
            logging.error("❌ TWS/IB Gateway Connection Failed!")
            logging.error("🔧 Fix steps:")
            logging.error("1. Make sure TWS or IB Gateway is running")
            logging.error("2. Enable API in TWS: File → Global Config → API → Settings")
            logging.error("3. Check 'Enable ActiveX and Socket EClients'")
            logging.error("4. Set Socket Port to 7497 (paper) or 7496 (live)")
            logging.error("5. Uncheck 'Read-Only API'")
        elif errorCode == 504:
            logging.error("❌ Not connected to TWS")
        else:
            logging.error(f"Error {errorCode}: {errorString}")
    
    def connectAck(self):
        """Connection acknowledged"""
        logging.info("✅ Connected to IBKR!")
        self.is_connected = True
    
    def nextValidId(self, orderId):
        """Receive next valid order ID - indicates connection is ready"""
        logging.info(f"📡 Connection ready! Next order ID: {orderId}")
        self.connection_ready = True
    
    def connect_ibkr(self, host="127.0.0.1", port=7497, client_id=1):
        """Connect to IBKR with better error handling"""
        logging.info(f"🔌 Attempting to connect to IBKR at {host}:{port}")
        
        try:
            # Connect to TWS/Gateway
            self.connect(host, port, client_id)
            
            # Start the socket in a thread
            api_thread = threading.Thread(target=self.run, daemon=True)
            api_thread.start()
            
            # Wait for connection
            max_wait = 10  # seconds
            wait_time = 0
            
            while not self.connection_ready and wait_time < max_wait:
                time.sleep(1)
                wait_time += 1
                logging.info(f"⏳ Waiting for connection... {wait_time}s")
            
            if self.connection_ready:
                logging.info("🎉 Successfully connected to IBKR!")
                return True
            else:
                logging.error("⏰ Connection timeout - check TWS/Gateway")
                return False
                
        except Exception as e:
            logging.error(f"❌ Connection failed: {e}")
            return False
    
    # def test_simple_request(self):
    #     """Test with a simple request first"""
    #     if not self.connection_ready:
    #         logging.error("❌ Not connected!")
    #         return False
        
    #     # Request account summary (simple test)
    #     logging.info("🧪 Testing with account summary request...")
    #     self.reqAccountSummary(9001, "All", "NetLiquidation")
    #     time.sleep(3)
    #     return True
    
    # def accountSummary(self, reqId, account, tag, value, currency):
    #     """Handle account summary response"""
    #     logging.info(f"💰 Account {account}: {tag} = {value} {currency}")
    
    def scan_top_gainers_simple(self):
        """Simplified scanner test"""
        if not self.connection_ready:
            logging.error("❌ Not connected!")
            return []
        
        logging.info("🔍 Starting simple scanner test...")
        
        # Create scanner subscription
        scanner_sub = ScannerSubscription()
        scanner_sub.instrument = "STK"
        scanner_sub.locationCode = "STK.US.MAJOR"
        scanner_sub.scanCode = "TOP_PERC_GAIN"
        scanner_sub.priceRange = "2-20"
        scanner_sub.numberOfRows = 10  # Just 10 for testing
        
        # Start scan
        self.scanner_data = []
        self.reqScannerSubscription(9002, scanner_sub, [], [])
        
        # Wait for results
        wait_time = 0
        max_wait = 15
        
        while len(self.scanner_data) == 0 and wait_time < max_wait:
            time.sleep(1)
            wait_time += 1
            logging.info(f"📊 Waiting for scan results... {wait_time}s")
        
        logging.info(f"✅ Scanner found {len(self.scanner_data)} stocks")
        return self.scanner_data
    
    def scannerData(self, reqId, rank, contractDetails, distance, benchmark, projection, legsStr):
        """Handle scanner results"""
        contract = contractDetails.contract
        logging.info(f"📈 Rank {rank}: {contract.symbol} ({contract.exchange})")
        
        self.scanner_data.append({
            'rank': rank,
            'symbol': contract.symbol,
            'exchange': contract.exchange,
            'currency': contract.currency,
            'distance': distance,  # Often current price or price-related metric
            'benchmark': benchmark,  # Often previous close or benchmark price
            'projection': projection,  # Projected or calculated value
            'legs_str': legsStr
        })
    
    def scannerDataEnd(self, reqId):
        """Scanner data complete"""
        logging.info("📊 Scanner data complete")
        self.cancelScannerSubscription(reqId)

def main():
    """Main test function"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    scanner = TestScanner()
    scanner.connect_ibkr(port=4001)

    """Test with a simple request first"""
    scanner.reqAccountSummary(9001, "All", "NetLiquidation")
    time.sleep(3)
    
    """Run the simple scanner test"""
    results = scanner.scan_top_gainers_simple()
    print(results)
    if results:
        logging.info(f"🎉 SUCCESS! Scanner found {len(results)} stocks:")
        for stock in results[:5]:  # Show first 5
            logging.info(f"  📈 {stock['symbol']} (Rank: {stock['rank']})")
    else:
        logging.warning("⚠️ Scanner returned no results (market might be closed)")
    
    # Cleanup
    scanner.disconnect()
    logging.info("🏁 Test complete!")

if __name__ == "__main__":
    main()