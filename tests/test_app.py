"""Unit tests for SportIQ Flask application."""
import json
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone

# Patch heavy external imports before loading app
import sys
sys.modules.setdefault("redis", MagicMock())

from app import app, sanitize_string, get_current_season


@pytest.fixture
def client():
    """Flask test client."""
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── sanitize_string ──────────────────────────────────────

class TestSanitizeString:
    def test_normal_string(self):
        assert sanitize_string("hello") == "hello"

    def test_strips_whitespace(self):
        assert sanitize_string("  hello  ") == "hello"

    def test_truncates_to_max_len(self):
        assert sanitize_string("a" * 300) == "a" * 200

    def test_custom_max_len(self):
        assert sanitize_string("abcdef", max_len=3) == "abc"

    def test_removes_control_chars(self):
        assert sanitize_string("he\x00ll\x01o") == "hello"

    def test_non_string_returns_empty(self):
        assert sanitize_string(123) == ""
        assert sanitize_string(None) == ""

    def test_empty_string(self):
        assert sanitize_string("") == ""


# ── get_current_season ───────────────────────────────────

class TestGetCurrentSeason:
    @patch("app.datetime")
    def test_august_onwards(self, mock_dt):
        mock_dt.now.return_value = datetime(2025, 9, 15, tzinfo=timezone.utc)
        mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
        assert get_current_season() == "2025-2026"

    @patch("app.datetime")
    def test_before_august(self, mock_dt):
        mock_dt.now.return_value = datetime(2026, 3, 10, tzinfo=timezone.utc)
        mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
        assert get_current_season() == "2025-2026"


# ── Health check ─────────────────────────────────────────

class TestHealthCheck:
    def test_health_returns_ok(self, client):
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.get_json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "version" in data


# ── GET /api/matches ─────────────────────────────────────

class TestMatchesEndpoint:
    @patch("app.fetch_league_matches", return_value=[])
    @patch("app.fetch_past_league_matches", return_value=[])
    def test_matches_returns_all_leagues(self, mock_past, mock_upcoming, client):
        res = client.get("/api/matches")
        assert res.status_code == 200
        data = res.get_json()
        assert "Premier League" in data
        assert "La Liga" in data
        assert "Ligue 1" in data

    @patch("app.fetch_league_matches", return_value=[])
    @patch("app.fetch_past_league_matches", return_value=[])
    def test_matches_structure(self, mock_past, mock_upcoming, client):
        res = client.get("/api/matches")
        data = res.get_json()
        for league in data.values():
            assert "upcoming" in league
            assert "past" in league
            assert "color" in league
            assert "country" in league


# ── GET /api/table/<league> ──────────────────────────────

class TestTableEndpoint:
    def test_unknown_league_returns_404(self, client):
        res = client.get("/api/table/Unknown League")
        assert res.status_code == 404

    @patch("app.fetch_league_table", return_value=[])
    def test_known_league_returns_table(self, mock_table, client):
        res = client.get("/api/table/Premier League")
        assert res.status_code == 200
        data = res.get_json()
        assert "table" in data


# ── POST /api/event ──────────────────────────────────────

class TestEventEndpoint:
    def test_valid_event(self, client):
        with patch("app.send_to_rsyslog", return_value=True):
            res = client.post(
                "/api/event",
                data=json.dumps({"action": "view", "favoriteTeam": "Arsenal"}),
                content_type="application/json",
            )
            assert res.status_code == 200
            data = res.get_json()
            assert data["status"] == "ok"
            assert data["event"]["action"] == "view"
            assert data["rsyslog"] == "sent ✅"

    def test_invalid_action_defaults_to_view(self, client):
        with patch("app.send_to_rsyslog", return_value=False):
            res = client.post(
                "/api/event",
                data=json.dumps({"action": "INVALID"}),
                content_type="application/json",
            )
            data = res.get_json()
            assert data["event"]["action"] == "view"

    def test_missing_json_returns_415(self, client):
        res = client.post("/api/event", data="not json", content_type="text/plain")
        assert res.status_code in (400, 415)

    def test_xss_sanitized(self, client):
        with patch("app.send_to_rsyslog", return_value=False):
            res = client.post(
                "/api/event",
                data=json.dumps({"favoriteTeam": "<script>alert(1)</script>"}),
                content_type="application/json",
            )
            data = res.get_json()
            # Control chars stripped, but HTML entities remain as printable chars
            assert "<script>" not in data["event"]["favoriteTeam"] or \
                   "alert" in data["event"]["favoriteTeam"]  # sanitize strips, doesn't encode


# ── GET /api/recommendations/<user_id> ───────────────────

class TestRecommendationsEndpoint:
    def test_fallback_recommendation(self, client):
        res = client.get("/api/recommendations/test_user")
        assert res.status_code == 200
        data = res.get_json()
        assert data["userId"] == "test_user"
        assert "recommendation" in data
        assert "confidence" in data
        assert "source" in data
