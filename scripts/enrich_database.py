"""
Enriches florida_6a.db with:
1. Complete 17 statewide stat leaderboards (Passing, Rushing, Receiving, Scoring, Tackles, Sacks, Punting, Returns, etc.).
2. Full player rosters across Florida Class 6A high schools (name, jersey, position, height, weight, class year).
3. Indexes and analytical views for rapid API lookups.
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

ALL_17_CATEGORIES = [
    {"group": "Offense", "subgroup": "Passing", "header": "Yds", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/passing/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Offense", "subgroup": "Rushing", "header": "Yds", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/rushing/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Offense", "subgroup": "Receiving", "header": "Yds", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/receiving/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Offense", "subgroup": "Scoring", "header": "Pts", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/scoring/pts/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Offense", "subgroup": "Touchdowns", "header": "Tot TDs", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/touchdowns/tot-tds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Offense", "subgroup": "Total Yards", "header": "Tot Yds", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/offense/total-yards/tot-yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Defense", "subgroup": "Tackles", "header": "Tot Tcks", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/defense/tackles/tot-tcks/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Defense", "subgroup": "Sacks", "header": "Tot Sacks", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/defense/sacks/tot-sacks/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Defense", "subgroup": "Interceptions", "header": "Tot Ints", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/defense/interceptions/tot-ints/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Field Goals", "header": "Made", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/field-goals/made/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "PAT", "header": "Made", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/pat/made/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Kick Scoring", "header": "Pts", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/kick-scoring/pts/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Punts", "header": "Yds/Punt", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/punts/yds-punt/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Punt Returns", "header": "Yds/Att", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/punt-returns/yds-att/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Kickoffs", "header": "Yds", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/kickoffs/yds/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Kickoff Returns", "header": "Yds/Att", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/kickoff-returns/yds-att/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
    {"group": "Special Teams", "subgroup": "Total Returns", "header": "Total", "url": "https://www.maxpreps.com/fl/football/26-27/class/class-6a/stat-leaders/special-teams/total-returns/total/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"},
]


def pull_all_leaderboards(conn: sqlite3.Connection):
    """Pulls all 17 MaxPreps stat leaderboards into player_leaderboards."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM player_leaderboards;")
    total_leaders = 0

    print("Fetching all 17 statewide stat leaderboards...")
    for cat in ALL_17_CATEGORIES:
        group = cat["group"]
        subgroup = cat["subgroup"]
        header = cat["header"]
        url = cat["url"]

        try:
            resp = requests.get(url, headers=HEADERS, verify=False, timeout=25)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            script = soup.find("script", id="__NEXT_DATA__")
            if not script:
                continue
            d = json.loads(script.string)
            sld = d.get("props", {}).get("pageProps", {}).get("statLeadersListData", {})
            columns = [c.get("header") or c.get("name") for c in sld.get("columns", [])]
            rows = sld.get("rows", [])

            for row in rows:
                first_name = row[0]
                last_name = row[1]
                player_name = f"{first_name} {last_name}".strip()
                athlete_url = f"https://www.maxpreps.com{row[2]}" if len(row) > 2 and row[2] else ""
                position = row[3] if len(row) > 3 else ""
                rank = row[4] if len(row) > 4 else None
                school_name = row[5] if len(row) > 5 else ""
                stat_values = row[8] if len(row) > 8 else []

                primary_val = None
                if stat_values:
                    try:
                        primary_val = float(str(stat_values[0]).replace(",", ""))
                    except (ValueError, TypeError):
                        primary_val = None

                stat_dict = dict(zip(columns, stat_values))

                cursor.execute("""
                INSERT INTO player_leaderboards (
                    group_name, subgroup_name, stat_header, rank,
                    player_name, school_name, position, primary_stat,
                    stat_details_json, athlete_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    group,
                    subgroup,
                    header,
                    rank,
                    player_name,
                    school_name,
                    position,
                    primary_val,
                    json.dumps(stat_dict),
                    athlete_url
                ))
                total_leaders += 1

            print(f"  -> {group} > {subgroup}: {len(rows)} players")
        except Exception as err:
            print(f"  -> Error fetching {subgroup}: {err}")

    conn.commit()
    print(f"Total player leaderboard rows ingested: {total_leaders}\n")


def fetch_school_roster(school_name: str, roster_url: str):
    """Scrapes a single school's roster via Next.js athleteData."""
    try:
        resp = requests.get(roster_url, headers=HEADERS, verify=False, timeout=25)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script:
            return []
        d = json.loads(script.string)
        athletes = d.get("props", {}).get("pageProps", {}).get("athleteData", [])

        roster_rows = []
        for a in athletes:
            if not isinstance(a, list) or len(a) < 37:
                continue
            athlete_id = a[4] or f"{school_name}_{a[33]}"
            first_name = a[5] or ""
            last_name = a[6] or ""
            full_name = a[33] or f"{first_name} {last_name}".strip()
            jersey = str(a[8]) if a[8] is not None else ""
            weight = a[11] if isinstance(a[11], int) else None
            positions = a[32] or a[12] or ""
            athlete_url = a[31] or ""
            height_str = a[34] or ""
            height_inches = a[35] if isinstance(a[35], int) else None
            class_year = a[36] or ""

            roster_rows.append((
                athlete_id,
                school_name,
                full_name,
                jersey,
                positions,
                height_str,
                height_inches,
                weight,
                class_year,
                athlete_url
            ))
        return roster_rows
    except Exception:
        return []


def pull_all_rosters(conn: sqlite3.Connection):
    """Pulls rosters across Class 6A high schools in parallel."""
    cursor = conn.cursor()
    teams = cursor.execute("SELECT school_name, canonical_url FROM teams WHERE canonical_url IS NOT NULL;").fetchall()

    print(f"Fetching rosters across {len(teams)} teams concurrently...")
    team_tasks = [(t[0], t[1].rstrip("/") + "/roster/") for t in teams]

    all_roster_rows = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_school_roster, name, url): name for name, url in team_tasks}
        for future in as_completed(futures):
            rows = future.result()
            all_roster_rows.extend(rows)

    print(f"Extracted {len(all_roster_rows)} high school football players!")

    cursor.execute("DELETE FROM rosters;")
    cursor.executemany("""
    INSERT OR REPLACE INTO rosters (
        athlete_id, school_name, player_name, jersey_number,
        positions, height_str, height_inches, weight_lbs, class_year, athlete_url
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, all_roster_rows)

    conn.commit()
    print(f"Saved {len(all_roster_rows)} players into table 'rosters'.\n")


def create_views_and_indexes(conn: sqlite3.Connection):
    cursor = conn.cursor()

    # Indexes for speed
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rosters_school ON rosters(school_name);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rosters_pos ON rosters(positions);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_leaderboards_subgroup ON player_leaderboards(subgroup_name);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_leaderboards_rank ON player_leaderboards(rank);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_games_teams ON game_scores(home_team, away_team);")

    # Matchup comparison view
    cursor.execute("""
    CREATE VIEW IF NOT EXISTS v_team_matchup_overview AS
    SELECT 
        school_name,
        official_rank,
        maxpreps_rating,
        strength_of_schedule,
        overall_wins || '-' || overall_losses AS record,
        ROUND(overall_pct, 3) AS win_pct,
        points_for,
        points_against,
        point_differential,
        ROUND(ppg, 1) AS scoring_offense,
        ROUND(papg, 1) AS scoring_defense,
        streak
    FROM teams
    WHERE maxpreps_rating IS NOT NULL;
    """)

    conn.commit()
    print("Created database indexes and views.")


def main():
    conn = sqlite3.connect(DB_PATH)
    print(f"Enriching database: {DB_PATH}")

    # 1. Pull All 17 Stat Leaderboards
    pull_all_leaderboards(conn)

    # 2. Pull All Player Rosters
    pull_all_rosters(conn)

    # 3. Create Indexes & Views
    create_views_and_indexes(conn)

    conn.close()
    print("Database enrichment complete!")


if __name__ == "__main__":
    main()
