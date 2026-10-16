"""
Pulls:
1. Official MaxPreps Computer Ratings and Strength of Schedule (SOS) for all 81 Florida 6A teams.
2. Raw Head-to-Head Game Scores (scores, opponents, margins, home/away) across all 81 teams.
3. Saves everything cleanly into SQLite (`florida_6a.db`).
4. Analyzes the mathematical relationship between raw scores, SOS, and the Freeman Rating.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import sqlite3
import pandas as pd
import requests
from bs4 import BeautifulSoup
import urllib3

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "florida_6a.db")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def init_scores_schema(conn: sqlite3.Connection):
    cursor = conn.cursor()

    # Add rating and SOS columns to teams table if not already present
    try:
        cursor.execute("ALTER TABLE teams ADD COLUMN maxpreps_rating REAL;")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE teams ADD COLUMN strength_of_schedule REAL;")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE teams ADD COLUMN rank_movement TEXT;")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE teams ADD COLUMN official_rank INTEGER;")
    except sqlite3.OperationalError:
        pass

    # Create raw game scores table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS game_scores (
        game_id TEXT PRIMARY KEY,
        date TEXT,
        home_team TEXT,
        home_score INTEGER,
        away_team TEXT,
        away_score INTEGER,
        winner TEXT,
        loser TEXT,
        margin INTEGER,
        capped_margin_21 INTEGER,
        capped_margin_28 INTEGER,
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()


def pull_official_ratings(conn: sqlite3.Connection):
    """Pulls official MaxPreps Rating & SOS for all 81 teams across pages 1 to 4."""
    print("Fetching official MaxPreps ratings and Strength of Schedule (SOS)...")
    cursor = conn.cursor()
    total_rated = 0

    for page in [1, 2, 3, 4]:
        url = f"https://www.maxpreps.com/fl/football/26-27/class/class-6a/rankings/{page}/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"
        resp = requests.get(url, headers=HEADERS, verify=False, timeout=30)
        if resp.status_code != 200:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script:
            continue
        d = json.loads(script.string)
        rankings = d.get("props", {}).get("pageProps", {}).get("rankingsListData", {}).get("rankings", [])

        for r in rankings:
            school_id = r.get("schoolId")
            rank = r.get("rank")
            rating = r.get("rating")
            sos = r.get("strength")
            movement = r.get("movement")

            cursor.execute("""
            UPDATE teams
            SET maxpreps_rating = ?,
                strength_of_schedule = ?,
                rank_movement = ?,
                official_rank = ?
            WHERE school_id = ? OR LOWER(school_name) = LOWER(?);
            """, (rating, sos, movement, rank, school_id, r.get("schoolName")))
            total_rated += 1

    conn.commit()
    print(f"Successfully updated official ratings and SOS for {total_rated} teams in SQLite.")


def fetch_team_schedule(team_name: str, sched_url: str):
    """Helper to fetch a team schedule and parse game scores."""
    try:
        resp = requests.get(sched_url, headers=HEADERS, verify=False, timeout=25)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script:
            return []
        d = json.loads(script.string)
        contests = d.get("props", {}).get("pageProps", {}).get("contests", [])

        games = []
        for c in contests:
            t1_info = c[37] if len(c) > 37 and isinstance(c[37], list) else None
            t2_info = c[38] if len(c) > 38 and isinstance(c[38], list) else None
            if not (t1_info and t2_info):
                continue

            t1_name = t1_info[14]
            t1_score = t1_info[6]
            t2_name = t2_info[14]
            t2_score = t2_info[6]

            if t1_score is None or t2_score is None:
                continue

            date_str = c[11][:10] if len(c) > 11 and c[11] else ""
            game_id = c[1] if len(c) > 1 and c[1] else f"{date_str}_{t1_name}_{t2_name}"

            # Home / away determination
            # index 11 of t1_info is 0 for Home, 1 for Away
            is_t1_home = (t1_info[11] == 0) if len(t1_info) > 11 else True
            home_team = t1_name if is_t1_home else t2_name
            home_score = t1_score if is_t1_home else t2_score
            away_team = t2_name if is_t1_home else t1_name
            away_score = t2_score if is_t1_home else t1_score

            margin = abs(home_score - away_score)
            winner = home_team if home_score > away_score else away_team if away_score > home_score else "TIE"
            loser = away_team if winner == home_team else home_team if winner == away_team else "TIE"

            games.append((
                game_id,
                date_str,
                home_team,
                home_score,
                away_team,
                away_score,
                winner,
                loser,
                margin,
                min(margin, 21),
                min(margin, 28)
            ))
        return games
    except Exception:
        return []


def pull_all_raw_scores(conn: sqlite3.Connection):
    """Pulls all raw game scores across all 81 Florida Class 6A teams concurrently."""
    cursor = conn.cursor()
    teams = cursor.execute("SELECT school_name, canonical_url FROM teams WHERE canonical_url IS NOT NULL;").fetchall()

    print(f"Scraping raw game schedules across {len(teams)} teams concurrently...")
    team_tasks = [(t[0], t[1].rstrip("/") + "/schedule/") for t in teams]

    all_games_map = {}
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_team_schedule, name, url): name for name, url in team_tasks}
        for future in as_completed(futures):
            games = future.result()
            for g in games:
                game_id = g[0]
                if game_id not in all_games_map:
                    all_games_map[game_id] = g

    print(f"Extracted {len(all_games_map)} unique regular season game results!")

    cursor.executemany("""
    INSERT OR REPLACE INTO game_scores (
        game_id, date, home_team, home_score, away_team, away_score,
        winner, loser, margin, capped_margin_21, capped_margin_28
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, list(all_games_map.values()))

    conn.commit()
    print(f"Saved {len(all_games_map)} raw game scores into table 'game_scores'.")


def main():
    conn = sqlite3.connect(DB_PATH)
    init_scores_schema(conn)

    # 1. Pull Official Ratings & SOS
    pull_official_ratings(conn)

    # 2. Pull All Raw Game Scores
    pull_all_raw_scores(conn)

    # 3. Print Ratings Sample
    print("\n--- OFFICIAL MAXPREPS RATINGS & STRENGTH OF SCHEDULE (TOP 10) ---")
    df_teams = pd.read_sql_query("""
    SELECT official_rank, school_name, overall_wins || '-' || overall_losses AS record,
           maxpreps_rating, strength_of_schedule, rank_movement
    FROM teams
    WHERE maxpreps_rating IS NOT NULL
    ORDER BY official_rank ASC
    LIMIT 10;
    """, conn)
    print(df_teams.to_string(index=False))

    # 4. Print Raw Scores Sample
    print("\n--- SAMPLE RAW HEAD-TO-HEAD SCORES (RECENT GAMES) ---")
    df_games = pd.read_sql_query("""
    SELECT date, away_team, away_score, home_team, home_score, margin, winner
    FROM game_scores
    ORDER BY date DESC, margin ASC
    LIMIT 10;
    """, conn)
    print(df_games.to_string(index=False))

    conn.close()


if __name__ == "__main__":
    main()
