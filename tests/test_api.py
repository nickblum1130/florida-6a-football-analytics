"""
Unit test suite for Florida Class 6A Football Analytics API.
Run directly with: python3 tests/test_api.py
"""

import os
import sys

# Add parent directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app import app, API_PASSKEY

client = TestClient(app)


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    data = r.json()
    assert data["database_stats"]["teams_tracked"] == 81
    print("✓ Root endpoint passed")


def test_unauthorized():
    r = client.get("/api/rankings")
    assert r.status_code == 401
    print("✓ Unauthorized 401 check passed")


def test_rankings():
    r = client.get(f"/api/rankings?limit=5&passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert len(r.json()["rankings"]) == 5
    print("✓ Rankings endpoint passed")


def test_matchup():
    r = client.get(f"/api/matchup/Flagler/Tocoi?passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert "implied_spread" in r.json()
    print("✓ Matchup predictor passed")


def test_roster_search():
    r = client.get(f"/api/rosters/search?position=QB&limit=3&passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert len(r.json()["players"]) == 3
    print("✓ Roster search passed")


def test_upload_page():
    r = client.get("/upload")
    assert r.status_code == 200
    assert "Upload Play-by-Play CSV" in r.text
    print("✓ Browser upload UI passed")


def test_dashboard():
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "Florida Class 6A Football Analytics" in r.text
    print("✓ Interactive scouting dashboard UI passed")


if __name__ == "__main__":
    print(f"Running API Tests with Passkey: {API_PASSKEY} ...")
    test_root()
    test_unauthorized()
    test_rankings()
    test_matchup()
    test_roster_search()
    test_upload_page()
    test_dashboard()
    print("\nAll tests passed successfully! ✨")
