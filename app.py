import json
import os
import uuid
import socket
import logging
import requests
import random
from datetime import datetime, timezone
from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
from prometheus_flask_exporter import PrometheusMetrics

load_dotenv()

app = Flask(__name__)
metrics = PrometheusMetrics(app)

logging.basicConfig(level=logging.INFO)

# ── CORS ─────────────────────────────────────────────────
CORS(app, resources={r"/api/*": {"origins": os.getenv("CORS_ORIGINS", "*")}})

# ── RATE LIMITING ────────────────────────────────────────
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per minute"],
    storage_uri="memory://",
)

# ── CONFIG (from .env) ──────────────────────────────────
RSYSLOG_HOST   = os.getenv("RSYSLOG_HOST", "localhost")
RSYSLOG_PORT   = int(os.getenv("RSYSLOG_PORT", 514))
SPORTSDB_BASE  = os.getenv("SPORTSDB_BASE", "https://www.thesportsdb.com/api/v1/json/3")
REDIS_HOST     = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT     = int(os.getenv("REDIS_PORT", 6379))

# League IDs on TheSportsDB
LEAGUES = {
    "Premier League": {"id": "4328", "country": "England",  "color": "#3B82F6"},
    "La Liga":        {"id": "4335", "country": "Spain",    "color": "#EF4444"},
    "Ligue 1":        {"id": "4334", "country": "France",   "color": "#8B5CF6"},
}

# Simulated session user
SESSION_USER_ID = f"user_{random.randint(1000, 9999)}"

# Allowed event fields and constraints
ALLOWED_ACTIONS = {"view", "favourite", "click"}
ALLOWED_IMPORTANCE = {"league", "cup", "friendly", "playoff"}
MAX_STRING_LEN = 200


def get_current_season() -> str:
    """Derive the current football season string (e.g. '2025-2026') from today's date."""
    now = datetime.now(timezone.utc)
    year = now.year
    # Football seasons typically start in August
    if now.month >= 8:
        return f"{year}-{year + 1}"
    else:
        return f"{year - 1}-{year}"


def sanitize_string(value: str, max_len: int = MAX_STRING_LEN) -> str:
    """Sanitize a string input: strip, truncate, remove control characters."""
    if not isinstance(value, str):
        return ""
    # Remove control characters and strip
    cleaned = "".join(ch for ch in value if ch.isprintable())
    return cleaned.strip()[:max_len]


# ── RSYSLOG ─────────────────────────────────────────────
def send_to_rsyslog(event: dict) -> bool:
    try:
        # Appending a newline here helps preserve JSON boundaries when forwarded to NiFi
        message = f"<14>{json.dumps(event)}\n"
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(2)
        sock.sendto(message.encode("utf-8"), (RSYSLOG_HOST, RSYSLOG_PORT))
        sock.close()
        app.logger.info(f"RSYSLOG SENT | {json.dumps(event)}")
        return True
    except Exception as e:
        app.logger.warning(f"Rsyslog unavailable: {e}")
        return False


# ── SPORTSDB API ─────────────────────────────────────────
def fetch_league_matches(league_id: str) -> list:
    """Fetch next upcoming matches for a league."""
    try:
        url = f"{SPORTSDB_BASE}/eventsnextleague.php?id={league_id}"
        r = requests.get(url, timeout=5)
        data = r.json()
        events = data.get("events") or []
        return events[:6]  # max 6 per league
    except Exception as e:
        app.logger.warning(f"SportsDB error for league {league_id}: {e}")
        return []


def fetch_past_league_matches(league_id: str) -> list:
    """Fetch past matches for a league."""
    try:
        url = f"{SPORTSDB_BASE}/eventspastleague.php?id={league_id}"
        r = requests.get(url, timeout=5)
        data = r.json()
        events = data.get("events") or []
        return events[-6:]
    except Exception as e:
        app.logger.warning(f"SportsDB past error for league {league_id}: {e}")
        return []


def fetch_league_table(league_id: str) -> list:
    """Fetch current league standings."""
    try:
        season = get_current_season()
        url = f"{SPORTSDB_BASE}/lookuptable.php?l={league_id}&s={season}"
        r = requests.get(url, timeout=5)
        data = r.json()
        table = data.get("table") or []
        return table[:5]  # top 5
    except Exception as e:
        app.logger.warning(f"SportsDB table error: {e}")
        return []


# ── ROUTES ───────────────────────────────────────────────
@app.route("/api/health")
def health_check():
    """Health-check endpoint for Docker / load balancers."""
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.1.0",
    })


@app.route("/")
def index():
    return render_template("index.html", user_id=SESSION_USER_ID)


@app.route("/api/matches")
def get_matches():
    """Return upcoming + past matches for all 3 leagues."""
    all_matches = {}
    for league_name, info in LEAGUES.items():
        upcoming = fetch_league_matches(info["id"])
        past     = fetch_past_league_matches(info["id"])
        all_matches[league_name] = {
            "upcoming": upcoming,
            "past":     past,
            "color":    info["color"],
            "country":  info["country"],
        }
    return jsonify(all_matches)


