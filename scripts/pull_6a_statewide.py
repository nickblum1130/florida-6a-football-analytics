"""
Florida Class 6A High School Football Data Pipeline & Analytics Engine
---------------------------------------------------------------------
1. Scrapes all 81 teams in Florida Class 6A from MaxPreps (Next.js data payload).
2. Scrapes statewide stat leaderboards (Passing, Rushing, Receiving, Tackles, Sacks, etc.).
3. Stores all data in a local SQLite database (`florida_6a.db`).
4. Provides a Play-by-Play & Success Rate calculation engine for any team (e.g. Flagler Palm Coast).
"""

import json
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional
import requests
from bs4 import BeautifulSoup
import urllib3
import pandas as pd

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "florida_6a.db")
BASE_6A_URL = "https://www.maxpreps.com/fl/football/26-27/class/class-6a/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

KEY_STAT_CATEGORIES = [
    {
        "group": "Offense",
        "subgroup": "Passing",
        "header": "Yds",
        "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/passing/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811",
    },
    {
        "group": "Offense",
        "subgroup": "Rushing",
        "header": "Yds",
        "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/rushing/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811",
    },
    {
        "group": "Offense",
        "subgroup": "Receiving",
        "header": "Yds",
        "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/receiving/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811",
    },
    {
        "group": "Defense",
        "subgroup": "Tackles",
        "header": "Tot Tcks",
        "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/defense/tackles/tot-tcks/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811",
    },
    {
        "group": "Defense",
        "subgroup": "Sacks",
        "header": "Tot Sacks",
        "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/defense/sacks/tot-sacks/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811",
    },
    {
        "group": "Defense",
        "subgroup": "Interceptions",
        "header": "Tot Ints",
        "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/defense/interceptions/tot-ints/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811",
    },
]


