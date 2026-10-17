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
    rankings = r.json()["rankings"]
    assert len(rankings) == 5
    assert "mascot_url" in rankings[0]
    print("[PASS] Rankings endpoint with mascot_url passed")


def test_matchup():
    # Test Home vs Away vs Neutral
    r_home = client.get(f"/api/matchup/Flagler/Tocoi?venue=team_a_home&passkey={API_PASSKEY}")
    assert r_home.status_code == 200
    data_home = r_home.json()
    assert "implied_spread" in data_home
    assert "projected_scores" in data_home
    assert "win_probabilities" in data_home
    assert "model_breakdown" in data_home
    assert "series_history" in data_home
    assert data_home["model_breakdown"]["home_field_advantage_pts"] == 2.5
    assert data_home["team_a"]["mascot_url"] is not None

    r_away = client.get(f"/api/matchup/Flagler/Tocoi?venue=team_b_home&passkey={API_PASSKEY}")
    assert r_away.status_code == 200
    data_away = r_away.json()
    assert data_away["model_breakdown"]["home_field_advantage_pts"] == -2.5

    # Home spread minus Away spread should equal exactly 5.0 points of Home Field Advantage!
    hfa_diff = round(data_home["net_spread"] - data_away["net_spread"], 1)
    assert hfa_diff == 5.0, f"Expected 5.0 pts HFA differential, got {hfa_diff}"

    # Test multi-year series history for Flagler vs Spruce Creek
    r_sc = client.get(f"/api/matchup/Flagler/Spruce%20Creek?passkey={API_PASSKEY}")
    assert r_sc.status_code == 200
    data_sc = r_sc.json()
    assert data_sc["series_history"]["total_games"] >= 4
    assert "tied" in data_sc["series_history"]["summary"].lower() or "leads" in data_sc["series_history"]["summary"].lower()

    # Verify projected winner aligns with favored team and spread direction
    assert data_home["projected_scores"]["projected_winner"] == data_home["favored_team"]
    assert data_sc["projected_scores"]["projected_winner"] == data_sc["favored_team"]
    assert data_sc["favored_team"] == "Spruce Creek"
    assert data_sc["projected_scores"]["team_a_points"] < data_sc["projected_scores"]["team_b_points"]

    # Test GET /api/model/methodology documentation endpoint
    r_meth = client.get(f"/api/model/methodology?passkey={API_PASSKEY}")
    assert r_meth.status_code == 200
    meth_data = r_meth.json()
    assert "components" in meth_data
    assert "5_win_probability_logistic_model" in meth_data["components"]
    assert "6_projected_final_scores" in meth_data["components"]

    print("[PASS] Calibrated Matchup predictor with venue HFA, win probability, methodology docs, and multi-year series history passed")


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
    assert "tab-depth" in r.text
    assert "depthTeamSelector" in r.text
    assert "tactical-whiteboard-container" in r.text
    assert "depthCardsGrid" in r.text
    assert "Player ID" in r.text
    print("[PASS] Interactive scouting dashboard with Depth Chart & Formations UI passed")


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

    # Verify short_code formatting (e.g. 001_001)
    assert "sample_short_code" in res
    assert "game_code" in res
    assert plays[0]["short_code"] == f"{res['game_code']}_001"
    assert plays[1]["short_code"] == f"{res['game_code']}_002"

    # Verify single play lookup by legacy play_code
    r_single = client.get(f"/api/play-by-play/play/{plays[0]['play_code']}?passkey={API_PASSKEY}")
    assert r_single.status_code == 200
    assert r_single.json()["play"]["play_code"] == plays[0]["play_code"]

    # Verify single play lookup by clean short_code (001_001)
    r_short = client.get(f"/api/play-by-play/play/{plays[0]['short_code']}?passkey={API_PASSKEY}")
    assert r_short.status_code == 200
    assert r_short.json()["play"]["play_code"] == plays[0]["play_code"]
    assert r_short.json()["play"]["short_code"] == plays[0]["short_code"]

    # Verify human shorthand lookup (e.g. "1_1")
    g_num = int(res["game_code"])
    r_human = client.get(f"/api/play-by-play/play/{g_num}_1?passkey={API_PASSKEY}")
    assert r_human.status_code == 200
    assert r_human.json()["play"]["play_code"] == plays[0]["play_code"]

    print("[PASS] Automatic Game & Play ID indexing and short_code (001_001) passed")