@app.route("/api/table/<league_name>")
def get_table(league_name):
    """Return league standings."""
    info = LEAGUES.get(league_name)
    if not info:
        return jsonify({"error": "League not found"}), 404
    table = fetch_league_table(info["id"])
    return jsonify({"table": table})


@app.route("/api/event", methods=["POST"])
@limiter.limit("30 per minute")
def log_event():
    """Receive a user interaction event, validate, log it and forward to Rsyslog."""
    data = request.get_json()
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload"}), 400

    # Validate and sanitize inputs
    action = sanitize_string(data.get("action", "view"))
    if action not in ALLOWED_ACTIONS:
        action = "view"

    match_importance = sanitize_string(data.get("matchImportance", "league"))
    if match_importance not in ALLOWED_IMPORTANCE:
        match_importance = "league"

    favorite_team = sanitize_string(data.get("favoriteTeam", ""))
    league_candidate = sanitize_string(data.get("leagueCandidate", ""))

    # Validate favoritePlayerIds is a list of strings (max 20)
    raw_player_ids = data.get("favoritePlayerIds", [])
    if not isinstance(raw_player_ids, list):
        raw_player_ids = []
    favorite_player_ids = [
        sanitize_string(str(pid), 50) for pid in raw_player_ids[:20]
    ]

    # Validate numeric metrics with bounds
    def clamp_float(val, lo, hi, default):
        try:
            v = float(val)
            return round(max(lo, min(hi, v)), 1)
        except (TypeError, ValueError):
            return default

    def clamp_int(val, lo, hi, default):
        try:
            v = int(val)
            return max(lo, min(hi, v))
        except (TypeError, ValueError):
            return default

    # Build the structured event
    event = {
        "eventId":           str(uuid.uuid4()),
        "userId":            sanitize_string(data.get("userId", SESSION_USER_ID), 50),
        "sessionId":         sanitize_string(data.get("sessionId", str(uuid.uuid4())), 50),
        "favoriteTeam":      favorite_team,
        "favoritePlayerIds": favorite_player_ids,
        "matchImportance":   match_importance,
        "metrics": {
            "possession":   clamp_float(data.get("possession"),   0, 100, round(random.uniform(40, 60), 1)),
            "shots":        clamp_int(data.get("shots"),          0, 100, random.randint(5, 20)),
            "pressing":     clamp_float(data.get("pressing"),     0, 20,  round(random.uniform(5, 10), 1)),
            "defenseIndex": clamp_float(data.get("defenseIndex"), 0, 20,  round(random.uniform(5, 10), 1)),
        },
        "leagueCandidate":   league_candidate,
        "timestamp":         datetime.now(timezone.utc).isoformat(),
        "source":            "sports-webapp",
        "action":            action,
    }

    # Log locally always
    app.logger.info(f"EVENT | {json.dumps(event)}")

    # Forward to Rsyslog
    rsyslog_ok = send_to_rsyslog(event)

    return jsonify({
        "status":   "ok",
        "event":    event,
        "rsyslog":  "sent ✅" if rsyslog_ok else "unavailable ⚠️"
    })


@app.route("/api/recommendations/<user_id>")
def get_recommendations(user_id):
    # Sanitize user_id
    user_id = sanitize_string(user_id, 50)

    try:
        import redis as redis_client
        r = redis_client.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
        reco_json = r.get(f"recommendation:{user_id}")
        if reco_json:
            reco = json.loads(reco_json)
            reco["source"] = "Spark ML → Kafka → Redis ✅"
            return jsonify(reco)
    except Exception as e:
        app.logger.warning(f"Redis unavailable: {e}")
        return jsonify({
            "userId":         user_id,
            "recommendation": random.choice(list(LEAGUES.keys())),
            "confidence":     round(random.uniform(0.65, 0.98), 2),
            "topFeatures":    ["favoriteTeam", "matchImportance", "possession"],
            "source":         "error — Redis not connected",
        })

    # Fallback if key missing
    return jsonify({
        "userId":         user_id,
        "recommendation": random.choice(list(LEAGUES.keys())),
        "confidence":     round(random.uniform(0.65, 0.98), 2),
        "topFeatures":    ["favoriteTeam"],
        "source":         "simulated — waiting for Spark ML ⏳",
    })

# ── RUN ──────────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "true").lower() == "true"
    
    # Enable Prometheus metrics even in debug mode
    os.environ["DEBUG_METRICS"] = "1"
    
    print(f"\n  ⚽  Sports League Recommendation App")
    print(f"  🌐  http://localhost:{port}")
    print(f"  👤  Session user: {SESSION_USER_ID}")
    print(f"  📋  Rsyslog → {RSYSLOG_HOST}:{RSYSLOG_PORT}\n")
    app.run(host="0.0.0.0", debug=debug, port=port)
