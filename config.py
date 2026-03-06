import os

# Data provider selection: 'twelve_data' | 'yfinance' | 'mock'
DATA_PROVIDER = os.getenv('DATA_PROVIDER', 'mock')

# Twelve Data API key: prefer environment variable, fallback to hardcoded default provided by user
TWELVE_DATA_API_KEY = os.getenv('TWELVE_DATA_API_KEY', '998e2801f1214612a41a8d73a7e77cec')

# Basic network timeouts
HTTP_TIMEOUT_SECONDS = int(os.getenv('HTTP_TIMEOUT_SECONDS', '20'))

