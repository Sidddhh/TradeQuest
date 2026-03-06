from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from pymongo import MongoClient
from datetime import datetime
from backend.chatbot import get_chatbot_response
from backend.stock_service import StockService
from backend.portfolio_service import PortfolioService
from bson import ObjectId
from config import DATA_PROVIDER
from datetime import datetime, timedelta
from collections import defaultdict

# ========================
# Flask App Setup
# ========================
app = Flask(__name__)
app.secret_key = "supersecretkey"  # Needed for sessions

# ========================
# MongoDB Setup (LOCAL)
# ========================


client = MongoClient("mongodb://localhost:27017/")
db = client["tradequest"]          # Database
players_col = db["players"]        # Players collection
contests_col = db["contests"]      # Contests collection

# Optional safety check
client.admin.command("ping")
print("✅ Connected to local MongoDB")


# Initialize services
stock_service = StockService(db)
portfolio_service = PortfolioService(db, stock_service)

# Predefined Admin Credentials (hardcoded for now)
ADMIN_CREDENTIALS = {
    "username": "admin",
    "password": "admin123"
}

# ========================
# Routes
# ========================

# Home route → landing page
@app.route('/')
def home():
    if session.get('user') == 'admin':
        return redirect(url_for('dashboard_admin'))
    if session.get('user') and session.get('user') != 'admin':
        return redirect(url_for('dashboard_user'))
    return render_template('index.html')