def test_scouting_report():
    # Test scouting report endpoint
    r = client.get(f"/api/scouting/report/Flagler?passkey={API_PASSKEY}")
    assert r.status_code == 200
    data = r.json()
    assert "run_pass_ratio" in data
    assert "downs_tendencies" in data
    assert "yards_metrics" in data

    # Test scouting teams list
    r_teams = client.get(f"/api/scouting/teams?passkey={API_PASSKEY}")
    assert r_teams.status_code == 200
    assert "teams" in r_teams.json()
    print("[PASS] Opponent and self-scouting report with basic stats passed")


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
    assert "yards_metrics" in scout_data

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM play_by_play WHERE game_id = '2026_WK2_FPC_TC';")
        conn.commit()

    print("[PASS] Real Hudl CSV dataset upload and basic scouting stats verified")


def test_scouting_phase_flip():
    # Opponent Offense vs Opponent Defense for Matanzas
    r_opp_off = client.get(f"/api/scouting/report/Matanzas?phase=offense&mode=opponent&passkey={API_PASSKEY}")
    assert r_opp_off.status_code == 200
    d_off = r_opp_off.json()
    assert d_off["total_plays"] > 0
    assert "run_pass_ratio" in d_off

    r_opp_def = client.get(f"/api/scouting/report/Matanzas?phase=defense&mode=opponent&passkey={API_PASSKEY}")
    assert r_opp_def.status_code == 200
    d_def = r_opp_def.json()
    assert d_def["total_plays"] > 0
    assert "run_pass_ratio" in d_def

    # Self Scout Offense vs Self Scout Defense for Flagler Palm Coast
    r_self_off = client.get(f"/api/scouting/report/Flagler%20Palm%20Coast?phase=offense&mode=self&passkey={API_PASSKEY}")
    assert r_self_off.status_code == 200
    d_self_off = r_self_off.json()
    assert d_self_off["total_plays"] > 0

    r_self_def = client.get(f"/api/scouting/report/Flagler%20Palm%20Coast?phase=defense&mode=self&passkey={API_PASSKEY}")
    assert r_self_def.status_code == 200
    d_self_def = r_self_def.json()
    assert d_self_def["total_plays"] > 0
    print("[PASS] Scouting report phase flip (Offense/Defense for Opponent & Self) passed")


def test_fpc_schedule_and_upcoming():
    # 2026 Season (Current Season Default)
    r = client.get(f"/api/team/Flagler%20Palm%20Coast/schedule?season=2026&passkey={API_PASSKEY}")
    assert r.status_code == 200
    data = r.json()
    assert "schedule" in data
    assert data["season"] == "2026"
    assert "available_seasons" in data
    assert "2026" in data["available_seasons"]
    assert "2024" in data["available_seasons"]
    assert len(data["schedule"]) >= 10

    # Verify upcoming games exist in schedule
    sched_text = " ".join([f"{g.get('home_team')} vs {g.get('away_team')}" for g in data["schedule"]])
    assert "Creekside" in sched_text
    assert "Atlantic Coast" in sched_text
    assert "Orange Park" in sched_text

    # Historical Season (e.g. 2024)
    r_2024 = client.get(f"/api/team/Flagler%20Palm%20Coast/schedule?season=2024&passkey={API_PASSKEY}")
    assert r_2024.status_code == 200
    d_2024 = r_2024.json()
    assert d_2024["season"] == "2024"
    assert len(d_2024["schedule"]) > 0

    print("[PASS] Flagler Palm Coast schedule with current 2026 and historical seasons verified")


