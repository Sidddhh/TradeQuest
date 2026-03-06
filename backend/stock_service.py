import yfinance as yf
import time
from datetime import datetime, timedelta
from pymongo import MongoClient
import logging
import requests
from config import DATA_PROVIDER, TWELVE_DATA_API_KEY, HTTP_TIMEOUT_SECONDS

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class StockService:
    def __init__(self, db):
        self.db = db
        self.stocks_col = db["stocks"]
        self.portfolios_col = db["portfolios"]
        self.transactions_col = db["transactions"]
        
        # Reuse a single session with headers to avoid Yahoo anti-bot blocks
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
        })

        # Mock provider state
        self._mock_price_cache = {}
        self._mock_seed = 1.0
        self._mock_history_cache = {}
        
        # Top 100 NSE stocks by market cap (using correct Yahoo Finance symbols)
        self.nse_stocks = [
            'RELIANCE.NS', 'TCS.NS', 'HDFCBANK.NS', 'BHARTIARTL.NS', 'ICICIBANK.NS',
            'SBIN.NS', 'HINDUNILVR.NS', 'ITC.NS', 'LT.NS', 'HCLTECH.NS',
            'KOTAKBANK.NS', 'AXISBANK.NS', 'MARUTI.NS', 'ASIANPAINT.NS', 'NESTLEIND.NS',
            'ULTRACEMCO.NS', 'WIPRO.NS', 'ONGC.NS', 'NTPC.NS', 'POWERGRID.NS',
            'BAJFINANCE.NS', 'TITAN.NS', 'DRREDDY.NS', 'BAJAJFINSV.NS', 'SUNPHARMA.NS',
            'TECHM.NS', 'INFY.NS', 'M&M.NS', 'TATAMOTORS.NS', 'COALINDIA.NS',
            'JSWSTEEL.NS', 'TATASTEEL.NS', 'GRASIM.NS', 'BRITANNIA.NS', 'INDUSINDBK.NS',
            'APOLLOHOSP.NS', 'CIPLA.NS', 'EICHERMOT.NS', 'ADANIPORTS.NS', 'BAJAJHLDNG.NS',
            'DIVISLAB.NS', 'HDFCLIFE.NS', 'HEROMOTOCO.NS', 'HINDALCO.NS', 'SBILIFE.NS',
            'TATACONSUM.NS', 'UPL.NS', 'ADANIGREEN.NS', 'ADANIENT.NS', 'ADANIPOWER.NS',
            'BPCL.NS', 'CENTRALBK.NS', 'GAIL.NS', 'IOC.NS', 'IRCTC.NS',
            'JINDALSTEL.NS', 'LICI.NS', 'MARICO.NS', 'NMDC.NS', 'PETRONET.NS',
            'PIDILITIND.NS', 'PNB.NS', 'RBLBANK.NS', 'SHREECEM.NS', 'TATAELXSI.NS',
            'TATAPOWER.NS', 'VEDL.NS', 'WIPRO.NS', 'ZEEL.NS', 'BANDHANBNK.NS',
            'BERGEPAINT.NS', 'BIOCON.NS', 'CADILAHC.NS', 'COLPAL.NS', 'DABUR.NS',
            'GODREJCP.NS', 'HDFCAMC.NS', 'HINDPETRO.NS', 'IDEA.NS', 'IGL.NS',
            'INDIGO.NS', 'LALPATHLAB.NS', 'LUPIN.NS', 'MINDTREE.NS', 'MPHASIS.NS',
            'MRF.NS', 'PAGEIND.NS', 'PEL.NS', 'PIRAMAL.NS', 'RELAXO.NS',
            'SIEMENS.NS', 'TORNTPHARM.NS', 'TRENT.NS', 'TVSMOTOR.NS', 'VOLTAS.NS',
            'WHIRLPOOL.NS', 'YESBANK.NS', 'ZOMATO.NS', 'PAYTM.NS', 'NYKAA.NS',
            'POLICYBZR.NS', 'DIVISLAB.NS', 'CROMPTON.NS', 'AMBUJACEM.NS', 'ACC.NS'
        ]
    
    def fetch_stock_data(self, symbol):
        """Fetch recent OHLC data for a single stock using yf.download with session."""
        try:
            logger.info(f"Fetching data for {symbol}...")
            time.sleep(2)  # gentle rate limiting

            # Choose provider
            if DATA_PROVIDER == 'twelve_data' and TWELVE_DATA_API_KEY:
                td_symbol = self._map_symbol_to_twelve(symbol)
                td_data = self._fetch_from_twelve_data(td_symbol)
                if td_data:
                    td_data['symbol'] = symbol  # store under original symbol
                    logger.info(f"Successfully fetched {symbol} via Twelve Data: ₹{td_data['current_price']}")
                    return td_data
                logger.warning(f"Twelve Data returned no data for {symbol} (mapped {td_symbol})")
                # Do not fall back to yfinance if provider is explicitly Twelve Data
                return None

            if DATA_PROVIDER == 'mock':
                mock_data = self._fetch_from_mock(symbol)
                return mock_data

            # Fallback to yfinance
            hist = yf.download(
                tickers=symbol,
                period="5d",
                interval="1d",
                auto_adjust=False,
                progress=False,
                session=self.session,
                threads=False,
            )

            if hist is None or hist.empty:
                logger.warning(f"No historical data for {symbol}")
                return None

            latest = hist.iloc[-1]

            stock_data = {
                'symbol': symbol,
                'name': symbol,
                'sector': 'Unknown',
                'current_price': float(latest['Close']),
                'open_price': float(latest['Open']),
                'high_price': float(latest['High']),
                'low_price': float(latest['Low']),
                'volume': int(latest['Volume']) if float(latest.get('Volume', 0)) > 0 else 0,
                'change': float(latest['Close'] - latest['Open']),
                'change_percent': float(((latest['Close'] - latest['Open']) / latest['Open']) * 100) if float(latest['Open']) > 0 else 0,
                'last_updated': datetime.now(),
                'market_cap': 0,
                'pe_ratio': 0,
                'dividend_yield': 0,
            }

            logger.info(f"Successfully fetched {symbol} via yfinance: ₹{stock_data['current_price']}")
            return stock_data

        except Exception as e:
            message = str(e)
            logger.error(f"Error fetching data for {symbol}: {message}")
            if "429" in message or "Too Many Requests" in message:
                logger.warning(f"Rate limited for {symbol}, waiting longer...")
                time.sleep(10)
            return None
    
    def test_yfinance(self):
        """Light test to see if any symbol returns data. Non-blocking."""
        test_symbols = ['RELIANCE.NS', 'AAPL', 'MSFT']
        for symbol in test_symbols:
            try:
                logger.info(f"Testing yfinance with {symbol}...")
                time.sleep(1)
                hist = yf.download(
                    symbol, period="1d", interval="1d", progress=False, session=self.session, threads=False
                )
                logger.info(f"History shape for {symbol}: {getattr(hist, 'shape', None)}")
                if hist is not None and not hist.empty:
                    logger.info(f"✅ Success! {symbol} latest close: {hist.iloc[-1]['Close']}")
                    return True
                logger.warning(f"❌ No data for {symbol}")
            except Exception as e:
                logger.error(f"❌ Error with {symbol}: {str(e)}")
        logger.error("All test symbols failed (will continue and try individually)")
        return False

    def _map_symbol_to_twelve(self, symbol: str) -> str:
        """Map Yahoo-style symbol to Twelve Data format.
        RELIANCE.NS -> RELIANCE:NSE, TCS.NS -> TCS:NSE, AAPL -> AAPL
        """
        if symbol.endswith('.NS'):
            return symbol[:-3] + ':NSE'
        if symbol.endswith('.BO'):
            return symbol[:-3] + ':BSE'
        return symbol

    def _fetch_from_mock(self, symbol: str):
        """Generate deterministic but moving mock prices for development/testing."""
        base = self._mock_price_cache.get(symbol)
        if base is None:
            # Initialize base price pseudo-randomly based on symbol hash
            seed = sum(ord(c) for c in symbol) % 1000
            base = 100 + (seed % 200)  # between 100 and 300
        # Move price slightly each call
        self._mock_seed += 0.07
        drift = (abs(hash((symbol, int(self._mock_seed)))) % 100) / 1000.0  # up to 0.099
        sign = 1 if (hash((symbol, int(self._mock_seed)//2)) % 2 == 0) else -1
        current = max(1.0, base + sign * drift)
        open_p = max(1.0, current * (0.995 + (hash(symbol) % 10)/1000.0))
        high_p = max(open_p, current * 1.01)
        low_p = min(open_p, current * 0.99)
        volume = int(1_000_000 + (abs(hash(symbol)) % 500_000))
        change = current - open_p
        change_pct = (change / open_p * 100) if open_p > 0 else 0
        self._mock_price_cache[symbol] = current
        return {
            'symbol': symbol,
            'name': symbol,
            'sector': 'Mock',
            'current_price': float(current),
            'open_price': float(open_p),
            'high_price': float(high_p),
            'low_price': float(low_p),
            'volume': volume,
            'change': float(change),
            'change_percent': float(change_pct),
            'last_updated': datetime.now(),
            'market_cap': 0,
            'pe_ratio': 0,
            'dividend_yield': 0,
        }

    def _fetch_from_twelve_data(self, td_symbol: str):
        """Fetch 5d daily bars from Twelve Data and build stock_data dict."""
        try:
            params = {
                'symbol': td_symbol,
                'interval': '1day',
                'outputsize': 5,
                'apikey': TWELVE_DATA_API_KEY,
            }
            url = 'https://api.twelvedata.com/time_series'
            resp = self.session.get(url, params=params, timeout=HTTP_TIMEOUT_SECONDS)
            if resp.status_code != 200:
                logger.warning(f"Twelve Data HTTP {resp.status_code} for {td_symbol}")
                return None
            data = resp.json()
            if 'values' not in data or not data['values']:
                # Some errors return {'code':..., 'message':...}
                logger.warning(f"Twelve Data no values for {td_symbol}: {data}")
                return None
            latest = data['values'][0]
            open_p = float(latest['open'])
            close_p = float(latest['close'])
            high_p = float(latest['high'])
            low_p = float(latest['low'])
            volume = int(float(latest.get('volume', 0)))
            return {
                'symbol': td_symbol,
                'name': td_symbol.split(':')[0],
                'sector': 'Unknown',
                'current_price': close_p,
                'open_price': open_p,
                'high_price': high_p,
                'low_price': low_p,
                'volume': volume if volume > 0 else 0,
                'change': close_p - open_p,
                'change_percent': ((close_p - open_p) / open_p * 100) if open_p > 0 else 0,
                'last_updated': datetime.now(),
                'market_cap': 0,
                'pe_ratio': 0,
                'dividend_yield': 0,
            }
        except Exception as e:
            logger.error(f"Error from Twelve Data for {td_symbol}: {str(e)}")
            return None
    
    def update_all_stocks(self):
        """Update prices for all stocks in the database"""
        logger.info("Starting stock price update...")
        
        # Light pre-check only when using yfinance
        logger.info("Waiting 2 seconds before starting...")
        time.sleep(2)
        if DATA_PROVIDER == 'yfinance':
            self.test_yfinance()
        
        updated_count = 0
        
        # With mock/yfinance limits, choose how many to update
        count = 100 if DATA_PROVIDER == 'mock' else 8
        test_stocks = self.nse_stocks[:count]
        logger.info(f"Updating subset of stocks: {test_stocks}")
        
        for i, symbol in enumerate(test_stocks):
            logger.info(f"Processing stock {i+1}/{len(test_stocks)}: {symbol}")
            
            stock_data = self.fetch_stock_data(symbol)
            if stock_data:
                # Upsert stock data
                self.stocks_col.update_one(
                    {'symbol': symbol},
                    {'$set': stock_data},
                    upsert=True
                )
                updated_count += 1
                logger.info(f"✅ Updated {symbol}: ₹{stock_data['current_price']}")
            else:
                # Try simple fallback: swap NSE/BO suffix if present
                fallback_symbol = None
                if symbol.endswith('.NS'):
                    fallback_symbol = symbol.replace('.NS', '.BO')
                elif symbol.endswith('.BO'):
                    fallback_symbol = symbol.replace('.BO', '.NS')

                if fallback_symbol:
                    logger.info(f"Trying fallback symbol for {symbol} -> {fallback_symbol}")
                    fallback_data = self.fetch_stock_data(fallback_symbol)
                    if fallback_data:
                        self.stocks_col.update_one(
                            {'symbol': symbol},
                            {'$set': {**fallback_data, 'symbol': symbol}},
                            upsert=True
                        )
                        updated_count += 1
                        logger.info(f"✅ Updated {symbol} via fallback {fallback_symbol}")
                    else:
                        logger.warning(f"❌ Failed to fetch data for {symbol} (and fallback)")
                else:
                    logger.warning(f"❌ Failed to fetch data for {symbol}")
            
            # Wait between stocks to avoid rate limiting for real providers; fast for mock
            if i < len(test_stocks) - 1:
                delay = 0.1 if DATA_PROVIDER == 'mock' else 3
                if delay >= 1:
                    logger.info(f"Waiting {delay} seconds before next stock...")
                time.sleep(delay)
        
        logger.info(f"Updated {updated_count} out of {len(test_stocks)} test stocks")
        return updated_count
    
    def get_stock_list(self, limit=100, sector=None):
        """Get list of stocks with optional filtering"""
        query = {}
        if sector:
            query['sector'] = sector
        
        stocks = list(self.stocks_col.find(query).limit(limit))
        return stocks
    
    def get_stock_by_symbol(self, symbol):
        """Get specific stock data"""
        return self.stocks_col.find_one({'symbol': symbol})
    
    def get_historical_data(self, symbol, period="1mo"):
        """Get historical data for a stock"""
        try:
            if DATA_PROVIDER == 'mock':
                return self._generate_mock_history(symbol, points=60)

            hist = yf.download(
                symbol, period=period, interval="1d", progress=False, session=self.session, threads=False
            )
            
            if hist is None or hist.empty:
                return None
            
            # Convert to list of dictionaries
            data = []
            for date, row in hist.iterrows():
                data.append({
                    'date': date.isoformat(),
                    'open': float(row['Open']),
                    'high': float(row['High']),
                    'low': float(row['Low']),
                    'close': float(row['Close']),
                    'volume': int(row['Volume'])
                })
            
            time.sleep(0.5)  # Rate limiting
            return data
            
        except Exception as e:
            logger.error(f"Error fetching historical data for {symbol}: {str(e)}")
            return None

    def _generate_mock_history(self, symbol: str, points: int = 60):
        """Generate or extend mock intraday-like history (one point per 3s)."""
        from datetime import timezone
        now = datetime.now(timezone.utc)
        series = self._mock_history_cache.get(symbol)
        if series is None:
            # Seed from current mock price
            cur = self._fetch_from_mock(symbol)
            base = cur['current_price']
            series = []
            for i in range(points):
                t = now - timedelta(seconds=(points - i) * 3)
                jitter = ((hash((symbol, i)) % 100) - 50) / 5000.0
                close_p = max(1.0, base * (1 + jitter))
                open_p = max(1.0, close_p * (0.995 + (i % 5)/1000.0))
                high_p = max(open_p, close_p * 1.01)
                low_p = min(open_p, close_p * 0.99)
                vol = 500000 + (hash((symbol, 'v', i)) % 200000)
                series.append({
                    'date': t.isoformat(),
                    'open': float(open_p),
                    'high': float(high_p),
                    'low': float(low_p),
                    'close': float(close_p),
                    'volume': int(vol),
                })
        else:
            # Append one new point
            last_close = series[-1]['close']
            jitter = ((hash((symbol, len(series))) % 100) - 50) / 5000.0
            new_close = max(1.0, last_close * (1 + jitter))
            open_p = max(1.0, new_close * (0.995 + (len(series) % 5)/1000.0))
            high_p = max(open_p, new_close * 1.01)
            low_p = min(open_p, new_close * 0.99)
            vol = 500000 + (hash((symbol, 'v', len(series))) % 200000)
            series.append({
                'date': now.isoformat(),
                'open': float(open_p),
                'high': float(high_p),
                'low': float(low_p),
                'close': float(new_close),
                'volume': int(vol),
            })
            # Keep last N points
            series = series[-points:]
        self._mock_history_cache[symbol] = series
        return series
    
    def initialize_stocks(self):
        """Initialize stock database with top NSE stocks"""
        logger.info("Initializing stock database...")
        
        for symbol in self.nse_stocks:
            stock_data = self.fetch_stock_data(symbol)
            if stock_data:
                self.stocks_col.update_one(
                    {'symbol': symbol},
                    {'$set': stock_data},
                    upsert=True
                )
                logger.info(f"Initialized {symbol}")
        
        logger.info("Stock database initialization complete")
        return len(self.nse_stocks)