@app.route('/home')
def go_home():
    if session.get('user') == 'admin':
        return redirect(url_for('dashboard_admin'))
    if session.get('user') and session.get('user') != 'admin':
        return redirect(url_for('dashboard_user'))
    return redirect(url_for('home'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == "POST":
        role = request.form.get("role")
        username = request.form.get("username")
        password = request.form.get("password")

        # Admin login
        if role == "admin":
            if username == ADMIN_CREDENTIALS["username"] and password == ADMIN_CREDENTIALS["password"]:
                session['user'] = "admin"
                return redirect(url_for("dashboard_admin"))
            else:
                flash("Invalid Admin Credentials", "danger")

        # Player login
        elif role == "player":
            player = players_col.find_one({"username": username, "password": password})
            if player:
                session['user'] = player["username"]
                return redirect(url_for("dashboard_user"))
            flash("Invalid Player Credentials", "danger")

    return render_template('login.html')


# ----------- SIGNUP (Players only) -----------
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        # Check if player already exists
        if players_col.find_one({"username": username}):
            flash("Username already exists!", "warning")
            return redirect(url_for("signup"))

        # Insert new player with default wallet = 10000
        players_col.insert_one({
            "username": username,
            "password": password,
            "wallet": 10000,
            "email": ""  # optional, can extend later
        })

        flash("Signup successful! Please login.", "success")
        return redirect(url_for("login"))

    return render_template('signup.html')


# ----------- DASHBOARDS -----------
@app.route('/admin/dashboard')
def dashboard_admin():
    if session.get("user") != "admin":
        return redirect(url_for("login"))

    # 🔹 1. Get all players (exclude _id)
    players = list(players_col.find({}, {"_id": 0}))

    # 🔹 2. Players Pie Chart Data
    total_players = players_col.count_documents({})
    active_players = players_col.count_documents({"status": "active"})
    banned_players = players_col.count_documents({"banned": True})
    inactive_players = total_players - active_players

    players_data = {
        "labels": ["Active", "Inactive", "Banned"],
        "values": [
            int(active_players),
            int(inactive_players),
            int(banned_players)
        ],
        "colors": ["#00ff9d", "#ff4d4d", "#64748b"]
    }

    # 🔹 3. Contest Participation (Last 30 Days)
    today = datetime.utcnow().date()
    participation = defaultdict(int)

    start_limit = datetime.combine(
        today - timedelta(days=30),
        datetime.min.time()
    )

    for entry in contests_col.find():
        start_time = entry.get("start_time")

        # Only process valid datetime entries
        if isinstance(start_time, datetime) and start_time >= start_limit:
            participation[start_time.date()] += 1

    labels = []
    values = []

    for day in range(29, -1, -1):
        date_obj = today - timedelta(days=day)
        labels.append(date_obj.strftime('%b %d'))
        values.append(int(participation.get(date_obj, 0)))

    contests_data = {
        "labels": labels,
        "values": values
    }

    # 🔹 4. Render Template
    return render_template(
        "dashboard_admin.html",
        players=players,
        players_data=players_data,
        contests_data=contests_data
    )

    

@app.route('/create_contest', methods=['POST'])
def create_contest():
    if session.get("user") != "admin":
        return redirect(url_for("login"))

    title = request.form.get("title")
    subtitle = request.form.get("subtitle")
    entry_fee = int(request.form.get("entry_fee"))
    capacity = int(request.form.get("capacity"))
    num_winners = int(request.form.get("num_winners"))
    custom_prizes = request.form.getlist("custom_prizes")
    custom_prizes = [int(p) for p in custom_prizes if p.strip() != ""]

    start_time = datetime.fromisoformat(request.form.get("start_time"))
    end_time = datetime.fromisoformat(request.form.get("end_time"))

    contest = {
        "title": title,
        "subtitle": subtitle,
        "entry_fee": entry_fee,
        "capacity": capacity,
        "num_winners": num_winners,
        "custom_prizes": custom_prizes,  # can be empty
        "start_time": start_time,
        "end_time": end_time,
        "players_joined": [],
        "status": "upcoming"
    }

    contests_col.insert_one(contest)

    flash("Contest created successfully!", "success")
    return redirect(url_for("dashboard_admin"))


@app.route('/player/dashboard')
def dashboard_user():
    if session.get("user") and session.get("user") != "admin":
        player = players_col.find_one({"username": session["user"]})

        # 🟢 Ensure wallet exists and is persisted with a default of 10000
        wallet = None
        if player:
            wallet = player.get("wallet")
            if wallet is None:
                players_col.update_one({"_id": player["_id"]}, {"$set": {"wallet": 10000}})
                wallet = 10000
        else:
            return redirect(url_for("login"))

        try:
            wallet = int(wallet)
        except Exception:
            wallet = 10000

        contests = list(contests_col.find())

        return render_template(
            "dashboard_user.html",
            user=session['user'],
            wallet=wallet,
            contests=contests
        )
    else:
        return redirect(url_for("login"))


# ----------- OTHER PAGES -----------
@app.route('/contests')
def contest_list():
    return render_template('contest_list.html')  # To design later


@app.route('/my_contests')
def my_contests():
    if not session.get('user') or session.get('user') == 'admin':
        return redirect(url_for('login'))
    
    username = session['user']
    now = datetime.now()
    
    # Get all contests the user has joined
    all_contests = list(contests_col.find({"players_joined": username}))
    
    # Categorize contests
    upcoming = []
    ongoing = []
    completed = []
    
    for contest in all_contests:
        start_time = contest.get('start_time', now)
        end_time = contest.get('end_time', now)
        
        if now < start_time:
            upcoming.append(contest)
        elif now < end_time:
            ongoing.append(contest)
        else:
            completed.append(contest)
    
    return render_template('my_contests.html', 
                         upcoming=upcoming, 
                         ongoing=ongoing, 
                         completed=completed)

@app.route('/leaderboard')
def leaderboard():
    return render_template('leaderboard.html')  # To design later

@app.route('/chatbot', methods=['GET', 'POST'])
def chatbot():
    if request.method == 'POST':
        # Handle popup + any future AJAX calls
        data = request.get_json(silent=True) or {}
        message = data.get('message', '').strip()

        if not message:
            return jsonify({"response": "Please type something..."}), 400

        # ← Your actual chatbot logic here
        # Example placeholder (replace with real response generation):
        reply = f"You asked: **{message}**. I'm your TradeQuest AI assistant!"

        # If you already have a function:
        # reply = get_chatbot_response(message)

        return jsonify({"response": reply})

    # GET → show full chatbot.html page
    return render_template('chatbot.html')

# Chatbot API
@app.route('/api/chat', methods=['POST'])
def api_chat():
    data = request.get_json(silent=True) or {}
    message = data.get('message', '')
    if not isinstance(message, str) or not message.strip():
        return jsonify({"reply": "Please enter a message."}), 400
    result = get_chatbot_response(message)
    return jsonify(result)


# Profile update
@app.route('/api/profile/update', methods=['POST'])
def update_profile():
    if not session.get('user') or session.get('user') == 'admin':
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    allowed_fields = {"email", "full_name", "city", "state", "country", "phone", "bio"}
    update = {k: (v or "") for k, v in data.items() if k in allowed_fields}
    if not update:
        return jsonify({"ok": True})
    players_col.update_one({"username": session['user']}, {"$set": update})
    return jsonify({"ok": True})


# Account deletion
@app.route('/api/profile/delete', methods=['POST'])
def delete_account():
    if not session.get('user') or session.get('user') == 'admin':
        return jsonify({"error": "Unauthorized"}), 401
    username = session['user']
    players_col.delete_one({"username": username})
    session.clear()
    return jsonify({"ok": True, "redirect": url_for('home')})

@app.route('/profile')
def profile():
    if session.get("user"):
        player = players_col.find_one({"username": session['user']}) or {}
        profile_data = {
            "email": player.get("email", ""),
            "full_name": player.get("full_name", ""),
            "city": player.get("city", ""),
            "state": player.get("state", ""),
            "country": player.get("country", ""),
            "phone": player.get("phone", ""),
            "bio": player.get("bio", "")
        }
        return render_template("profile.html", user=session['user'], profile=profile_data)
    return redirect(url_for("login"))


# Admin view of any player profile
@app.route('/admin/user/<username>', endpoint='admin_view_user')
def admin_view_user(username):
    if session.get('user') != 'admin':
        return redirect(url_for('login'))
    player = players_col.find_one({"username": username}) or {}
    profile_data = {
        "username": username,
        "email": player.get("email", ""),
        "full_name": player.get("full_name", ""),
        "city": player.get("city", ""),
        "state": player.get("state", ""),
        "country": player.get("country", ""),
        "phone": player.get("phone", ""),
        "bio": player.get("bio", ""),
        "wallet": player.get("wallet", 10000)
    }
    return render_template('admin_user_profile.html', p=profile_data)


# Join contest
@app.route('/join_contest/<contest_id>', methods=['POST'])
def join_contest(contest_id):
    if not session.get('user') or session.get('user') == 'admin':
        return redirect(url_for('login'))
    
    username = session['user']
    player = players_col.find_one({"username": username})
    if not player:
        return redirect(url_for('login'))
    
    contest = contests_col.find_one({"_id": ObjectId(contest_id)})
    if not contest:
        flash("Contest not found", "error")
        return redirect(url_for('dashboard_user'))
    
    # Check if already joined
    if username in contest.get('players_joined', []):
        flash("You're already in this contest", "warning")
        return redirect(url_for('dashboard_user'))
    
    # Check entry fee
    entry_fee = contest.get('entry_fee', 0)
    if player.get('wallet', 0) < entry_fee:
        flash("Insufficient balance", "error")
        return redirect(url_for('dashboard_user'))
    
    # Deduct entry fee and join contest
    players_col.update_one(
        {"username": username},
        {"$inc": {"wallet": -entry_fee}}
    )
    
    contests_col.update_one(
        {"_id": ObjectId(contest_id)},
        {"$push": {"players_joined": username}}
    )
    
    # Create portfolio for the user in this contest
    portfolio_service.create_portfolio(username, str(contest['_id']), entry_fee)
    
    flash(f"Successfully joined {contest['title']}!", "success")
    return redirect(url_for('dashboard_user'))


# Stock market routes
@app.route('/stocks')
def stocks_browser():
    """
    Stock Browser page.
    Accessible by both Admin and Players.
    """

    # 🔒 Only logged-in users allowed
    if not session.get('user'):
        return redirect(url_for('login'))

    # Get initial stock list from DB
    stocks = stock_service.get_stock_list(limit=50)

    # If DB empty, auto-initialize once (optional but useful)
    if not stocks:
        stock_service.initialize_stocks()
        stocks = stock_service.get_stock_list(limit=50)

    # Get distinct sectors for filter dropdown
    sectors = stock_service.stocks_col.distinct('sector')

    return render_template(
        'stocks.html',
        stocks=stocks,
        sectors=sectors
    )



@app.route('/api/stocks')
def api_stocks():
    """API endpoint for stock data"""
    sector = request.args.get('sector')
    search = request.args.get('search')
    limit = int(request.args.get('limit', 50))
    
    stocks = stock_service.get_stock_list(limit=limit, sector=sector)
    
    # Filter by search term
    if search:
        stocks = [s for s in stocks if search.lower() in s.get('name', '').lower() or search.lower() in s.get('symbol', '').lower()]
    
    # Convert ObjectId to string for JSON serialization
    for stock in stocks:
        stock['_id'] = str(stock['_id'])
        stock['last_updated'] = stock['last_updated'].isoformat()
    
    return jsonify(stocks)


@app.route('/api/stock/<symbol>')
def api_stock_detail(symbol):
    """Get detailed stock information"""
    stock = stock_service.get_stock_by_symbol(symbol)
    if not stock:
        return jsonify({"error": "Stock not found"}), 404
    
    # Get historical data
    historical_data = stock_service.get_historical_data(symbol, period="1mo")
    
    # Convert ObjectId and datetime for JSON serialization
    stock['_id'] = str(stock['_id'])
    stock['last_updated'] = stock['last_updated'].isoformat()
    
    return jsonify({
        'stock': stock,
        'historical_data': historical_data
    })


@app.route('/api/price/<symbol>')
def api_price(symbol):
    """Fast endpoint for current price polling (mock-friendly)."""
    stock = stock_service.get_stock_by_symbol(symbol)
    if not stock:
        # Try fetch on demand (useful for mock to generate)
        data = stock_service.fetch_stock_data(symbol)
        if not data:
            return jsonify({"error": "Stock not found"}), 404
        stock_service.stocks_col.update_one({'symbol': symbol}, {'$set': data}, upsert=True)
        stock = data
    # Optionally refresh price for mock every call
    if DATA_PROVIDER == 'mock':
        data = stock_service.fetch_stock_data(symbol)
        if data:
            stock_service.stocks_col.update_one({'symbol': symbol}, {'$set': data}, upsert=True)
            stock = data
    return jsonify({
        'symbol': symbol,
        'price': stock.get('current_price', 0),
        'change': stock.get('change', 0),
        'change_percent': stock.get('change_percent', 0),
        'last_updated': stock.get('last_updated').isoformat() if stock.get('last_updated') else None
    })


@app.route('/api/update-stocks', methods=['GET', 'POST'])
def api_update_stocks():
    """Update all stock prices (for admin or scheduled task)"""
    current_user = session.get('user')
    print(f"Current user in session: {current_user}")  # Debug log
    
    if current_user != 'admin':
        return jsonify({"error": "Unauthorized - Admin access required"}), 401
    
    try:
        updated_count = stock_service.update_all_stocks()
        return jsonify({"message": f"Updated {updated_count} stocks", "count": updated_count})
    except Exception as e:
        return jsonify({"error": f"Failed to update stocks: {str(e)}"}), 500


# ----------- LOGOUT -----------
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for("home"))

# ========================
# Run Flask App
# ========================
if __name__ == '__main__':
    app.run(debug=True, use_reloader=False)
