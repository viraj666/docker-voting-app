from flask import Flask, request, Response, render_template, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, ProgrammingError
from datetime import datetime
from functools import wraps
import os

# Import your custom logger setup
from logger_setup import create_logger

# ===== Flask App Setup =====
results_app = Flask(__name__)

# Configure SQLAlchemy database URI:
# - Read from environment variable (set in docker-compose.yml)
# - Fallback to default connection string pointing to Postgres service "db"
results_app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
    "SQLALCHEMY_DATABASE_URI",
    "postgresql+psycopg2://myuser:mypass@db:5432/votesdb"
)
results_app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(results_app)

# Attach custom logger (writes to voting.log + errors.log)
results_app.logger = create_logger()

# ===== SQLAlchemy Model =====
class Vote(db.Model):
    id = db.Column(db.Integer, primary_key=True)          # Unique ID for each vote
    user_id = db.Column(db.String(100), nullable=False)   # User identifier
    party = db.Column(db.String(50), nullable=False)      # Party chosen
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)  # When vote was cast
    # Voter details (kept in sync with the Vote model in app.py)
    voter_name = db.Column(db.String(100))
    age = db.Column(db.Integer)
    locality = db.Column(db.String(100))

# Option A: Ensure tables are created at app startup
with results_app.app_context():
    try:
        db.create_all()   # This will create the "vote" table if it doesn't exist
    except (IntegrityError, ProgrammingError):
        pass  # The voting app created the table at the same moment; nothing to do


# ---------------- Password Protection ----------------
USERNAME = os.getenv("ADMIN_USER", "admin")
PASSWORD = os.getenv("ADMIN_PASS", "admin")

def check_auth(username, password):
    """Check if provided username/password matches expected credentials."""
    return username == USERNAME and password == PASSWORD

def authenticate():
    """Return a 401 response prompting for login."""
    return Response(
        "Access denied. Please provide valid credentials.", 401,
        {"WWW-Authenticate": 'Basic realm="Login Required"'}
    )

def requires_auth(f):
    """Decorator to enforce basic authentication on routes."""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            results_app.logger.warning("Unauthorized access attempt to results route.")
            return authenticate()
        results_app.logger.info(f"Admin authenticated: {auth.username}")
        return f(*args, **kwargs)
    return decorated


# ---------------- Results Routes ----------------
@results_app.route("/results")
@requires_auth
def results():
    """Render the results page (frontend fetches JSON via /results-data)."""
    results_app.logger.debug("Results page rendered.")
    return render_template("results.html")


@results_app.route("/results-data")
@requires_auth
def results_data():
    """Return aggregated voting results as JSON (grouped by date and party)."""
    try:
        results = (
            db.session.query(
                func.date(Vote.timestamp).label("date"),
                Vote.party,
                func.count(Vote.id).label("count")
            )
            .group_by(func.date(Vote.timestamp), Vote.party)
            .order_by(func.date(Vote.timestamp).desc())
            .all()
        )

        data = {}
        for row in results:
            date_str = row.date.strftime("%Y-%m-%d")
            if date_str not in data:
                data[date_str] = {}
            data[date_str][row.party] = row.count

        results_app.logger.info("Results data fetched successfully.")
        return jsonify(data)

    except Exception as e:
        results_app.logger.error(f"Error fetching results data: {e}", exc_info=True)
        return jsonify({"error": "Failed to fetch results"}), 500


# ===== App Entry Point =====
if __name__ == "__main__":
    results_app.logger.info("Results app started on http://0.0.0.0:5001")
    results_app.run(host="0.0.0.0", port=5001, debug=True)
