#!/usr/bin/env python3
"""
Float Checker - Get float shares for a specific ticker
Based on test.py structure
"""

import logging
import time
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
import threading
import xml.etree.ElementTree as ET

class FloatChecker(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.is_connected = False
        self.connection_ready = False
        self.fundamental_data = {}
        self.contract_details = {}
        
    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=""):
        """Handle errors"""
        if errorCode == 502:
            logging.error("❌ TWS/IB Gateway Connection Failed!")
            logging.error("📧 Fix: Make sure TWS is running with API enabled")
        elif errorCode in [2104, 2106, 2158, 2119, 2108]:
            # Ignore market data farm messages
            pass
        else:
            logging.warning(f"Error {errorCode}: {errorString}")
    
    def connectAck(self):
        """Connection acknowledged"""
        logging.info("✅ Connected to IBKR!")
        self.is_connected = True
    
    def nextValidId(self, orderId):
        """Connection ready"""
        logging.info(f"📡 Connection ready! Next order ID: {orderId}")
        self.connection_ready = True
    
    def connect_ibkr(self, host="127.0.0.1", port=7497, client_id=1):
        """Connect to IBKR"""
        logging.info(f"🔌 Connecting to IBKR at {host}:{port}")
        
        try:
            self.connect(host, port, client_id)
            api_thread = threading.Thread(target=self.run, daemon=True)
            api_thread.start()
            
            # Wait for connection
            max_wait = 10
            wait_time = 0
            
            while not self.connection_ready and wait_time < max_wait:
                time.sleep(1)
                wait_time += 1
            
            if self.connection_ready:
                logging.info("🎉 Successfully connected!")
                return True
            else:
                logging.error("⏰ Connection timeout")
                return False
                
        except Exception as e:
            logging.error(f"❌ Connection failed: {e}")
            return False
    
    def fundamentalData(self, reqId, data: str):
        """Receive fundamental data (XML format)"""
        logging.info(f"📊 Received fundamental data for request {reqId}")
        self.fundamental_data[reqId] = data
    
    def contractDetails(self, reqId, contractDetails):
        """Receive contract details"""
        contract = contractDetails.contract
        logging.info(f"📋 Contract Details for {contract.symbol}:")
        logging.info(f"   Exchange: {contract.primaryExchange}")
        logging.info(f"   Currency: {contract.currency}")
        logging.info(f"   Security Type: {contract.secType}")
        self.contract_details[reqId] = contractDetails
    
    def contractDetailsEnd(self, reqId):
        """Contract details complete"""
        logging.info(f"✅ Contract details complete for request {reqId}")
    
    def get_float_shares(self, symbol):
        """Get float shares for a ticker"""
        if not self.connection_ready:
            logging.error("❌ Not connected!")
            return None
        
        logging.info(f"\n{'='*60}")
        logging.info(f"🔍 Checking float for: {symbol}")
        logging.info(f"{'='*60}\n")
        
        # Create contract
        contract = Contract()
        contract.symbol = symbol.upper()
        contract.secType = "STK"
        contract.exchange = "SMART"
        contract.currency = "USD"
        contract.primaryExchange = "NASDAQ"  # Try NASDAQ first
        
        req_id = 1001
        
        # Request contract details first
        logging.info("📋 Requesting contract details...")
        self.reqContractDetails(req_id, contract)
        time.sleep(2)
        
        # Request fundamental data
        logging.info("📊 Requesting fundamental data...")
        self.reqFundamentalData(req_id, contract, "ReportSnapshot", [])
        
        # Wait for data
        max_wait = 10
        wait_time = 0
        while req_id not in self.fundamental_data and wait_time < max_wait:
            time.sleep(1)
            wait_time += 1
            logging.info(f"⏳ Waiting for fundamental data... {wait_time}s")
        
        if req_id not in self.fundamental_data:
            logging.error("❌ No fundamental data received")
            logging.info("💡 Trying NYSE exchange...")
            
            # Try NYSE if NASDAQ fails
            contract.primaryExchange = "NYSE"
            req_id = 1002
            self.reqContractDetails(req_id, contract)
            time.sleep(2)
            self.reqFundamentalData(req_id, contract, "ReportSnapshot", [])
            time.sleep(5)
        
        # Parse the data
        if req_id in self.fundamental_data:
            return self.parse_fundamental_data(self.fundamental_data[req_id], symbol)
        else:
            logging.error("❌ Could not retrieve fundamental data")
            return None
    
    def parse_fundamental_data(self, xml_data, symbol):
        """Parse fundamental data XML to extract float"""
        try:
            logging.info("🔍 Parsing fundamental data...\n")
            
            root = ET.fromstring(xml_data)
            
            # Extract key metrics
            metrics = {}
            
            # Float shares (PublicFloatShares or Float)
            float_elem = root.find(".//PublicFloatShares")
            if float_elem is not None and float_elem.text:
                metrics['float_shares'] = int(float(float_elem.text))
            else:
                # Try alternate path
                float_elem = root.find(".//Float")
                if float_elem is not None and float_elem.text:
                    metrics['float_shares'] = int(float(float_elem.text))
            
            # Shares outstanding
            shares_elem = root.find(".//SharesOutstanding")
            if shares_elem is not None and shares_elem.text:
                metrics['shares_outstanding'] = int(float(shares_elem.text))
            
            # Market cap
            mcap_elem = root.find(".//MarketCap")
            if mcap_elem is not None and mcap_elem.text:
                metrics['market_cap'] = float(mcap_elem.text)
            
            # Short interest
            short_elem = root.find(".//ShortInterest")
            if short_elem is not None and short_elem.text:
                metrics['short_interest'] = int(float(short_elem.text))
            
            # Display results
            print("\n" + "="*60)
            print(f"📊 FUNDAMENTAL DATA FOR {symbol}")
            print("="*60)
            
            if 'float_shares' in metrics:
                float_val = metrics['float_shares']
                print(f"🔥 Float Shares:        {float_val:>15,} ({format_number(float_val)})")
            else:
                print(f"🔥 Float Shares:        NOT AVAILABLE")
            
            if 'shares_outstanding' in metrics:
                shares = metrics['shares_outstanding']
                print(f"📈 Shares Outstanding:  {shares:>15,} ({format_number(shares)})")
            else:
                print(f"📈 Shares Outstanding:  NOT AVAILABLE")
            
            if 'market_cap' in metrics:
                mcap = metrics['market_cap']
                print(f"💰 Market Cap:          {mcap:>15,.0f} ({format_number(mcap)})")
            else:
                print(f"💰 Market Cap:          NOT AVAILABLE")
            
            if 'short_interest' in metrics:
                short = metrics['short_interest']
                print(f"📉 Short Interest:      {short:>15,} ({format_number(short)})")
            else:
                print(f"📉 Short Interest:      NOT AVAILABLE")
            
            # Calculate percentage if both available
            if 'float_shares' in metrics and 'shares_outstanding' in metrics:
                float_pct = (metrics['float_shares'] / metrics['shares_outstanding']) * 100
                print(f"📊 Float % of Total:    {float_pct:>15.2f}%")
            
            print("="*60 + "\n")
            
            return metrics
            
        except Exception as e:
            logging.error(f"❌ Error parsing fundamental data: {e}")
            logging.info("📄 Raw XML (first 500 chars):")
            logging.info(xml_data[:500])
            return None