def init_db(conn: sqlite3.Connection):
    """Creates database schema, indexes, and analytical views."""
    cursor = conn.cursor()

    # 1. Teams Table (all 81 Class 6A high schools)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS teams (
        school_id TEXT PRIMARY KEY,
        school_name TEXT NOT NULL,
        school_acronym TEXT,
        canonical_url TEXT,
        mascot_url TEXT,
        overall_wins INTEGER,
        overall_losses INTEGER,
        overall_ties INTEGER,
        overall_pct REAL,
        overall_rank INTEGER,
        points_for INTEGER,
        points_against INTEGER,
        point_differential INTEGER,
        ppg REAL,
        papg REAL,
        streak TEXT,
        division_wins INTEGER,
        division_losses INTEGER,
        division_ties INTEGER,
        division_pct REAL,
        division_rank INTEGER,
        home_record TEXT,
        away_record TEXT,
        neutral_record TEXT,
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 2. Player Leaderboards Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS player_leaderboards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT,
        subgroup_name TEXT,
        stat_header TEXT,
        rank INTEGER,
        player_name TEXT,
        school_name TEXT,
        position TEXT,
        primary_stat REAL,
        stat_details_json TEXT,
        athlete_url TEXT,
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 3. Play-by-Play Table (for game & team success rate analytics)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS play_by_play (
        play_id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id TEXT NOT NULL,
        team TEXT NOT NULL,
        opponent TEXT NOT NULL,
        quarter INTEGER,
        down INTEGER NOT NULL,
        distance INTEGER NOT NULL,
        yardline INTEGER,
        play_type TEXT NOT NULL, -- 'run', 'pass', 'penalty', 'field_goal', etc.
        yards_gained INTEGER NOT NULL,
        is_success BOOLEAN NOT NULL,
        is_explosive BOOLEAN NOT NULL,
        is_first_down BOOLEAN NOT NULL,
        is_touchdown BOOLEAN NOT NULL,
        is_turnover BOOLEAN NOT NULL DEFAULT 0,
        description TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 4. Analytical Views for Comparisons
    cursor.execute("""
    CREATE VIEW IF NOT EXISTS v_6a_power_rankings AS
    SELECT 
        school_name,
        overall_wins || '-' || overall_losses AS overall_record,
        ROUND(overall_pct, 3) AS win_pct,
        division_wins || '-' || division_losses AS division_record,
        points_for,
        points_against,
        point_differential,
        ROUND(ppg, 1) AS scoring_offense,
        ROUND(papg, 1) AS scoring_defense,
        streak
    FROM teams
    ORDER BY overall_pct DESC, point_differential DESC;
    """)

    cursor.execute("""
    CREATE VIEW IF NOT EXISTS v_team_success_analytics AS
    SELECT
        team,
        COUNT(*) AS total_plays,
        SUM(CASE WHEN is_success THEN 1 ELSE 0 END) AS successful_plays,
        ROUND(AVG(is_success) * 100.0, 1) AS overall_success_rate_pct,
        ROUND(AVG(CASE WHEN play_type = 'run' THEN is_success ELSE NULL END) * 100.0, 1) AS run_success_rate_pct,
        ROUND(AVG(CASE WHEN play_type = 'pass' THEN is_success ELSE NULL END) * 100.0, 1) AS pass_success_rate_pct,
        ROUND(AVG(CASE WHEN down = 1 THEN is_success ELSE NULL END) * 100.0, 1) AS first_down_success_pct,
        ROUND(AVG(CASE WHEN down = 2 THEN is_success ELSE NULL END) * 100.0, 1) AS second_down_success_pct,
        ROUND(AVG(CASE WHEN down = 3 THEN is_success ELSE NULL END) * 100.0, 1) AS third_down_success_pct,
        ROUND(AVG(CASE WHEN down = 4 THEN is_success ELSE NULL END) * 100.0, 1) AS fourth_down_success_pct,
        ROUND(AVG(is_explosive) * 100.0, 1) AS explosive_play_rate_pct,
        ROUND(AVG(CASE WHEN play_type = 'run' AND yards_gained <= 0 THEN 1.0 ELSE 0.0 END) * 100.0, 1) AS stuff_rate_pct
    FROM play_by_play
    GROUP BY team;
    """)

    conn.commit()


def fetch_next_data(url: str) -> dict:
    """Fetches MaxPreps URL and parses Next.js JSON state payload."""
    resp = requests.get(url, headers=HEADERS, verify=False, timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code} fetching {url}")
    soup = BeautifulSoup(resp.text, "html.parser")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script:
        raise ValueError(f"Could not find __NEXT_DATA__ on {url}")
    return json.loads(script.string)


def pull_teams(conn: sqlite3.Connection) -> int:
    """Scrapes all 81 Florida Class 6A teams and stores them in SQLite."""
    print("Fetching Class 6A Statewide Standings...")
    data = fetch_next_data(BASE_6A_URL)
    teams = data["props"]["pageProps"]["layoutProps"]["tableData"]

    cursor = conn.cursor()
    inserted = 0

    for t in teams:
        ow = t.get("overallWins", 0) or 0
        ol = t.get("overallLosses", 0) or 0
        ot = t.get("overallTies", 0) or 0
        total_games = ow + ol + ot

        pf = t.get("points", 0) or 0
        pa = t.get("pointsAgainst", 0) or 0
        p_diff = pf - pa
        ppg = round(pf / total_games, 2) if total_games > 0 else 0.0
        papg = round(pa / total_games, 2) if total_games > 0 else 0.0

        streak_num = t.get("streak", 0) or 0
        streak_res = t.get("streakResult", "") or ""
        streak_str = f"{streak_num}{streak_res}" if streak_num else ""

        home_rec = f"{t.get('homeWins',0)}-{t.get('homeLosses',0)}"
        away_rec = f"{t.get('awayWins',0)}-{t.get('awayLosses',0)}"
        neutral_rec = f"{t.get('neutralWins',0)}-{t.get('neutralLosses',0)}"

        cursor.execute(
            """
        INSERT OR REPLACE INTO teams (
            school_id, school_name, school_acronym, canonical_url, mascot_url,
            overall_wins, overall_losses, overall_ties, overall_pct, overall_rank,
            points_for, points_against, point_differential, ppg, papg, streak,
            division_wins, division_losses, division_ties, division_pct, division_rank,
            home_record, away_record, neutral_record, last_updated
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
            (
                t.get("schoolId"),
                t.get("schoolName"),
                t.get("schoolNameAcronym"),
                t.get("teamCanonicalUrl"),
                t.get("schoolMascotUrl"),
                ow,
                ol,
                ot,
                t.get("winningPercentage", 0.0),
                t.get("overallStandingPlacement"),
                pf,
                pa,
                p_diff,
                ppg,
                papg,
                streak_str,
                t.get("contextWins", 0),
                t.get("contextLosses", 0),
                t.get("contextTies", 0),
                t.get("contextWinningPercentage", 0.0),
                t.get("contextStandingPlacement"),
                home_rec,
                away_rec,
                neutral_rec,
            ),
        )
        inserted += 1

    conn.commit()
    print(f"Successfully saved {inserted} Class 6A teams to SQLite.")
    return inserted


def pull_leaderboards(conn: sqlite3.Connection):
    """Scrapes statewide leaderboards across all primary stat categories."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM player_leaderboards;")

    for cat in KEY_STAT_CATEGORIES:
        group = cat["group"]
        subgroup = cat["subgroup"]
        header = cat["header"]
        url = cat["url"]

        print(f"Fetching 6A Leaderboard: {group} -> {subgroup}...")
        try:
            data = fetch_next_data(url)
            sld = data["props"]["pageProps"]["statLeadersListData"]
            columns = [
                c.get("header") or c.get("name")
                for c in sld.get("columns", [])
            ]
            rows = sld.get("rows", [])

            for row in rows:
                first_name = row[0]
                last_name = row[1]
                player_name = f"{first_name} {last_name}".strip()
                athlete_url = f"https://www.maxpreps.com{row[2]}" if row[2] else ""
                position = row[3]
                rank = row[4]
                school_name = row[5]
                stat_values = row[8] if len(row) > 8 else []

                primary_val = None
                if stat_values:
                    try:
                        primary_val = float(str(stat_values[0]).replace(",", ""))
                    except (ValueError, TypeError):
                        primary_val = None

                stat_dict = dict(zip(columns, stat_values))

                cursor.execute(
                    """
                INSERT INTO player_leaderboards (
                    group_name, subgroup_name, stat_header, rank,
                    player_name, school_name, position, primary_stat,
                    stat_details_json, athlete_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        group,
                        subgroup,
                        header,
                        rank,
                        player_name,
                        school_name,
                        position,
                        primary_val,
                        json.dumps(stat_dict),
                        athlete_url,
                    ),
                )

            print(f"  -> Saved {len(rows)} players for {subgroup}.")
        except Exception as err:
            print(f"  -> Error fetching {subgroup}: {err}")

    conn.commit()


def compute_is_success(down: int, distance: int, gain: int) -> bool:
    """
    Standard Football Analytics Success Rate definition:
    - 1st Down: gain >= 50% of needed distance
    - 2nd Down: gain >= 70% of needed distance
    - 3rd / 4th Down: gain >= 100% of needed distance (1st Down or TD)
    """
    if down == 1:
        return gain >= (distance * 0.5)
    elif down == 2:
        return gain >= (distance * 0.7)
    elif down in (3, 4):
        return gain >= distance
    return False


def compute_is_explosive(play_type: str, gain: int) -> bool:
    """12+ yard rush or 15+ yard pass is classified as explosive."""
    if play_type == "run":
        return gain >= 12
    elif play_type == "pass":
        return gain >= 15
    return False


def log_play(
    conn: sqlite3.Connection,
    game_id: str,
    team: str,
    opponent: str,
    quarter: int,
    down: int,
    distance: int,
    yardline: int,
    play_type: str,
    gain: int,
    is_turnover: bool = False,
    is_touchdown: bool = False,
    description: str = "",
):
    """Logs a single down-by-down play and automatically computes success rate metrics."""
    cursor = conn.cursor()
    is_success = compute_is_success(down, distance, gain)
    is_explosive = compute_is_explosive(play_type, gain)
    is_first_down = gain >= distance or is_touchdown

    cursor.execute(
        """
    INSERT INTO play_by_play (
        game_id, team, opponent, quarter, down, distance, yardline,
        play_type, yards_gained, is_success, is_explosive,
        is_first_down, is_touchdown, is_turnover, description
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            game_id,
            team,
            opponent,
            quarter,
            down,
            distance,
            yardline,
            play_type.lower(),
            gain,
            is_success,
            is_explosive,
            is_first_down,
            is_touchdown,
            is_turnover,
            description,
        ),
    )
    conn.commit()


def seed_sample_fpc_play_by_play(conn: sqlite3.Connection):
    """
    Seeds a representative play-by-play sample for Flagler Palm Coast (vs Matanzas)
    to demonstrate the analytical success rate engine.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM play_by_play WHERE team = 'Flagler Palm Coast'")
    if cursor.fetchone()[0] > 0:
        return  # already seeded

    print("Seeding sample game play-by-play for Flagler Palm Coast...")
    sample_drive = [
        # Quarter 1 Drive
        (1, 1, 10, 25, "run", 6, False, False, "Inside zone rush right"), # Success (6 >= 5)
        (1, 2, 4, 31, "run", 2, False, False, "Power run left"),         # Failure (2 < 2.8)
        (1, 3, 2, 33, "pass", 8, False, False, "Quick slant pass"),       # Success (1st Down)
        (1, 1, 10, 41, "pass", 18, False, False, "Post route complete"),  # Success (Explosive!)
        (1, 1, 10, 41, "run", 1, False, False, "Tackle for short gain"),  # Failure (1 < 5)
        (1, 2, 9, 40, "pass", 11, False, False, "Out route sideline"),   # Success (1st Down)
        (1, 1, 10, 29, "run", 15, False, False, "Jet sweep outside"),     # Success (Explosive!)
        (1, 1, 10, 14, "run", 14, False, True, "Touchdown run up middle"),# Success (TD)
        # Quarter 2 Drive
        (2, 1, 10, 20, "run", 3, False, False, "Off-tackle rush"),        # Failure (3 < 5)
        (2, 2, 7, 23, "pass", 0, False, False, "Incomplete pass"),        # Failure
        (2, 3, 7, 23, "pass", 4, False, False, "Checkdown pass"),         # Failure (4 < 7)
        (2, 4, 3, 27, "pass", 0, False, False, "Punt"),
        # Quarter 2 Touchdown Drive
        (2, 1, 10, 50, "pass", 22, False, False, "Deep seam pass"),       # Success (Explosive!)
        (2, 1, 10, 28, "run", 8, False, False, "Read option keeper"),     # Success (8 >= 5)
        (2, 2, 2, 20, "run", 20, False, True, "Touchdown sprint"),        # Success (Explosive TD)
    ]

    for q, d, dist, ydl, p_type, gn, to, td, desc in sample_drive:
        log_play(
            conn=conn,
            game_id="2026_WK1_FPC_MAT",
            team="Flagler Palm Coast",
            opponent="Matanzas",
            quarter=q,
            down=d,
            distance=dist,
            yardline=ydl,
            play_type=p_type,
            gain=gn,
            is_turnover=to,
            is_touchdown=td,
            description=desc,
        )


def main():
    print(f"Connecting to database: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    # 1. Pull All 81 Teams
    pull_teams(conn)

    # 2. Pull Key Stat Leaderboards
    pull_leaderboards(conn)

    # 3. Seed Sample Play-by-Play for Flagler Palm Coast
    seed_sample_fpc_play_by_play(conn)

    # 4. Display Power Rankings
    print("\n--- TOP 10 FLORIDA CLASS 6A POWER RANKINGS ---")
    df_rankings = pd.read_sql_query("SELECT * FROM v_6a_power_rankings LIMIT 10;", conn)
    print(df_rankings.to_string(index=False))

    # 5. Display Play-by-Play Success Analytics
    print("\n--- TEAM PLAY-BY-PLAY SUCCESS ANALYTICS ---")
    df_success = pd.read_sql_query("SELECT * FROM v_team_success_analytics;", conn)
    print(df_success.to_string(index=False))

    conn.close()
    print(f"\nPipeline complete! Database '{DB_PATH}' is ready for analysis and API queries.")


if __name__ == "__main__":
    main()
