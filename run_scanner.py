#!/usr/bin/env python3
"""
Stock Scanner Launcher
Easy start script with configuration checks and diagnostics
"""

import sys
import os
import logging
from pathlib import Path

def print_banner():
    """Print startup banner"""
    print("=" * 70)
    print("  📊 STOCK SCANNER - Gainers & Momentum Tracker")
    print("=" * 70)
    print()

def check_dependencies():
    """Check if all required packages are installed"""
    print("🔍 Checking dependencies...")
    required = {
        'ibapi': 'ibapi',
        'pandas': 'pandas', 
        'flask': 'flask',
        'flask_cors': 'flask-cors'
    }
    missing = []
    
    for package, pip_name in required.items():
        try:
            __import__(package)
            print(f"  ✅ {package}")
        except ImportError:
            print(f"  ❌ {package} - MISSING")
            missing.append(pip_name)
    
    if missing:
        print("\n⚠️  Missing dependencies detected!")
        print(f"💡 Install with: pip install {' '.join(missing)}")
        return False
    
    print("✅ All dependencies installed\n")
    return True

def check_templates():
    """Check if templates directory exists"""
    print("🔍 Checking templates...")
    templates_dir = Path("templates")
    index_file = templates_dir / "index.html"
    
    if not templates_dir.exists():
        print(f"  ❌ templates/ directory not found")
        print(f"💡 Create it with: mkdir templates")
        return False
    
    if not index_file.exists():
        print(f"  ❌ templates/index.html not found")
        print(f"💡 Make sure index.html is in the templates/ directory")
        return False
    
    print(f"  ✅ templates/index.html found\n")
    return True

def check_config():
    """Check if config file exists"""
    print("🔍 Checking configuration...")
    if not Path("config.py").exists():
        print(f"  ❌ config.py not found")
        return False
    
    try:
        from config import Config
        print(f"  ✅ config.py loaded")
        print(f"     IBKR: {Config.IBKR_HOST}:{Config.IBKR_PORT}")
        print(f"     Min Gain: {Config.GAINER_MIN_PCT_CHANGE}%")
        print(f"     Price: ${Config.MIN_PRICE}-${Config.MAX_PRICE}")
        print()
        return True
    except Exception as e:
        print(f"  ❌ Error loading config: {e}")
        return False

def check_scanner():
    """Check if scanner.py exists"""
    print("🔍 Checking scanner...")
    if not Path("scanner.py").exists():
        print(f"  ❌ scanner.py not found")
        return False
    print(f"  ✅ scanner.py found\n")
    return True

def check_web_server():
    """Check if web_server.py exists"""
    print("🔍 Checking web server...")
    if not Path("web_server.py").exists():
        print(f"  ❌ web_server.py not found")
        return False
    print(f"  ✅ web_server.py found\n")
    return True

def check_ibkr_connection():
    """Check if IBKR is likely to be accessible"""
    print("🔍 Checking IBKR connection possibility...")
    try:
        from config import Config
        import socket
        
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex((Config.IBKR_HOST, Config.IBKR_PORT))
        sock.close()
        
        if result == 0:
            print(f"  ✅ Port {Config.IBKR_PORT} is open on {Config.IBKR_HOST}")
            print(f"     TWS/IB Gateway appears to be running\n")
            return True
        else:
            print(f"  ⚠️  Port {Config.IBKR_PORT} is not accessible on {Config.IBKR_HOST}")
            print(f"     Make sure TWS or IB Gateway is running!")
            print(f"     Paper Trading: Port 7497 (TWS) or 4001 (Gateway)")
            print(f"     Live Trading: Port 7496 (TWS) or 4002 (Gateway)\n")
            return False
    except Exception as e:
        print(f"  ⚠️  Could not check connection: {e}\n")
        return False

def run_diagnostics():
    """Run all diagnostic checks"""
    print_banner()
    
    checks = [
        ("Dependencies", check_dependencies),
        ("Configuration", check_config),
        ("Scanner Module", check_scanner),
        ("Web Server Module", check_web_server),
        ("Templates", check_templates),
        ("IBKR Connection", check_ibkr_connection),
    ]
    
    all_passed = True
    for name, check_func in checks:
        if not check_func():
            all_passed = False
    
    return all_passed

def start_scanner():
    """Start the scanner application"""
    print("=" * 70)
    print("🚀 Starting Stock Scanner...")
    print("=" * 70)
    print()
    
    try:
        # Import and run the web server
        import web_server
        # web_server.py has its own main block that will execute
    except KeyboardInterrupt:
        print("\n\n⏹️  Scanner stopped by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Error starting scanner: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

def main():
    """Main entry point"""
    # Parse command line arguments
    if len(sys.argv) > 1:
        if sys.argv[1] in ['-h', '--help']:
            print("Stock Scanner - Usage:")
            print("  python run_scanner.py          # Run diagnostics and start")
            print("  python run_scanner.py --check  # Run diagnostics only")
            print("  python run_scanner.py --force  # Skip diagnostics and start")
            sys.exit(0)
        elif sys.argv[1] == '--check':
            success = run_diagnostics()
            sys.exit(0 if success else 1)
        elif sys.argv[1] == '--force':
            start_scanner()
            return
    
    # Run diagnostics first
    if run_diagnostics():
        print("✅ All checks passed! Starting scanner...\n")
        input("Press ENTER to continue or Ctrl+C to cancel...")
        start_scanner()
    else:
        print("\n❌ Some checks failed. Please fix the issues above.")
        print("💡 Run with --force to skip checks and start anyway")
        sys.exit(1)

if __name__ == "__main__":
    main()