def format_number(num):
    """Format large numbers for display"""
    if num >= 1_000_000_000:
        return f"{num/1_000_000_000:.2f}B"
    elif num >= 1_000_000:
        return f"{num/1_000_000:.2f}M"
    elif num >= 1_000:
        return f"{num/1_000:.1f}K"
    return str(num)

def main():
    """Main function"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    print("\n" + "="*60)
    print("  🔍 FLOAT CHECKER - Check Float Shares for Any Ticker")
    print("="*60 + "\n")
    
    # Get ticker from command line or prompt
    import sys
    if len(sys.argv) > 1:
        ticker = sys.argv[1].upper()
    else:
        ticker = input("Enter ticker symbol: ").strip().upper()
    
    if not ticker:
        print("❌ No ticker provided!")
        sys.exit(1)
    
    # Get port
    port = 4001  # Default to IB Gateway paper trading
    if len(sys.argv) > 2:
        port = int(sys.argv[2])
    else:
        port_input = input(f"Enter port (default 4001 for Gateway, 7497 for TWS): ").strip()
        if port_input:
            port = int(port_input)
    
    # Connect and check
    checker = FloatChecker()
    if checker.connect_ibkr(port=port):
        result = checker.get_float_shares(ticker)
        
        if result and 'float_shares' in result:
            print(f"\n✅ Successfully retrieved float data for {ticker}!")
        else:
            print(f"\n⚠️  Could not retrieve complete float data for {ticker}")
            print("💡 Possible reasons:")
            print("   - Ticker symbol is incorrect")
            print("   - Stock is not on NASDAQ or NYSE")
            print("   - Fundamental data not available for this security")
            print("   - Try specifying the exchange explicitly")
    else:
        print("\n❌ Failed to connect to IBKR")
        print("💡 Make sure TWS or IB Gateway is running with API enabled")
    
    # Cleanup
    checker.disconnect()
    print("\n✅ Done!\n")

if __name__ == "__main__":
    main()