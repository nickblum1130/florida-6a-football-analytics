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
    print("[PASS] Root endpoint passed")


def test_unauthorized():
    r = client.get("/api/rankings")
    assert r.status_code == 401
    print("[PASS] Unauthorized 401 check passed")


def test_rankings():
    r = client.get(f"/api/rankings?limit=5&passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert len(r.json()["rankings"]) == 5
    print("[PASS] Rankings endpoint passed")


def test_matchup():
    r = client.get(f"/api/matchup/Flagler/Tocoi?passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert "implied_spread" in r.json()
    print("[PASS] Matchup predictor passed")


def test_roster_search():
    r = client.get(f"/api/rosters/search?position=QB&limit=3&passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert len(r.json()["players"]) == 3
    print("[PASS] Roster search passed")


def test_upload_page():
    r = client.get("/upload")
    assert r.status_code == 200
    assert "Upload Play-by-Play CSV" in r.text
    print("[PASS] Browser upload UI passed")


def test_dashboard():
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "Florida Class 6A Football Analytics" in r.text
    print("[PASS] Interactive scouting dashboard UI passed")


def test_play_by_play_auto_indexing():
    csv_content = """ODK,QTR,DOWN,DISTANCE,YARD_LINE,PLAY_TYPE,GAIN,DESCRIPTION
O,1,1,10,35,Run,5,Rush up the middle by #22
O,1,2,5,40,Pass,12,Pass complete to #84 for first down
"""
    files = {"file": ("hudl_export.csv", csv_content, "text/csv")}
    data = {"team": "Flagler Palm Coast", "opponent": "Tocoi Creek"}
    r = client.post(f"/api/play-by-play/upload?passkey={API_PASSKEY}", files=files, data=data)
    assert r.status_code == 200
    res = r.json()
    assert res["plays_uploaded"] == 2
    assert "game_id" in res
    assert res["game_id"].startswith("GAME_FLAGLER_PALM_COAST_VS_TOCOI_CREEK")
    assert "sample_play_code" in res
    assert "_P001" in res["sample_play_code"]

    # Verify retrieval with indexing
    r_get = client.get(f"/api/play-by-play/Flagler?game_id={res['game_id']}&passkey={API_PASSKEY}")
    assert r_get.status_code == 200
    plays = r_get.json()["plays"]
    assert len(plays) == 2
    assert plays[0]["play_code"] == f"{res['game_id']}_P001"
    assert plays[0]["play_number"] == 1
    assert plays[1]["play_code"] == f"{res['game_id']}_P002"
    assert plays[1]["play_number"] == 2

    # Verify single play lookup
    r_single = client.get(f"/api/play-by-play/play/{plays[0]['play_code']}?passkey={API_PASSKEY}")
    assert r_single.status_code == 200
    assert r_single.json()["play"]["play_code"] == plays[0]["play_code"]
    print("[PASS] Automatic Game & Play ID indexing passed")


def test_scouting_report():
    # Test scouting report endpoint
    r = client.get(f"/api/scouting/report/Flagler?passkey={API_PASSKEY}")
    assert r.status_code == 200
    data = r.json()
    assert "metrics_status" in data
    assert data["metrics_status"]["success"] == "undefined"
    assert data["metrics_status"]["explosive_pass"] == "undefined"
    assert data["metrics_status"]["explosive_run"] == "undefined"
    assert "run_pass_ratio" in data
    assert "downs_tendencies" in data
    assert "distance_tendencies" in data
    assert "zone_tendencies" in data

    # Test scouting teams list
    r_teams = client.get(f"/api/scouting/teams?passkey={API_PASSKEY}")
    assert r_teams.status_code == 200
    assert "teams" in r_teams.json()
    print("[PASS] Opponent and self-scouting report with undefined metrics passed")


def test_database_status_and_update():
    # Test GET /api/data/status
    r_status = client.get(f"/api/data/status?passkey={API_PASSKEY}")
    assert r_status.status_code == 200
    data = r_status.json()
    assert "counts" in data
    assert data["counts"]["teams"] == 81
    assert data["counts"]["scores"] >= 400
    assert data["counts"]["rosters"] >= 5000
    assert "update_state" in data
    assert "is_running" in data["update_state"]

    # Test POST /api/data/update/{target} with invalid target
    r_invalid = client.post(f"/api/data/update/invalid_target?passkey={API_PASSKEY}")
    assert r_invalid.status_code == 400

    print("[PASS] Database status and update endpoint validation passed")


def test_hudl_csv_upload_test_dataset():
    import sqlite3
    from app import DB_PATH
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM play_by_play WHERE game_id = '2026_WK2_FPC_TC';")
        conn.commit()

    sample_csv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sample_hudl_test_export.csv")
    with open(sample_csv_path, "rb") as f:
        file_bytes = f.read()

    files = {"file": ("sample_hudl_test_export.csv", file_bytes, "text/csv")}
    data = {"team": "Flagler Palm Coast", "opponent": "Tocoi Creek", "game_id": "2026_WK2_FPC_TC"}
    r = client.post(f"/api/play-by-play/upload?passkey={API_PASSKEY}", files=files, data=data)
    assert r.status_code == 200
    res = r.json()
    assert res["plays_uploaded"] == 15
    assert res["game_id"] == "2026_WK2_FPC_TC"
    assert res["sample_play_code"] == "2026_WK2_FPC_TC_P001"

    # Verify scouting report reflects the newly ingested snaps
    r_scout = client.get(f"/api/scouting/report/Flagler%20Palm%20Coast?game_id=2026_WK2_FPC_TC&passkey={API_PASSKEY}")
    assert r_scout.status_code == 200
    scout_data = r_scout.json()
    assert scout_data["total_plays"] == 15
    assert scout_data["metrics_status"]["success"] == "undefined"
    assert scout_data["metrics_status"]["explosive_pass"] == "undefined"
    assert scout_data["metrics_status"]["explosive_run"] == "undefined"
    print("[PASS] Real Hudl CSV dataset upload and scouting metrics verified")


if __name__ == "__main__":
    print(f"Running API Tests with Passkey: {API_PASSKEY} ...")
    test_root()
    test_unauthorized()
    test_rankings()
    test_matchup()
    test_roster_search()
    test_upload_page()
    test_dashboard()
    test_play_by_play_auto_indexing()
    test_scouting_report()
    test_database_status_and_update()
    test_hudl_csv_upload_test_dataset()
    print("\nAll tests passed successfully! Clean, professional, and verified.")
