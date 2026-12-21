from flask import Flask, request, render_template, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
import redis
import uuid
import json
from datetime import datetime
import os

# Import your custom logger setup (with voting.log + errors.log)
from logger_setup import create_logger

# ===== Flask App Setup =====
app = Flask(__name__)
app.secret_key = "your_secret_key"

# Attach custom logger
app.logger = create_logger()

# ===== Redis Setup =====
redis_host = os.getenv("REDIS_HOST", "redis")   # default to service name 'redis'
redis_port = int(os.getenv("REDIS_PORT", 6379))

r = redis.Redis(host=redis_host, port=redis_port, decode_responses=True)

# ===== PostgreSQL Setup =====
# Use environment variable from docker-compose.yml
db_uri = os.getenv(
    "SQLALCHEMY_DATABASE_URI",
    "postgresql+psycopg2://myuser:mypass@db:5432/votesdb"  # fallback to service name 'db'
)

app.config['SQLALCHEMY_DATABASE_URI'] = db_uri
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# ===== SQLAlchemy Model =====
class Vote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(100), nullable=False)
    party = db.Column(db.String(50), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    # Voter details. Nullable in the database because votes cast before these
    # fields existed have no values; /vote requires them for every new vote.
    voter_name = db.Column(db.String(100))
    age = db.Column(db.Integer)
    locality = db.Column(db.String(100))

# Create tables at startup (works under `flask run` as well as `python app.py`)
with app.app_context():
    try:
        db.create_all()
    except (IntegrityError, ProgrammingError):
        pass  # The results app created the table at the same moment; nothing to do

    # create_all() never changes an existing table, so add the voter columns
    # to a "vote" table created by an older version of the app.
    if db.engine.dialect.name == "postgresql":
        try:
            db.session.execute(text(
                "ALTER TABLE vote "
                "ADD COLUMN IF NOT EXISTS voter_name VARCHAR(100), "
                "ADD COLUMN IF NOT EXISTS age INTEGER, "
                "ADD COLUMN IF NOT EXISTS locality VARCHAR(100)"
            ))
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Could not add voter columns to vote table: {e}", exc_info=True)

# ===== Voter Rules =====
MIN_AGE = 18    # Indian voting age
MAX_AGE = 120

def has_voted(user_id):
    """True if this visitor (browser session) already has a vote saved."""
    return db.session.query(Vote.id).filter_by(user_id=user_id).first() is not None

# ===== Homepage Route =====
@app.route("/", methods=["GET"])
def index():
    if "user_id" not in session:
        session["user_id"] = str(uuid.uuid4())
        app.logger.info(f"New user session created: {session['user_id']}")

    try:
        already_voted = has_voted(session["user_id"])
    except Exception as e:
        app.logger.error(f"Could not check vote status: {e}", exc_info=True)
        already_voted = False  # /vote checks again before saving

    # The party buttons are built in the browser by static/vote.js from
    # static/parties.json; the template only needs to know if voting is done.
    return render_template("index.html", has_voted=already_voted,
                           min_age=MIN_AGE, max_age=MAX_AGE)

# ===== Allowed Parties =====
# The buttons on the page come from static/parties.json, so the same file
# decides which party names /vote accepts. It is read on each vote so that
# edits to the file take effect without restarting the app.
PARTIES_FILE = os.path.join(app.static_folder, "parties.json")

def allowed_parties():
    with open(PARTIES_FILE, encoding="utf-8") as f:
        return {p["name"] for p in json.load(f)}

# ===== Voting Route =====
@app.route("/vote", methods=["POST"])
def vote():
    party = request.form.get("party", "").strip()

    # Reject missing or unknown party names with 400 (a client error)
    try:
        valid = allowed_parties()
    except (OSError, ValueError, KeyError) as e:
        app.logger.error(f"Cannot read {PARTIES_FILE}: {e}", exc_info=True)
        return jsonify({"error": "Party list unavailable"}), 500

    if party not in valid:
        app.logger.warning(f"Rejected vote for unknown party: {party!r}")
        return jsonify({"error": "Unknown party"}), 400

    # Voter details from the form on the page
    voter_name = request.form.get("name", "").strip()
    locality = request.form.get("locality", "").strip()
    age_text = request.form.get("age", "").strip()

    if not (2 <= len(voter_name) <= 100):
        return jsonify({"error": "Please enter your name (2 to 100 characters)."}), 400
    if not (2 <= len(locality) <= 100):
        return jsonify({"error": "Please enter your locality (2 to 100 characters)."}), 400
    try:
        age = int(age_text)
    except ValueError:
        return jsonify({"error": "Please enter your age as a number."}), 400
    if age < MIN_AGE:
        return jsonify({"error": f"You must be at least {MIN_AGE} years old to vote."}), 400
    if age > MAX_AGE:
        return jsonify({"error": "Please enter a valid age."}), 400

    user_id = session.get("user_id") or str(uuid.uuid4())
    session["user_id"] = user_id

    # One vote per visitor (identified by the browser session cookie)
    try:
        if has_voted(user_id):
            app.logger.warning(f"Rejected repeat vote | user={user_id}")
            return jsonify({"error": "You have already voted. Thank you!"}), 409
    except Exception as e:
        app.logger.error(f"Could not check vote status: {e}", exc_info=True)
        return jsonify({"error": "Failed to record vote"}), 500

    # 1. Save the vote to Postgres first. This is the permanent record.
    try:
        new_vote = Vote(user_id=user_id, party=party,
                        voter_name=voter_name, age=age, locality=locality)
        db.session.add(new_vote)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error saving vote to database: {e}", exc_info=True)
        return jsonify({"error": "Failed to record vote"}), 500

    # 2. Then update the Redis counters. The vote is already saved, so a
    #    Redis failure is logged but does not fail the request.
    try:
        r.incr(party)
        r.incr(f"user:{user_id}:votes")
    except redis.RedisError as e:
        app.logger.warning(f"Vote saved but Redis counter update failed: {e}")

    app.logger.info(f"Vote recorded | user={user_id} | party={party}")
    return jsonify({"status": "ok", "party": party})

# ===== App Entry Point =====
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    r.flushdb()

    app.logger.info("Voting app started on http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
