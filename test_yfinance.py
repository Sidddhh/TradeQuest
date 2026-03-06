#!/usr/bin/env python3
"""
Simple test script to check which symbols work with yfinance
"""
import yfinance as yf
import time

def test_symbol(symbol):
    """Test a single symbol"""
    try:
        print(f"Testing {symbol}...")
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period="1d")
        
        if not hist.empty:
            price = hist.iloc[-1]['Close']
            print(f"✅ {symbol}: ${price:.2f}")
            return True
        else:
            print(f"❌ {symbol}: No data")
            return False
            
    except Exception as e:
        print(f"❌ {symbol}: Error - {str(e)}")
        return False

def main():
    """Test various symbols"""
    symbols = [
        # US stocks (should work)
        'AAPL', 'MSFT', 'GOOGL', 'TSLA',
        
        # Indian stocks with different suffixes
        'RELIANCE.NS',  # NSE
        'RELIANCE.BO',  # BSE
        'TCS.NS',
        'HDFCBANK.NS',
        'INFY.NS',
        
        # Try without suffix
        'RELIANCE',
        'TCS',
        'HDFCBANK'
    ]
    
    print("Testing yfinance with various symbols...\n")
    
    working_symbols = []
    for symbol in symbols:
        if test_symbol(symbol):
            working_symbols.append(symbol)
        time.sleep(1)  # Rate limiting
    
    print(f"\n✅ Working symbols: {working_symbols}")
    print(f"❌ Failed symbols: {[s for s in symbols if s not in working_symbols]}")

if __name__ == "__main__":
    main()
