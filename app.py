from flask import Flask, request, render_template, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError, ProgrammingError
import redis
import uuid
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

# Create tables at startup (works under `flask run` as well as `python app.py`)
with app.app_context():
    try:
        db.create_all()
    except (IntegrityError, ProgrammingError):
        pass  # The results app created the table at the same moment; nothing to do

# ===== Homepage Route =====
@app.route("/", methods=["GET"])
def index():
    if "user_id" not in session:
        session["user_id"] = str(uuid.uuid4())
        app.logger.info(f"New user session created: {session['user_id']}")

    user_key = f"user:{session['user_id']}:votes"

    bjp = int(r.get("BJP") or 0)
    congress = int(r.get("Congress") or 0)
    shiv = int(r.get("ShivSena") or 0)
    cpi = int(r.get("CPI_CPM") or 0)
    user_votes = int(r.get(user_key) or 0)

    app.logger.debug(
        f"Homepage loaded | user={session['user_id']} | votes={user_votes}"
    )

    return render_template("index.html",
                           bjp=bjp, congress=congress,
                           shiv=shiv, cpi=cpi,
                           user_votes=user_votes)

# ===== Voting Route =====
@app.route("/vote", methods=["POST"])
def vote():
    try:
        party = request.form["party"]
        user_id = session.get("user_id", str(uuid.uuid4()))
        session["user_id"] = user_id
        user_key = f"user:{user_id}:votes"

        # Update Redis counters
        r.incr(party)
        r.incr(user_key)

        # Save vote to Postgres
        vote = Vote(user_id=user_id, party=party)
        db.session.add(vote)
        db.session.commit()

        app.logger.info(f"Vote recorded | user={user_id} | party={party}")

        return jsonify({
            "bjp": int(r.get("BJP") or 0),
            "congress": int(r.get("Congress") or 0),
            "shiv": int(r.get("ShivSena") or 0),
            "cpi": int(r.get("CPI_CPM") or 0),
            "user_votes": int(r.get(user_key) or 0)
        })

    except Exception as e:
        app.logger.error(f"Error recording vote: {e}", exc_info=True)
        return jsonify({"error": "Failed to record vote"}), 500

# ===== App Entry Point =====
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    r.flushdb()

    app.logger.info("Voting app started on http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