def test_export_scouting_report():
    # 1. Export with film
    r = client.get(f"/api/scouting/export-report?team_name=Matanzas&season=2026&phase=offense&mode=opponent&passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Content-Disposition" in r.headers
    assert "attachment" in r.headers["Content-Disposition"]
    html_text = r.text

    # Verify report contains coaching tables and visual charts
    assert "Coaching Report" in html_text or "COACHING" in html_text.upper()
    assert "Tendency by Down" in html_text
    assert "Yards Per Play (YPP)" in html_text

    # Verify that raw play-by-play data is omitted as per user instructions
    assert "Evaluated Situational Snaps" not in html_text

    # 2. Export with 0 film (Pre-Game Planning Briefing Template)
    r_zero = client.get(f"/api/scouting/export-report?team_name=Spruce%20Creek&season=2026&phase=defense&mode=opponent&passkey={API_PASSKEY}")
    assert r_zero.status_code == 200
    assert "text/html" in r_zero.headers["content-type"]
    assert "Pending Film Ingestion" in r_zero.text
    assert "game-planning briefing template" in r_zero.text
    print("[PASS] Export coaching report HTML endpoint with multi-season and zero-snap templates verified")


def test_game_progress_bars():
    # Verify that get_team_plays returns game_summaries for progress bars
    r = client.get(f"/api/play-by-play/Flagler?passkey={API_PASSKEY}")
    assert r.status_code == 200
    data = r.json()
    assert "game_summaries" in data
    summaries = data["game_summaries"]
    assert len(summaries) > 0
    s = summaries[0]
    assert "game_id" in s
    assert "run_pct" in s
    assert "pass_pct" in s
    assert "avg_gain" in s
    assert s["run_pct"] + s["pass_pct"] == 100.0 or s["total_plays"] == 0
    print("[PASS] Play-by-play game summaries and progress bar metrics verified")


def test_export_scouting_pdf():
    # Verify export-pdf endpoint returns 200 with PDF content or fallback
    r = client.get(f"/api/scouting/export-pdf?team_name=Spruce%20Creek&season=2026&passkey={API_PASSKEY}")
    assert r.status_code == 200
    assert ("application/pdf" in r.headers.get("content-type", "") or "text/html" in r.headers.get("content-type", ""))
    assert len(r.content) > 1000
    print("[PASS] Export coaching dossier PDF endpoint verified")


def test_player_participation_and_snap_counts():
    # 1. Test get participation plays for test game
    r_plays = client.get(f"/api/participation/plays?team=Flagler%20Palm%20Coast&game_id=2026_WK1_FPC_MAT&passkey={API_PASSKEY}")
    assert r_plays.status_code == 200
    plays_data = r_plays.json()
    assert plays_data["total_plays"] == 5
    plays = plays_data["plays"]
    p1 = plays[0]
    p2 = plays[1]
    assert "short_code" in p1
    assert "_" in p1["short_code"]

    # Verify participation games returns game_number and game_code
    r_games = client.get(f"/api/participation/games?team=Flagler%20Palm%20Coast&passkey={API_PASSKEY}")
    assert r_games.status_code == 200
    games_list = r_games.json()["games"]
    assert len(games_list) > 0
    assert "game_code" in games_list[0]
    assert "Game " in games_list[0]["display_name"]

    # 2. Add player participation for Play 1 using clean short_code (e.g. 001_001)
    p1_players = [
        {"player_name": "Alex Roberts", "jersey_number": "6", "position": "QB"},
        {"player_name": "Troy Reddin", "jersey_number": "2", "position": "RB"},
        {"player_name": "Stephen Bisulca", "jersey_number": "8", "position": "TE"},
    ]
    r_set = client.post(
        f"/api/play-by-play/play/{p1['short_code']}/participation?passkey={API_PASSKEY}",
        json={"players": p1_players, "team": "Flagler Palm Coast"}
    )
    assert r_set.status_code == 200
    res_set = r_set.json()
    assert res_set["status"] == "success"
    assert res_set["total_players"] == 3
    assert len(res_set["players"]) == 3
    assert res_set["short_code"] == p1["short_code"]

    # Verify single play participation get via short_code
    r_single = client.get(f"/api/play-by-play/play/{p1['short_code']}/participation?passkey={API_PASSKEY}")
    assert r_single.status_code == 200
    assert r_single.json()["total_players"] == 3
    assert r_single.json()["short_code"] == p1["short_code"]

    # 3. Test copy participation from Play 1 to Play 2
    r_copy = client.post(
        f"/api/play-by-play/play/{p2['play_code']}/participation/copy-from/{p1['play_code']}?passkey={API_PASSKEY}"
    )
    assert r_copy.status_code == 200
    res_copy = r_copy.json()
    assert res_copy["status"] == "success"
    assert res_copy["count"] == 3

    # 4. Test batch participation for plays 3, 4, 5
    batch_ids = [plays[2]["play_id"], plays[3]["play_id"], plays[4]["play_id"]]
    batch_players = [
        {"player_name": "Alex Roberts", "jersey_number": "6", "position": "QB"},
        {"player_name": "Mathias Parker", "jersey_number": "0", "position": "DE"},
    ]
    r_batch = client.post(
        f"/api/play-by-play/batch-participation?passkey={API_PASSKEY}",
        json={"play_ids": batch_ids, "players": batch_players, "team": "Flagler Palm Coast"}
    )
    assert r_batch.status_code == 200
    assert r_batch.json()["plays_updated"] == 3

    # 5. Test participation games progress tracking
    r_games = client.get(f"/api/participation/games?team=Flagler&passkey={API_PASSKEY}")
    assert r_games.status_code == 200
    games = r_games.json()["games"]
    fpc_game = next((g for g in games if g["game_id"] == "2026_WK1_FPC_MAT"), None)
    assert fpc_game is not None
    assert fpc_game["logged_plays"] == 5
    assert fpc_game["pct_logged"] == 100.0

    # 6. Test computed snap counts
    r_snaps = client.get(f"/api/snap-counts/Flagler%20Palm%20Coast?game_id=2026_WK1_FPC_MAT&passkey={API_PASSKEY}")
    assert r_snaps.status_code == 200
    snap_data = r_snaps.json()
    summary = snap_data["summary"]
    assert summary["total_plays"] == 5
    assert summary["offense_plays"] == 3  # Plays 1, 2, 5 are O
    assert summary["defense_plays"] == 2  # Plays 3, 4 are D

    players_snaps = snap_data["player_counts"]
    # Alex Roberts was on all 5 plays
    alex = next(p for p in players_snaps if p["player_name"] == "Alex Roberts")
    assert alex["total_snaps"] == 5
    assert alex["total_pct"] == 100.0
    assert alex["offense_snaps"] == 3
    assert alex["defense_snaps"] == 2

    # Troy Reddin was on plays 1 and 2
    troy = next(p for p in players_snaps if p["player_name"] == "Troy Reddin")
    assert troy["total_snaps"] == 2
    assert troy["offense_snaps"] == 2
    assert troy["defense_snaps"] == 0

    # 7. Test include_zero_snaps=True
    r_zero = client.get(f"/api/snap-counts/Flagler%20Palm%20Coast?include_zero_snaps=true&passkey={API_PASSKEY}")
    assert r_zero.status_code == 200
    all_roster_snaps = r_zero.json()["player_counts"]
    assert len(all_roster_snaps) > 10
    zero_snap_players = [p for p in all_roster_snaps if p["total_snaps"] == 0]
    assert len(zero_snap_players) > 0

    # 8. Test player snaps drilldown
    r_drill = client.get(f"/api/snap-counts/Flagler%20Palm%20Coast/player/Alex%20Roberts/plays?passkey={API_PASSKEY}")
    assert r_drill.status_code == 200
    assert r_drill.json()["total_snaps"] == 5

    # 9. Test snap counts CSV export
    r_export = client.get(f"/api/snap-counts/Flagler%20Palm%20Coast/export?game_id=2026_WK1_FPC_MAT&passkey={API_PASSKEY}")
    assert r_export.status_code == 200
    assert "text/csv" in r_export.headers.get("content-type", "")
    assert "Content-Disposition" in r_export.headers
    assert "attachment" in r_export.headers["Content-Disposition"]
    assert "Alex Roberts" in r_export.text

    # 10. Test clear participation
    r_clear = client.delete(f"/api/play-by-play/play/{p1['play_code']}/participation?passkey={API_PASSKEY}")
    assert r_clear.status_code == 200
    r_check = client.get(f"/api/play-by-play/play/{p1['play_code']}/participation?passkey={API_PASSKEY}")
    assert r_check.json()["total_players"] == 0

    print("[PASS] Player participation and snap counts calculation verified")


def test_player_ids_and_depth_chart():
    # 1. Test Depth Chart retrieval for Flagler Palm Coast
    r_dc = client.get(f"/api/team/Flagler%20Palm%20Coast/depth-chart?passkey={API_PASSKEY}")
    assert r_dc.status_code == 200
    dc = r_dc.json()
    assert dc["team_code"] == "FPC"
    assert dc["total_roster"] > 50
    assert "units" in dc
    units = dc["units"]
    assert "offense" in units
    assert "defense" in units
    assert "special_teams" in units

    # Validate offensive positions
    off_positions = {p["code"]: p for p in units["offense"]["positions"]}
    assert "QB" in off_positions
    assert "RB" in off_positions
    assert "WR1" in off_positions
    assert "C" in off_positions
    assert off_positions["QB"]["starter"] is not None
    assert off_positions["QB"]["starter"]["player_code"].startswith("FPC_")
    assert "athletic_percentile" in off_positions["QB"]["starter"] or "rating" in off_positions["QB"]["starter"]
    assert "x" in off_positions["QB"]
    assert "y" in off_positions["QB"]

    # Validate defensive positions
    def_positions = {p["code"]: p for p in units["defense"]["positions"]}
    assert "MLB" in def_positions
    assert "FS" in def_positions
    assert "SS" in def_positions
    assert "DT" in def_positions

    # Validate special teams positions
    st_positions = {p["code"]: p for p in units["special_teams"]["positions"]}
    assert "K" in st_positions
    assert "P" in st_positions
    assert "LS" in st_positions

    # 2. Test Player Lookup by player_code (e.g. FPC_010 or 001)
    sample_code = off_positions["QB"]["starter"]["player_code"]
    r_search_code = client.get(f"/api/rosters/search?q={sample_code}&team=Flagler%20Palm%20Coast&passkey={API_PASSKEY}")
    assert r_search_code.status_code == 200
    search_results = r_search_code.json()["results"]
    assert len(search_results) >= 1
    assert any(p["player_code"] == sample_code for p in search_results)

    # Shorthand numeric suffix search (e.g. '001')
    num_suffix = sample_code.split("_")[-1]
    r_search_num = client.get(f"/api/rosters/search?q={num_suffix}&team=Flagler%20Palm%20Coast&passkey={API_PASSKEY}")
    assert r_search_num.status_code == 200
    assert len(r_search_num.json()["results"]) >= 1

    # 3. Test Manual Depth Chart Reorder / Promotion
    qb_players = off_positions["QB"]["players"]
    if len(qb_players) >= 2:
        orig_starter = qb_players[0]["player_code"]
        backup = qb_players[1]["player_code"]
        new_order = [backup, orig_starter] + [p["player_code"] for p in qb_players[2:]]

        r_reorder = client.post(
            f"/api/team/Flagler%20Palm%20Coast/depth-chart/reorder?passkey={API_PASSKEY}",
            json={"position_code": "QB", "player_codes": new_order},
        )
        assert r_reorder.status_code == 200
        reorder_data = r_reorder.json()
        assert reorder_data["status"] == "success"

        # Verify updated depth chart shows backup as new starter
        r_dc_updated = client.get(f"/api/team/Flagler%20Palm%20Coast/depth-chart?passkey={API_PASSKEY}")
        updated_qb = next(p for p in r_dc_updated.json()["units"]["offense"]["positions"] if p["code"] == "QB")
        assert updated_qb["starter"]["player_code"] == backup

        # Reset overrides back to automated
        r_reset = client.delete(f"/api/team/Flagler%20Palm%20Coast/depth-chart?passkey={API_PASSKEY}")
        assert r_reset.status_code == 200
        r_dc_restored = client.get(f"/api/team/Flagler%20Palm%20Coast/depth-chart?passkey={API_PASSKEY}")
        restored_qb = next(p for p in r_dc_restored.json()["units"]["offense"]["positions"] if p["code"] == "QB")
        assert restored_qb["starter"]["player_code"] == orig_starter

    # 4. Test Player Snaps Detail using player_code
    r_detail_code = client.get(f"/api/snap-counts/Flagler%20Palm%20Coast/player/{sample_code}/plays?passkey={API_PASSKEY}")
    assert r_detail_code.status_code == 200
    detail_data = r_detail_code.json()
    assert detail_data["player_code"] == sample_code

    print("[PASS] Clean Player IDs and Depth Chart engine with interactive formations verified")


def test_scouting_depth_chart_page_and_stats():
    # 1. Verify depth_chart in scouting report with plays
    r_scout = client.get(f"/api/scouting/report/Flagler%20Palm%20Coast?passkey={API_PASSKEY}")
    assert r_scout.status_code == 200
    scout_data = r_scout.json()
    assert "depth_chart" in scout_data
    dc = scout_data["depth_chart"]
    assert "units" in dc
    assert "offense" in dc["units"]
    assert "defense" in dc["units"]
    assert "special_teams" in dc["units"]
    assert dc["players_with_stats_count"] > 0

    # Verify stat_line on offensive and defensive players who have them
    all_players = []
    for unit_name, unit in dc["units"].items():
        for pos in unit.get("positions", []):
            if pos.get("starter"):
                all_players.append(pos["starter"])
            all_players.extend(pos.get("players", []))

    stat_players = [p for p in all_players if p.get("has_stats")]
    assert len(stat_players) > 0
    for p in stat_players:
        assert p.get("stat_line")
        assert len(p["stat_line"]) > 0

    # 2. Verify depth_chart in scouting report with 0 plays (opponent like Spruce Creek)
    r_scout_zero = client.get(f"/api/scouting/report/Spruce%20Creek?passkey={API_PASSKEY}")
    assert r_scout_zero.status_code == 200
    dc_zero = r_scout_zero.json()["depth_chart"]
    assert "units" in dc_zero
    assert dc_zero["total_roster"] > 0

    # 3. Verify HTML export contains dedicated Depth Chart page split vertically by Offense and Defense
    r_html = client.get(f"/api/scouting/export-report?team_name=Flagler%20Palm%20Coast&passkey={API_PASSKEY}")
    assert r_html.status_code == 200
    html_content = r_html.text

    assert "depth-chart-section" in html_content
    assert "page-break-before: always" in html_content
    assert "grid-template-columns: 1fr 1fr" in html_content
    assert "TACTICAL FORMATION FIELD VIEW" in html_content
    assert "PERSONNEL DEPTH CHART" in html_content
    assert "LINE OF SCRIMMAGE" in html_content
    assert "OFFENSE (11 PERSONNEL)" in html_content
    assert "DEFENSE" in html_content
    assert "SPECIAL TEAMS" in html_content
    assert "📊" not in html_content

    # Extract depth-chart-section and ensure NO internal player IDs (e.g. 'FPC_0', 'player_code') are rendered
    dc_section_start = html_content.find('class="depth-chart-section"')
    assert dc_section_start != -1
    dc_section_html = html_content[dc_section_start:]
    assert "FPC_0" not in dc_section_html
    assert "player_code" not in dc_section_html

    print("[PASS] Scouting report Depth Chart page with vertical split, stats, and hidden player IDs verified")


def test_athletic_combine_profiles_and_benchmarks():
    # 1. Test GET /api/athletic-profiles
    resp = client.get(f"/api/athletic-profiles?team=Spruce%20Creek&passkey={API_PASSKEY}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert data["total_profiles"] > 0
    profiles = data["profiles"]
    dontez = next((p for p in profiles if "Dontez Culley" in p["player_name"]), None)
    assert dontez is not None
    assert dontez["forty_yard_dash"] == 4.52
    assert dontez["athletic_percentile"] is not None
    assert dontez["athletic_percentile"] > 85.0  # Elite 40yd dash athletic percentile

    # 2. Test upload new athletic combine CSV
    sample_combine_csv = """Player Name,Jersey,Position,Class,40 Yard Dash,Pro Agility,Vertical Jump,Broad Jump,Bench Reps,Height,Weight
Marcus Davis,2,RB,Sr.,4.55,4.28,33.5,116,17,70,192
Alex Roberts,6,QB,Sr.,4.82,4.38,29.0,104,13,73,195
Mathias Parker,0,DE,Sr.,4.85,4.45,30.5,108,19,74,235
"""
    files = {"file": ("combine_upload.csv", sample_combine_csv, "text/csv")}
    upload_resp = client.post(
        f"/api/athletic-profiles/upload?school_name=Flagler%20Palm%20Coast&passkey={API_PASSKEY}",
        files=files
    )
    assert upload_resp.status_code == 200
    up_data = upload_resp.json()
    assert up_data["status"] == "success"
    assert up_data["profiles_uploaded"] == 3
    assert up_data["national_combine_sample_size"] == 5169
    assert up_data["national_benchmarks_applied"] is True
    assert len(up_data["matched_players"]) == 3

    # Check Marcus Davis athletic percentile
    md = next(p for p in up_data["matched_players"] if p["player_name"] == "Marcus Davis")
    assert md["athletic_percentile"] > 75.0
    assert "forty" in md["metric_percentiles"]

    # 3. Test depth chart incorporates athletic percentiles and 3-line stats
    dc_resp = client.get(f"/api/depth-chart/Flagler%20Palm%20Coast?passkey={API_PASSKEY}")
    assert dc_resp.status_code == 200
    dc_data = dc_resp.json()
    off_pos = dc_data["units"]["offense"]["positions"]
    qb_pos = next(p for p in off_pos if p["code"] == "QB")
    assert qb_pos["starter"] is not None
    assert "stat_lines_3" in qb_pos["starter"]
    assert qb_pos["starter"]["class_year"] != ""
    assert "athletic_percentile" in qb_pos["starter"] or "rating" in qb_pos["starter"]

    print("[PASS] National Combine Benchmarking (5,169 HS records) and Athletic Profile Ingestion verified")


def setup_test_plays():
    csv_content = """PLAY #,ODK,QTR,DN,DIST,YARD LN,PLAY TYPE,RESULT,GN/LS,OFF FORM,DEF FRONT,HASH,COMMENTS
1,O,1,1,10,-25,Run,Complete,4,Gun Trips Right,4-3,M,Inside zone handoff
2,O,1,2,6,-29,Pass,Complete,15,Gun Trips Right,Cover 3,R,Quick out to #7
3,D,1,1,10,-44,Run,Complete,-2,Gun Doubles,4-3,R,Defense tackles behind line
4,D,1,2,12,-42,Pass,Incomplete,0,Gun Empty,Cover 2,M,Defensive pass breakup
5,O,1,3,12,-42,Pass,Complete,18,Gun Trips Left,Cover 1,L,Post route across the middle
"""
    files1 = {"file": ("test_export.csv", csv_content, "text/csv")}
    data1 = {"team": "Flagler Palm Coast", "opponent": "Matanzas", "game_id": "2026_WK1_FPC_MAT"}
    client.post(f"/api/play-by-play/upload?passkey={API_PASSKEY}", files=files1, data=data1)

    files2 = {"file": ("test_export.csv", csv_content, "text/csv")}
    data2 = {"team": "Matanzas", "opponent": "Flagler Palm Coast", "game_id": "2026_WK1_MAT_FPC"}
    client.post(f"/api/play-by-play/upload?passkey={API_PASSKEY}", files=files2, data=data2)


def teardown_test_plays():
    import sqlite3
    from app import DB_PATH
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM play_by_play;")
        conn.execute("DELETE FROM play_participation;")
        conn.commit()


if __name__ == "__main__":
    print(f"Running API Tests with Passkey: {API_PASSKEY} ...")
    teardown_test_plays()
    setup_test_plays()
    try:
        test_root()
        test_unauthorized()
        test_rankings()
        test_matchup()
        test_roster_search()
        test_upload_page()
        test_dashboard()
        test_play_by_play_auto_indexing()
        test_scouting_report()
        test_scouting_phase_flip()
        test_fpc_schedule_and_upcoming()
        test_database_status_and_update()
        test_hudl_csv_upload_test_dataset()
        test_export_scouting_report()
        test_game_progress_bars()
        test_export_scouting_pdf()
        test_player_participation_and_snap_counts()
        test_player_ids_and_depth_chart()
        test_scouting_depth_chart_page_and_stats()
        test_athletic_combine_profiles_and_benchmarks()
    finally:
        teardown_test_plays()
    print("\nAll tests passed successfully! Clean, professional, and verified.")

