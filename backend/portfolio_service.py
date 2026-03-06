from datetime import datetime
from pymongo import MongoClient
import logging

logger = logging.getLogger(__name__)

class PortfolioService:
    def __init__(self, db, stock_service):
        self.db = db
        self.stocks_col = db["stocks"]
        self.portfolios_col = db["portfolios"]
        self.transactions_col = db["transactions"]
        self.stock_service = stock_service
    
    def create_portfolio(self, username, contest_id, initial_amount):
        """Create a new portfolio for a user in a contest"""
        portfolio = {
            'username': username,
            'contest_id': contest_id,
            'initial_amount': initial_amount,
            'current_value': initial_amount,
            'cash_balance': initial_amount,
            'holdings': {},  # {symbol: quantity}
            'created_at': datetime.now(),
            'last_updated': datetime.now(),
            'total_profit': 0,
            'profit_percent': 0
        }
        
        result = self.portfolios_col.insert_one(portfolio)
        logger.info(f"Created portfolio for {username} in contest {contest_id}")
        return result.inserted_id
    
    def buy_stock(self, username, contest_id, symbol, amount):
        """Buy stocks for a specific amount"""
        # Get current stock price
        stock = self.stock_service.get_stock_by_symbol(symbol)
        if not stock:
            return False, "Stock not found"
        
        current_price = stock['current_price']
        quantity = amount / current_price  # Can be decimal
        
        # Get user's portfolio
        portfolio = self.portfolios_col.find_one({
            'username': username,
            'contest_id': contest_id
        })
        
        if not portfolio:
            return False, "Portfolio not found"
        
        # Check if user has enough cash
        if portfolio['cash_balance'] < amount:
            return False, "Insufficient balance"
        
        # Update portfolio
        new_cash_balance = portfolio['cash_balance'] - amount
        new_holdings = portfolio['holdings'].copy()
        
        if symbol in new_holdings:
            new_holdings[symbol] += quantity
        else:
            new_holdings[symbol] = quantity
        
        # Update portfolio in database
        self.portfolios_col.update_one(
            {'username': username, 'contest_id': contest_id},
            {
                '$set': {
                    'cash_balance': new_cash_balance,
                    'holdings': new_holdings,
                    'last_updated': datetime.now()
                }
            }
        )
        
        # Record transaction
        transaction = {
            'username': username,
            'contest_id': contest_id,
            'symbol': symbol,
            'type': 'buy',
            'quantity': quantity,
            'price': current_price,
            'amount': amount,
            'timestamp': datetime.now()
        }
        self.transactions_col.insert_one(transaction)
        
        logger.info(f"{username} bought {quantity} shares of {symbol} for ₹{amount}")
        return True, "Stock purchased successfully"
    
    def sell_stock(self, username, contest_id, symbol, quantity):
        """Sell stocks"""
        # Get current stock price
        stock = self.stock_service.get_stock_by_symbol(symbol)
        if not stock:
            return False, "Stock not found"
        
        current_price = stock['current_price']
        amount = quantity * current_price
        
        # Get user's portfolio
        portfolio = self.portfolios_col.find_one({
            'username': username,
            'contest_id': contest_id
        })
        
        if not portfolio:
            return False, "Portfolio not found"
        
        # Check if user has enough shares
        if symbol not in portfolio['holdings'] or portfolio['holdings'][symbol] < quantity:
            return False, "Insufficient shares"
        
        # Update portfolio
        new_cash_balance = portfolio['cash_balance'] + amount
        new_holdings = portfolio['holdings'].copy()
        new_holdings[symbol] -= quantity
        
        if new_holdings[symbol] <= 0:
            del new_holdings[symbol]
        
        # Update portfolio in database
        self.portfolios_col.update_one(
            {'username': username, 'contest_id': contest_id},
            {
                '$set': {
                    'cash_balance': new_cash_balance,
                    'holdings': new_holdings,
                    'last_updated': datetime.now()
                }
            }
        )
        
        # Record transaction
        transaction = {
            'username': username,
            'contest_id': contest_id,
            'symbol': symbol,
            'type': 'sell',
            'quantity': quantity,
            'price': current_price,
            'amount': amount,
            'timestamp': datetime.now()
        }
        self.transactions_col.insert_one(transaction)
        
        logger.info(f"{username} sold {quantity} shares of {symbol} for ₹{amount}")
        return True, "Stock sold successfully"
    
    def update_portfolio_value(self, username, contest_id):
        """Update portfolio value based on current stock prices"""
        portfolio = self.portfolios_col.find_one({
            'username': username,
            'contest_id': contest_id
        })
        
        if not portfolio:
            return False
        
        total_value = portfolio['cash_balance']
        
        for symbol, quantity in portfolio['holdings'].items():
            stock = self.stock_service.get_stock_by_symbol(symbol)
            if stock:
                total_value += quantity * stock['current_price']
        
        profit = total_value - portfolio['initial_amount']
        profit_percent = (profit / portfolio['initial_amount']) * 100
        
        self.portfolios_col.update_one(
            {'username': username, 'contest_id': contest_id},
            {
                '$set': {
                    'current_value': total_value,
                    'total_profit': profit,
                    'profit_percent': profit_percent,
                    'last_updated': datetime.now()
                }
            }
        )
        
        return True
    
    def get_portfolio(self, username, contest_id):
        """Get portfolio details"""
        portfolio = self.portfolios_col.find_one({
            'username': username,
            'contest_id': contest_id
        })
        
        if not portfolio:
            return None
        
        # Get detailed holdings with current prices
        holdings_details = []
        for symbol, quantity in portfolio['holdings'].items():
            stock = self.stock_service.get_stock_by_symbol(symbol)
            if stock:
                current_value = quantity * stock['current_price']
                holdings_details.append({
                    'symbol': symbol,
                    'name': stock['name'],
                    'quantity': quantity,
                    'current_price': stock['current_price'],
                    'current_value': current_value,
                    'change_percent': stock['change_percent']
                })
        
        portfolio['holdings_details'] = holdings_details
        return portfolio
    
    def get_transactions(self, username, contest_id):
        """Get transaction history for a portfolio"""
        transactions = list(self.transactions_col.find({
            'username': username,
            'contest_id': contest_id
        }).sort('timestamp', -1))
        
        return transactions
    
    def calculate_portfolio_score(self, username, contest_id):
        """Calculate portfolio score based on our scoring formula"""
        portfolio = self.get_portfolio(username, contest_id)
        if not portfolio:
            return 0
        
        # Base profit points
        profit_points = portfolio['total_profit'] * 10
        
        # Diversification bonus
        num_stocks = len(portfolio['holdings'])
        diversification_bonus = num_stocks * 50
        
        # Sector diversity (simplified - would need sector data)
        sector_diversity = min(num_stocks, 10) * 100
        
        # Risk management bonus
        profitable_stocks = 0
        losing_stocks = 0
        
        for holding in portfolio['holdings_details']:
            if holding['current_value'] > 0:  # Simplified check
                profitable_stocks += 1
            else:
                losing_stocks += 1
        
        risk_bonus = (profitable_stocks * 200) - (losing_stocks * 100)
        
        # Momentum bonus (simplified)
        momentum_bonus = 500 if portfolio['profit_percent'] > 20 else 0
        
        total_score = profit_points + diversification_bonus + sector_diversity + risk_bonus + momentum_bonus
        
        return total_score
