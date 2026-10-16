import csv
import datetime
import html
from io import StringIO
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
from typing import Any, Dict, List, Optional
import uuid
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Security,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, Response
from fastapi.security import APIKeyHeader, APIKeyQuery
import pandas as pd
import requests
import urllib3

# Disable macOS SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Load configuration from .env if present
if os.path.exists(".env"):
    with open(".env") as f:
        for line in f:
            if line.strip() and not line.startswith("#") and "=" in line:
                k, v = line.strip().split("=", 1)
                os.environ[k.strip()] = v.strip().strip('"').strip("'")


def get_resource_path(relative_path: str) -> str:
    """Resolves resource path for both local development and frozen PyInstaller bundles."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, relative_path)
        if os.path.exists(bundled):
            return bundled
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, relative_path)


def resolve_db_path() -> str:
    """Ensures writable database path in local and packaged desktop environments."""
    target = "florida_6a.db"
    if os.path.exists(target):
        return target
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = os.path.join(sys._MEIPASS, "florida_6a.db")
        if os.path.exists(bundled):
            try:
                shutil.copy2(bundled, target)
                return target
            except Exception:
                return bundled
    return target


DB_PATH = resolve_db_path()
API_PASSKEY = os.environ.get("API_PASSKEY", "flagler-palm-coast-1974")


def load_dashboard_html() -> str:
    path = get_resource_path(os.path.join("templates", "dashboard.html"))
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>Florida 6A Football Analytics</h1><p><a href='/docs'>Visit API Documentation</a></p>"

# Security schemes for Swagger UI and request validation
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
api_key_query = APIKeyQuery(name="passkey", auto_error=False)


def verify_passkey(
    header_key: Optional[str] = Security(api_key_header),
    query_key: Optional[str] = Security(api_key_query),
):
    """
    Enforces passkey authorization on all data endpoints.
    Accepts passkey via:
    1. HTTP Header: 'X-API-Key: <passkey>'
    2. URL Query Param: '?passkey=<passkey>'
    """
    provided_key = header_key or query_key
    if not provided_key or provided_key.strip() != API_PASSKEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Access Denied: Invalid or missing API passkey. "
                "Provide header 'X-API-Key' or append '?passkey=<key>' to the URL."
            ),
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return provided_key


app = FastAPI(
    title="Florida Class 6A Football Analytics API (Secured)",
    description=(
        "Private API for Florida Class 6A high school football analytics: "
        "81 teams, 425 game scores, 17 statewide stat leaderboards, "
        "5,000+ player rosters, head-to-head matchup predictor, and play-by-play ingestion.\n\n"
        "Authentication Required: Click the Authorize button and enter the passkey."
    ),
    version="3.1.0",
)

api_router = APIRouter(prefix="/api", dependencies=[Depends(verify_passkey)])

CLASS_6A_URL = "https://www.maxpreps.com/fl/football/26-27/class/class-6a/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.5",
}


def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_team_code(team_name: str) -> str:
    """
    Generates a concise, readable team acronym (e.g. 'Flagler Palm Coast' -> 'FPC', 'Tocoi Creek' -> 'TC').
    """
    if not team_name:
        return "PLY"
    t = team_name.strip()
    words = re.findall(r'[A-Za-z0-9]+', t)
    if len(words) >= 2:
        return ''.join(w[0].upper() for w in words[:4])
    elif len(words) == 1:
        return words[0][:4].upper()
    return "PLY"


def ensure_player_codes(conn: sqlite3.Connection):
    """
    Backfills player_code (e.g. 'FPC_001', 'FPC_002', ...) for all players across rosters.
    Preserves sequential ordering by jersey number and player name.
    """
    try:
        missing = conn.execute("SELECT COUNT(*) FROM rosters WHERE player_code IS NULL OR player_code = '';").fetchone()[0]
        if missing == 0:
            return
        cursor = conn.cursor()
        teams = [r[0] for r in cursor.execute("SELECT DISTINCT school_name FROM rosters;").fetchall()]
        for t in teams:
            t_code = get_team_code(t)
            players = cursor.execute("""
                SELECT athlete_id, player_name, jersey_number
                FROM rosters
                WHERE school_name = ?
                ORDER BY CAST(jersey_number AS INTEGER) ASC, jersey_number ASC, player_name ASC;
            """, (t,)).fetchall()
            for idx, p in enumerate(players):
                p_code = f"{t_code}_{idx+1:03d}"
                cursor.execute("UPDATE rosters SET player_code = ? WHERE school_name = ? AND athlete_id = ?;", (p_code, t, p["athlete_id"]))
        conn.commit()
    except Exception as e:
        print(f"Warning in ensure_player_codes: {e}")


def resolve_player(conn: sqlite3.Connection, identifier: str, school_name: Optional[str] = None):
    """
    Resolves a player from rosters by player_code ('FPC_010'), shorthand numeric ID ('010', '10'),
    jersey number ('#6', '6'), full/partial name ('Alex Roberts'), or athlete_id UUID.
    """
    if not identifier:
        return None
    raw = str(identifier).strip()
    clean_num = raw.lstrip("#").strip()

    school_filter = ""
    params_prefix = []
    if school_name and school_name.strip():
        school_filter = "AND LOWER(school_name) LIKE ?"
        params_prefix.append(f"%{school_name.strip().lower()}%")

    # 1. Exact player_code match (e.g. FPC_010)
    row = conn.execute(
        f"SELECT * FROM rosters WHERE (player_code = ? OR UPPER(player_code) = ?) {school_filter} LIMIT 1;",
        [raw.upper(), raw.upper()] + params_prefix,
    ).fetchone()
    if row:
        return row

    # 2. Numeric match: check player_code suffix (e.g. _010) or jersey number
    if clean_num.isdigit():
        p_val = int(clean_num)
        # Check player_code suffix like '%_010'
        row = conn.execute(
            f"SELECT * FROM rosters WHERE player_code LIKE ? {school_filter} LIMIT 1;",
            [f"%_{p_val:03d}"] + params_prefix,
        ).fetchone()
        if row:
            return row
        # Check jersey_number match
        row = conn.execute(
            f"SELECT * FROM rosters WHERE (jersey_number = ? OR CAST(jersey_number AS INTEGER) = ?) {school_filter} ORDER BY CAST(jersey_number AS INTEGER) ASC LIMIT 1;",
            [str(p_val), p_val] + params_prefix,
        ).fetchone()
        if row:
            return row

    # 3. Athlete ID UUID match
    row = conn.execute(
        f"SELECT * FROM rosters WHERE athlete_id = ? {school_filter} LIMIT 1;",
        [raw] + params_prefix,
    ).fetchone()
    if row:
        return row

    # 4. Exact player name match
    row = conn.execute(
        f"SELECT * FROM rosters WHERE LOWER(player_name) = ? {school_filter} LIMIT 1;",
        [raw.lower()] + params_prefix,
    ).fetchone()
    if row:
        return row

    # 5. Fuzzy player name match
    row = conn.execute(
        f"SELECT * FROM rosters WHERE LOWER(player_name) LIKE ? {school_filter} LIMIT 1;",
        [f"%{raw.lower()}%"] + params_prefix,
    ).fetchone()
    return row


def init_participation_table():
    try:
        conn = get_db_connection()
        # Ensure short_code column exists on play_by_play
        try:
            conn.execute("ALTER TABLE play_by_play ADD COLUMN short_code TEXT;")
        except sqlite3.OperationalError:
            pass
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pbp_short_code ON play_by_play(short_code);")

        # Ensure player_code column exists on rosters
        try:
            conn.execute("ALTER TABLE rosters ADD COLUMN player_code TEXT;")
        except sqlite3.OperationalError:
            pass
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rosters_player_code ON rosters(player_code);")

        conn.execute("""
        CREATE TABLE IF NOT EXISTS play_participation (
            participation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            play_id INTEGER NOT NULL,
            athlete_id TEXT,
            player_name TEXT NOT NULL,
            jersey_number TEXT,
            position TEXT,
            team TEXT NOT NULL,
            player_code TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (play_id) REFERENCES play_by_play(play_id) ON DELETE CASCADE,
            UNIQUE(play_id, player_name)
        );
        """)
        try:
            conn.execute("ALTER TABLE play_participation ADD COLUMN player_code TEXT;")
        except sqlite3.OperationalError:
            pass

        conn.execute("CREATE INDEX IF NOT EXISTS idx_participation_play_id ON play_participation(play_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_participation_player_name ON play_participation(player_name);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_participation_team ON play_participation(team);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_participation_player_code ON play_participation(player_code);")

        # Team Depth Chart overrides table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS team_depth_chart (
            depth_id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_name TEXT NOT NULL,
            unit TEXT NOT NULL,
            position_code TEXT NOT NULL,
            depth_rank INTEGER NOT NULL,
            player_code TEXT NOT NULL,
            player_name TEXT NOT NULL,
            jersey_number TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(school_name, position_code, depth_rank)
        );
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_depth_school ON team_depth_chart(school_name);")

        conn.commit()
        ensure_player_codes(conn)
        conn.close()
    except Exception as e:
        print(f"Warning: could not initialize database tables: {e}")


init_participation_table()


def fetch_html(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, verify=False, timeout=30)
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"MaxPreps returned status {resp.status_code} for {url}",
        )
    return resp.text


def parse_6a_standings_and_links():
    html = fetch_html(CLASS_6A_URL)
    soup = BeautifulSoup(html, "html.parser")

    # 1. Extract team URLs mapped by team name
    team_url_map = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        name = a.get_text(strip=True)
        if (
            "/fl/" in href
            and "/football/" in href
            and "class-6a" not in href
            and name != "Florida"
        ):
            full_url = (
                f"https://www.maxpreps.com{href}" if href.startswith("/") else href
            )
            if name and name not in team_url_map:
                team_url_map[name] = full_url

    # 2. Parse the HTML Standings Table
    tables = pd.read_html(StringIO(html))
    if not tables:
        raise HTTPException(
            status_code=404, detail="No standings table found on MaxPreps page."
        )

    df = tables[0]

    # Flatten multi-level columns
    if isinstance(df.columns, pd.MultiIndex):
        flat_cols = []
        for top, bottom in df.columns:
            if "Unnamed" in str(top):
                flat_cols.append(str(bottom).strip())
            else:
                flat_cols.append(f"{str(top).strip()}_{str(bottom).strip()}")
        df.columns = flat_cols

    # Add derived analytics metrics
    if "Overall_PF" in df.columns and "Overall_PA" in df.columns:
        df["Overall_PF"] = pd.to_numeric(df["Overall_PF"], errors="coerce")
        df["Overall_PA"] = pd.to_numeric(df["Overall_PA"], errors="coerce")
        df["Overall_Point_Diff"] = df["Overall_PF"] - df["Overall_PA"]

    if "Class_PF" in df.columns and "Class_PA" in df.columns:
        df["Class_PF"] = pd.to_numeric(df["Class_PF"], errors="coerce")
        df["Class_PA"] = pd.to_numeric(df["Class_PA"], errors="coerce")
        df["Class_Point_Diff"] = df["Class_PF"] - df["Class_PA"]

    # Map team profile URLs and derived sub-pages
    df["Profile_URL"] = df["Team"].map(team_url_map)
    df["Roster_URL"] = df["Profile_URL"].apply(
        lambda u: u.rstrip("/") + "/roster/" if pd.notna(u) else None
    )
    df["Schedule_URL"] = df["Profile_URL"].apply(
        lambda u: u.rstrip("/") + "/schedule/" if pd.notna(u) else None
    )
    df["Stats_URL"] = df["Profile_URL"].apply(
        lambda u: u.rstrip("/") + "/stats/" if pd.notna(u) else None
    )

    return df


@app.get("/")
def root(request: Request, format: Optional[str] = None):
    accept = request.headers.get("accept", "")
    # If opened directly by a web browser, serve the interactive scouting dashboard
    if format != "json" and accept.startswith("text/html"):
        return HTMLResponse(content=load_dashboard_html())

    return {
        "api": "Florida Class 6A Football Analytics API (Secured)",
        "version": "3.1.0",
        "dashboard_url": "/dashboard",
        "authentication": {
            "status": "active",
            "type": "Passkey / API Key",
            "instruction": "All /api/* endpoints require a passkey. Pass via header 'X-API-Key: <key>' or query parameter '?passkey=<key>'.",
            "swagger_docs": "Visit /docs and click the green 'Authorize' button to authenticate.",
        },
        "database_stats": {
            "teams_tracked": 81,
            "game_scores_ingested": 425,
            "leaderboard_athletes": 1413,
            "roster_athletes": 5024,
        },
        "endpoints": {
            "/dashboard": "Interactive visual scouting dashboard & matchup simulator",
            "/api/standings": "Class 6A standings with point differentials and team URLs",
            "/api/rankings": "Statewide Class 6A power rankings, official MaxPreps ratings & SOS",
            "/api/stats/categories": "Lists all 17 available statistical leaderboard categories",
            "/api/stats/leaders": "Statewide leaders across any category (Passing, Rushing, Tackles, etc.)",
            "/api/matchup/{team1}/{team2}": "Head-to-head comparison, common opponents, and point spread predictor",
            "/api/team/{team_name}/roster": "Instant roster lookup for any 6A team (5,000+ players in DB)",
            "/api/team/{team_name}/schedule": "Team schedule, game-by-game results, and score margins",
            "/api/rosters/search": "Search players statewide by position, class year, height, weight, school",
            "/api/play-by-play/upload": "POST: Upload Hudl play-by-play CSV (success metric left undefined)",
            "/api/play-by-play/{team_name}": "GET: Retrieve play-by-play logs for a specific team",
            "/upload": "Browser HTML upload interface for Hudl CSV files",
        },
    }


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    """Serves the interactive web and desktop scouting dashboard."""
    return HTMLResponse(content=load_dashboard_html())


@api_router.get("/standings")
def get_standings(
    min_overall_pct: float = Query(
        0.0, description="Filter teams by minimum overall win percentage"
    ),
):
    df = parse_6a_standings_and_links()
    if "Overall_PCT" in df.columns:
        df["Overall_PCT"] = pd.to_numeric(df["Overall_PCT"], errors="coerce")
        df = df[df["Overall_PCT"] >= min_overall_pct]

    records = df.where(pd.notnull(df), None).to_dict(orient="records")
    return {"count": len(records), "standings": records}


@api_router.get("/rankings")
def get_power_rankings(limit: int = 81):
    """Returns statewide Class 6A rankings with official ratings and SOS from SQLite."""
    try:
        conn = get_db_connection()
        rows = conn.execute(
            """
            SELECT official_rank, school_name, overall_wins || '-' || overall_losses AS record,
                   ROUND(overall_pct, 3) AS win_pct, maxpreps_rating, strength_of_schedule,
                   rank_movement, points_for, points_against, point_differential,
                   ROUND(ppg, 1) AS scoring_offense, ROUND(papg, 1) AS scoring_defense, streak,
                   mascot_url
            FROM teams
            WHERE maxpreps_rating IS NOT NULL
            ORDER BY official_rank ASC
            LIMIT ?;
            """,
            (limit,),
        ).fetchall()
        rankings = [dict(row) for row in rows]
        conn.close()
        return {"total_teams": len(rankings), "rankings": rankings}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")


@api_router.get("/stats/categories")
def get_stat_categories():
    """Returns all 17 distinct stat categories available in the database."""
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT group_name, subgroup_name, stat_header, COUNT(*) as player_count
        FROM player_leaderboards
        GROUP BY group_name, subgroup_name, stat_header
        ORDER BY group_name, subgroup_name;
        """
    ).fetchall()
    cats = [dict(r) for r in rows]
    conn.close()
    return {"total_categories": len(cats), "categories": cats}


@api_router.get("/stats/leaders")
def get_statewide_leaders(subgroup: Optional[str] = None, limit: int = 25):
    """Returns top ranked players in any of the 17 categories (e.g. Passing, Rushing, Tackles, Sacks)."""
    try:
        conn = get_db_connection()
        if subgroup:
            query = """
            SELECT rank, player_name, school_name, position, stat_header, primary_stat,
                   stat_details_json, athlete_url
            FROM player_leaderboards
            WHERE LOWER(subgroup_name) = LOWER(?)
            ORDER BY rank ASC
            LIMIT ?;
            """
            rows = conn.execute(query, (subgroup.strip(), limit)).fetchall()
        else:
            query = """
            SELECT group_name, subgroup_name, rank, player_name, school_name, position,
                   stat_header, primary_stat, stat_details_json, athlete_url
            FROM player_leaderboards
            WHERE rank <= 5
            ORDER BY group_name, subgroup_name, rank ASC
            LIMIT ?;
            """
            rows = conn.execute(query, (limit,)).fetchall()

        results = []
        for r in rows:
            item = dict(r)
            if item.get("stat_details_json"):
                try:
                    item["stat_details"] = json.loads(item["stat_details_json"])
                except Exception:
                    pass
            results.append(item)
        conn.close()
        return {"count": len(results), "leaders": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {e}")


@api_router.get("/rosters/search")
def search_rosters(
    position: Optional[str] = Query(None, description="e.g. QB, WR, OL, DE, LB, CB"),
    class_year: Optional[str] = Query(None, description="e.g. Sr., Jr., So., Fr., 12, 11"),
    min_weight: Optional[int] = Query(None, description="Minimum weight in lbs"),
    min_height_inches: Optional[int] = Query(None, description="Minimum height in inches (e.g. 72 = 6'0\")"),
    school_name: Optional[str] = Query(None, description="Filter by school name"),
    team: Optional[str] = Query(None, description="Alias for school_name"),
    player_code: Optional[str] = Query(None, description="Filter by clean Player ID e.g. 'FPC_010'"),
    player_id: Optional[str] = Query(None, description="Alias for player_code e.g. 'FPC_010'"),
    q: Optional[str] = Query(None, description="General search by player_code, player name, or jersey number"),
    limit: int = 50,
):
    """Search through 5,000+ players across Florida Class 6A high schools with instant Player ID lookup."""
    conn = get_db_connection()
    ensure_player_codes(conn)
    conditions = ["1=1"]
    params = []

    target_code = player_code or player_id
    if target_code:
        conditions.append("(player_code = ? OR UPPER(player_code) = ?)")
        params.extend([target_code.strip().upper(), target_code.strip().upper()])

    if q and q.strip():
        q_clean = q.strip()
        num_clean = q_clean.lstrip("#")
        conditions.append(
            "(LOWER(player_name) LIKE ? OR UPPER(player_code) LIKE ? OR jersey_number = ?)"
        )
        params.extend([f"%{q_clean.lower()}%", f"%{q_clean.upper()}%", num_clean])

    if position:
        conditions.append("LOWER(positions) LIKE ?")
        params.append(f"%{position.lower()}%")
    if class_year:
        conditions.append("LOWER(class_year) LIKE ?")
        params.append(f"%{class_year.lower()}%")
    if min_weight:
        conditions.append("weight_lbs >= ?")
        params.append(min_weight)
    if min_height_inches:
        conditions.append("height_inches >= ?")
        params.append(min_height_inches)
    
    target_school = school_name or team
    if target_school:
        conditions.append("LOWER(school_name) LIKE ?")
        params.append(f"%{target_school.lower()}%")

    sql = f"""
    SELECT athlete_id, player_code, player_name, school_name, jersey_number, positions,
           height_str, weight_lbs, class_year, athlete_url
    FROM rosters
    WHERE {" AND ".join(conditions)}
    ORDER BY school_name, CAST(jersey_number AS INTEGER) ASC, player_name ASC
    LIMIT ?;
    """
    params.append(limit)

    rows = conn.execute(sql, params).fetchall()
    results = [dict(r) for r in rows]
    conn.close()
    return {"matches": len(results), "players": results, "results": results}


@api_router.get("/team/{team_name}/roster")
def get_team_roster(team_name: str):
    """Instant lookup from SQLite database with clean Player IDs (e.g. FPC_010)."""
    conn = get_db_connection()
    ensure_player_codes(conn)
    rows = conn.execute(
        """
        SELECT athlete_id, player_code, school_name, player_name, jersey_number, positions,
               height_str, weight_lbs, class_year, athlete_url
        FROM rosters
        WHERE LOWER(school_name) LIKE ?
        ORDER BY CAST(jersey_number AS INTEGER) ASC, player_name ASC;
        """,
        (f"%{team_name.strip().lower()}%",),
    ).fetchall()

    if rows:
        players = [dict(r) for r in rows]
        conn.close()
        return {
            "source": "database",
            "team": rows[0]["school_name"] if rows else team_name,
            "team_code": get_team_code(rows[0]["school_name"]) if rows else "PLY",
            "player_count": len(players),
            "roster": players,
        }
    conn.close()

    # Fallback to live parse if not in DB
    df_standings = parse_6a_standings_and_links()
    match = df_standings[df_standings["Team"].str.lower() == team_name.strip().lower()]
    if match.empty:
        raise HTTPException(status_code=404, detail=f"Team '{team_name}' not found.")

    roster_url = match.iloc[0]["Roster_URL"]
    html = fetch_html(roster_url)
    try:
        tables = pd.read_html(StringIO(html))
        records = tables[0].where(pd.notnull(tables[0]), None).to_dict(orient="records")
        return {
            "source": "live_scrape",
            "team": match.iloc[0]["Team"],
            "player_count": len(records),
            "roster": records,
        }
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"No roster table found: {e}")


# --- DEPTH CHART CONFIGURATION & ENGINE ---

class DepthChartReorderItem(BaseModel):
    position_code: str
    player_codes: List[str]


DEPTH_CHART_POSITIONS = {
    "offense": [
        {"code": "QB", "name": "Quarterback", "field_label": "QB", "x": 50, "y": 78, "match": ["QB"], "group": "QB"},
        {"code": "RB", "name": "Running Back", "field_label": "RB", "x": 50, "y": 88, "match": ["RB", "FB", "TB", "HB"], "group": "RB"},
        {"code": "WR1", "name": "Wide Receiver (X)", "field_label": "WR (X)", "x": 14, "y": 68, "match": ["WR", "SB"], "group": "WR"},
        {"code": "WR2", "name": "Wide Receiver (Z)", "field_label": "WR (Z)", "x": 86, "y": 68, "match": ["WR", "SB"], "group": "WR"},
        {"code": "SLOT", "name": "Slot Receiver (Y)", "field_label": "SLOT", "x": 26, "y": 72, "match": ["WR", "SB", "TE"], "group": "WR"},
        {"code": "TE", "name": "Tight End (Y)", "field_label": "TE", "x": 74, "y": 68, "match": ["TE"], "group": "TE"},
        {"code": "LT", "name": "Left Tackle", "field_label": "LT", "x": 34, "y": 68, "match": ["OT", "T", "LT", "OL"], "group": "OT"},
        {"code": "LG", "name": "Left Guard", "field_label": "LG", "x": 42, "y": 68, "match": ["G", "OG", "LG", "OL"], "group": "OG"},
        {"code": "C", "name": "Center", "field_label": "C", "x": 50, "y": 68, "match": ["C", "OL"], "group": "C"},
        {"code": "RG", "name": "Right Guard", "field_label": "RG", "x": 58, "y": 68, "match": ["G", "OG", "RG", "OL"], "group": "OG"},
        {"code": "RT", "name": "Right Tackle", "field_label": "RT", "x": 66, "y": 68, "match": ["OT", "T", "RT", "OL"], "group": "OT"},
    ],
    "defense": [
        {"code": "LDE", "name": "Left Defensive End", "field_label": "LDE", "x": 30, "y": 48, "match": ["DE", "DL", "EDGE"], "group": "DE"},
        {"code": "DT", "name": "Defensive Tackle (3-Tech)", "field_label": "DT", "x": 42, "y": 50, "match": ["DT", "DL", "NG"], "group": "DT"},
        {"code": "NT", "name": "Nose Tackle (1-Tech)", "field_label": "NT", "x": 58, "y": 50, "match": ["DT", "DL", "NT", "NG"], "group": "DT"},
        {"code": "RDE", "name": "Right Defensive End", "field_label": "RDE", "x": 70, "y": 48, "match": ["DE", "DL", "EDGE"], "group": "DE"},
        {"code": "WLB", "name": "Weakside Linebacker (Will)", "field_label": "WLB", "x": 36, "y": 38, "match": ["OLB", "LB", "WLB"], "group": "OLB"},
        {"code": "MLB", "name": "Middle Linebacker (Mike)", "field_label": "MLB", "x": 50, "y": 38, "match": ["MLB", "ILB", "LB"], "group": "MLB"},
        {"code": "SLB", "name": "Strongside Linebacker (Sam) / Nickel", "field_label": "SLB / NKL", "x": 64, "y": 38, "match": ["OLB", "LB", "SLB", "CB", "SS"], "group": "OLB"},
        {"code": "LCB", "name": "Left Cornerback (CB1)", "field_label": "LCB", "x": 12, "y": 34, "match": ["CB", "DB"], "group": "CB"},
        {"code": "RCB", "name": "Right Cornerback (CB2)", "field_label": "RCB", "x": 88, "y": 34, "match": ["CB", "DB"], "group": "CB"},
        {"code": "FS", "name": "Free Safety", "field_label": "FS", "x": 38, "y": 18, "match": ["FS", "S", "DB"], "group": "SAF"},
        {"code": "SS", "name": "Strong Safety", "field_label": "SS", "x": 62, "y": 18, "match": ["SS", "S", "DB"], "group": "SAF"},
    ],
    "special_teams": [
        {"code": "K", "name": "Placekicker (PK)", "field_label": "K", "x": 50, "y": 92, "match": ["K", "PK"], "group": "K"},
        {"code": "P", "name": "Punter", "field_label": "P", "x": 38, "y": 92, "match": ["P", "K"], "group": "P"},
        {"code": "LS", "name": "Long Snapper", "field_label": "LS", "x": 62, "y": 92, "match": ["LS", "C", "OL"], "group": "LS"},
        {"code": "KR", "name": "Kick Returner", "field_label": "KR", "x": 42, "y": 10, "match": ["CB", "WR", "RB"], "group": "RET"},
        {"code": "PR", "name": "Punt Returner", "field_label": "PR", "x": 58, "y": 10, "match": ["CB", "WR", "RB"], "group": "RET"},
    ]
}


def build_team_depth_chart(conn: sqlite3.Connection, team_name: str) -> dict:
    ensure_player_codes(conn)
    clean_team = team_name.strip().lower()

    # Query full team roster
    roster_rows = conn.execute(
        """
        SELECT athlete_id, player_code, school_name, player_name, jersey_number, positions,
               height_str, weight_lbs, class_year, athlete_url
        FROM rosters
        WHERE LOWER(school_name) LIKE ?
        ORDER BY CAST(jersey_number AS INTEGER) ASC, jersey_number ASC, player_name ASC;
        """,
        (f"%{clean_team}%",),
    ).fetchall()

    if not roster_rows:
        return {"team": team_name, "player_count": 0, "units": {}}

    real_school = roster_rows[0]["school_name"]
    team_code = get_team_code(real_school)

    # Query logged snaps
    snaps_rows = conn.execute(
        """
        SELECT player_name, COUNT(*) as snaps
        FROM play_participation
        WHERE LOWER(team) LIKE ?
        GROUP BY player_name;
        """,
        (f"%{clean_team}%",),
    ).fetchall()
    snaps_map = {r["player_name"].lower(): r["snaps"] for r in snaps_rows}

    # Query custom overrides
    overrides = conn.execute(
        """
        SELECT position_code, depth_rank, player_code, player_name
        FROM team_depth_chart
        WHERE LOWER(school_name) = LOWER(?);
        """,
        (real_school,),
    ).fetchall()
    override_map = {}
    for o in overrides:
        pos_c = o["position_code"]
        if pos_c not in override_map:
            override_map[pos_c] = {}
        override_map[pos_c][o["player_code"]] = o["depth_rank"]

    class_weights = {"sr": 4, "12": 4, "jr": 3, "11": 3, "so": 2, "10": 2, "fr": 1, "9": 1}

    def get_cw(cy):
        if not cy: return 0
        return class_weights.get(str(cy).lower().replace(".", "").strip(), 0)

    def safe_jnum(j):
        try:
            return int(j)
        except:
            return 999

    # Pre-rank players by group
    group_pools = {}
    for p in roster_rows:
        pos_list = [x.strip().upper() for x in (p["positions"] or "").split(",") if x.strip()]
        s_count = snaps_map.get(p["player_name"].lower(), 0)
        cw = get_cw(p["class_year"])
        j_num = safe_jnum(p["jersey_number"])

        p_info = {
            "athlete_id": p["athlete_id"],
            "player_code": p["player_code"],
            "player_name": p["player_name"],
            "jersey_number": p["jersey_number"] or "-",
            "positions": p["positions"] or "-",
            "height_str": p["height_str"] or "-",
            "weight_lbs": p["weight_lbs"] or "-",
            "class_year": p["class_year"] or "-",
            "snaps": s_count,
            "athlete_url": p["athlete_url"],
        }

        # Check all possible group affinities
        affinities = []
        if any(t in pos_list for t in ["QB"]): affinities.append("QB")
        if any(t in pos_list for t in ["RB", "FB", "TB", "HB"]): affinities.append("RB")
        if any(t in pos_list for t in ["WR", "SB"]): affinities.append("WR")
        if any(t in pos_list for t in ["TE"]): affinities.append("TE")
        if any(t in pos_list for t in ["OT", "T", "LT", "RT", "OL"]): affinities.append("OT")
        if any(t in pos_list for t in ["G", "OG", "LG", "RG", "OL"]): affinities.append("OG")
        if any(t in pos_list for t in ["C", "OL"]): affinities.append("C")
        if any(t in pos_list for t in ["DE", "DL", "EDGE"]): affinities.append("DE")
        if any(t in pos_list for t in ["DT", "DL", "NG", "NT"]): affinities.append("DT")
        if any(t in pos_list for t in ["OLB", "LB", "WLB", "SLB"]): affinities.append("OLB")
        if any(t in pos_list for t in ["MLB", "ILB", "LB"]): affinities.append("MLB")
        if any(t in pos_list for t in ["CB", "DB"]): affinities.append("CB")
        if any(t in pos_list for t in ["FS", "SS", "S", "DB"]): affinities.append("SAF")
        if any(t in pos_list for t in ["K", "PK"]): affinities.append("K")
        if any(t in pos_list for t in ["P", "K"]): affinities.append("P")
        if any(t in pos_list for t in ["LS", "C", "OL"]): affinities.append("LS")
        if any(t in pos_list for t in ["CB", "WR", "RB"]): affinities.append("RET")

        for aff in affinities:
            if aff not in group_pools:
                group_pools[aff] = []
            group_pools[aff].append((s_count, cw, j_num, p_info))

    # Sort each group pool
    for grp in group_pools:
        group_pools[grp].sort(key=lambda x: (x[0], x[1], -x[2]), reverse=True)

    # Distribute group pools into positions
    units_result = {}
    starters_list = []

    for unit_name, pos_configs in DEPTH_CHART_POSITIONS.items():
        # Track position index within each group (e.g. WR1 is 0, WR2 is 1, SLOT is 2)
        group_pos_indices = {}
        for cfg in pos_configs:
            grp = cfg["group"]
            group_pos_indices[grp] = group_pos_indices.get(grp, 0) + 1

        # Track assignment offset
        group_offsets = {}
        positions_out = []

        for cfg in pos_configs:
            pos_code = cfg["code"]
            grp = cfg["group"]
            pool = group_pools.get(grp, [])
            total_slots_for_group = group_pos_indices.get(grp, 1)
            offset = group_offsets.get(grp, 0)
            group_offsets[grp] = offset + 1

            pos_overrides = override_map.get(pos_code, {})

            # Interleaved distribution so positions sharing a group get distinct starters
            assigned_candidates = []
            if total_slots_for_group > 1:
                assigned_candidates = [pool[i][3] for i in range(offset, len(pool), total_slots_for_group)]
            else:
                assigned_candidates = [item[3] for item in pool]

            depth_list = []
            for p in assigned_candidates:
                p_copy = dict(p)
                custom_rank = pos_overrides.get(p["player_code"])
                p_copy["manual_rank"] = custom_rank
                depth_list.append(p_copy)

            if pos_overrides:
                depth_list.sort(key=lambda x: (x["manual_rank"] if x["manual_rank"] is not None else 999, -x["snaps"]))

            # Finalize depth ranks
            final_depth = []
            for r_idx, p_item in enumerate(depth_list):
                rank = r_idx + 1
                is_st = (rank == 1)
                str_lbl = "Starter (1st String)" if rank == 1 else (f"{rank}nd String" if rank == 2 else (f"{rank}rd String" if rank == 3 else f"{rank}th String / Reserves"))
                p_item["depth_rank"] = rank
                p_item["is_starter"] = is_st
                p_item["depth_label"] = str_lbl
                p_item["position_code"] = pos_code
                final_depth.append(p_item)
                if is_st:
                    starters_list.append(p_item)

            positions_out.append({
                "code": pos_code,
                "name": cfg["name"],
                "field_label": cfg["field_label"],
                "x": cfg["x"],
                "y": cfg["y"],
                "group": grp,
                "starter": final_depth[0] if final_depth else None,
                "depth_count": len(final_depth),
                "players": final_depth,
            })

        units_result[unit_name] = {
            "name": unit_name.replace("_", " ").title(),
            "positions_count": len(positions_out),
            "positions": positions_out,
        }

    return {
        "status": "success",
        "team": real_school,
        "team_code": team_code,
        "total_roster": len(roster_rows),
        "starters_count": len(starters_list),
        "units": units_result,
        "starters": starters_list,
    }


@api_router.get("/team/{team_name}/depth-chart")
def get_team_depth_chart(team_name: str):
    """
    Returns coaching depth chart for Offense, Defense, and Special Teams
    with Player IDs, snap counts, 1st/2nd/3rd string hierarchy, and formation field coordinates.
    """
    conn = get_db_connection()
    dc = build_team_depth_chart(conn, team_name)
    conn.close()
    if not dc or dc.get("total_roster", 0) == 0:
        raise HTTPException(status_code=404, detail=f"Roster for '{team_name}' not found.")
    return dc


@api_router.post("/team/{team_name}/depth-chart/reorder")
def reorder_team_depth_chart(team_name: str, req: DepthChartReorderItem):
    """
    Persists manual depth chart promotion / reordering for a specific position (e.g. QB, RB, WR1).
    """
    conn = get_db_connection()
    ensure_player_codes(conn)
    cursor = conn.cursor()

    # Verify team exists
    r_check = conn.execute("SELECT DISTINCT school_name FROM rosters WHERE LOWER(school_name) LIKE ? LIMIT 1;", (f"%{team_name.strip().lower()}%",)).fetchone()
    if not r_check:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Team '{team_name}' not found.")
    real_school = r_check["school_name"]

    pos = req.position_code.strip().upper()
    # Delete existing overrides for this position
    cursor.execute("DELETE FROM team_depth_chart WHERE LOWER(school_name) = LOWER(?) AND position_code = ?;", (real_school, pos))

    unit_name = "offense"
    for u, p_list in DEPTH_CHART_POSITIONS.items():
        if any(p["code"] == pos for p in p_list):
            unit_name = u
            break

    inserted = []
    for rank_idx, p_code in enumerate(req.player_codes):
        p_row = conn.execute("SELECT athlete_id, player_code, player_name, jersey_number FROM rosters WHERE LOWER(school_name) = LOWER(?) AND (player_code = ? OR UPPER(player_code) = ?);", (real_school, p_code.strip().upper(), p_code.strip().upper())).fetchone()
        if p_row:
            rank = rank_idx + 1
            cursor.execute("""
                INSERT INTO team_depth_chart (school_name, unit, position_code, depth_rank, player_code, player_name, jersey_number)
                VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (real_school, unit_name, pos, rank, p_row["player_code"], p_row["player_name"], p_row["jersey_number"]))
            inserted.append({"rank": rank, "player_code": p_row["player_code"], "player_name": p_row["player_name"]})

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "team": real_school,
        "position_code": pos,
        "updated_count": len(inserted),
        "depth": inserted,
        "message": f"Successfully updated depth order for {pos}.",
    }


@api_router.delete("/team/{team_name}/depth-chart")
def reset_team_depth_chart(team_name: str, position_code: Optional[str] = None):
    """
    Resets manual depth chart overrides back to automated snap-count / class-year hierarchy.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    if position_code:
        cursor.execute("DELETE FROM team_depth_chart WHERE LOWER(school_name) LIKE ? AND position_code = ?;", (f"%{team_name.strip().lower()}%", position_code.strip().upper()))
    else:
        cursor.execute("DELETE FROM team_depth_chart WHERE LOWER(school_name) LIKE ?;", (f"%{team_name.strip().lower()}%",))
    count = cursor.rowcount
    conn.commit()
    conn.close()
    return {"status": "success", "team": team_name, "cleared_overrides": count, "message": "Depth chart reset to automated rankings."}


@api_router.get("/team/{team_name}/schedule")
def get_team_schedule(
    team_name: str,
    season: Optional[str] = Query("2026", description="Season year (e.g. '2026', '2024', or 'all')"),
    passkey: Optional[str] = Depends(verify_passkey),
):
    """Retrieves schedule and game scores from database with season filtering."""
    conn = get_db_connection()
    clean_team = team_name.strip().lower()

    # Query all available seasons for this team
    years_rows = conn.execute(
        """
        SELECT DISTINCT SUBSTR(date, 1, 4) as yr
        FROM game_scores
        WHERE (LOWER(home_team) LIKE ? OR LOWER(away_team) LIKE ?)
          AND date IS NOT NULL AND date != ''
        ORDER BY yr DESC;
        """,
        (f"%{clean_team}%", f"%{clean_team}%"),
    ).fetchall()
    available_seasons = [r["yr"] for r in years_rows if r["yr"]]
    if "2026" not in available_seasons:
        available_seasons.insert(0, "2026")

    # Build query based on season
    query = """
        SELECT game_id, date, home_team, home_score, away_team, away_score, margin, winner
        FROM game_scores
        WHERE (LOWER(home_team) LIKE ? OR LOWER(away_team) LIKE ?)
    """
    params = [f"%{clean_team}%", f"%{clean_team}%"]

    if season and season.lower() != "all":
        query += " AND SUBSTR(date, 1, 4) = ?"
        params.append(season.strip())

    query += " ORDER BY date ASC;"

    rows = conn.execute(query, tuple(params)).fetchall()

    if rows:
        games = [dict(r) for r in rows]
        conn.close()
        return {
            "source": "database",
            "team": team_name,
            "season": season or "2026",
            "available_seasons": available_seasons,
            "games_count": len(games),
            "schedule": games,
        }
    conn.close()

    # If asking for a previous season that has no entries, return empty list cleanly
    if season and season.lower() != "2026" and season.lower() != "all":
        return {
            "source": "database",
            "team": team_name,
            "season": season,
            "available_seasons": available_seasons,
            "games_count": 0,
            "schedule": [],
        }

    # Fallback to scrape for current season if db has no games
    try:
        df_standings = parse_6a_standings_and_links()
        match = df_standings[df_standings["Team"].str.lower() == clean_team]
        if match.empty:
            return {
                "source": "database",
                "team": team_name,
                "season": season or "2026",
                "available_seasons": available_seasons,
                "games_count": 0,
                "schedule": [],
            }
        schedule_url = match.iloc[0]["Schedule_URL"]
        html = fetch_html(schedule_url)
        tables = pd.read_html(StringIO(html))
        records = tables[0].where(pd.notnull(tables[0]), None).to_dict(orient="records")
        return {
            "source": "live_scrape",
            "team": match.iloc[0]["Team"],
            "season": "2026",
            "available_seasons": available_seasons,
            "games_count": len(records),
            "schedule": records,
        }
    except Exception:
        return {
            "source": "database",
            "team": team_name,
            "season": season or "2026",
            "available_seasons": available_seasons,
            "games_count": 0,
            "schedule": [],
        }


@api_router.get("/matchup/{team1}/{team2}")
def get_matchup_comparison(
    team1: str,
    team2: str,
    venue: str = Query("team_a_home", description="Venue location: 'team_a_home', 'team_b_home', or 'neutral'"),
    season: Optional[str] = Query("2026", description="Season year for common opponents")
):
    """
    Compares two Class 6A teams head-to-head using a deterministic, calibrated rating model:
    - Official MaxPreps Rating & Strength of Schedule (SOS)
    - Venue-calibrated Implied Point Spread (Home Field Advantage: +/-2.5 pts)
    - Projected Scores & Win Probability Percentage (logistic power model)
    - Transparent Model Breakdown (Base Rating Diff, HFA, SOS Quality Adjustment)
    - All-time Head-to-Head series record and multi-year game logs
    - Common opponents comparison
    """
    conn = get_db_connection()

    def get_team_stat(t_name):
        return conn.execute(
            """
            SELECT school_name, official_rank, maxpreps_rating, strength_of_schedule,
                   overall_wins || '-' || overall_losses AS record, overall_pct,
                   points_for, points_against, point_differential,
                   ROUND(ppg, 1) AS ppg, ROUND(papg, 1) AS papg, streak, mascot_url
            FROM teams
            WHERE LOWER(school_name) LIKE ?;
            """,
            (f"%{t_name.strip().lower()}%",),
        ).fetchone()

    s1 = get_team_stat(team1)
    s2 = get_team_stat(team2)

    if not s1 or not s2:
        conn.close()
        raise HTTPException(status_code=404, detail="One or both teams not found in database.")

    t1_dict = dict(s1)
    t2_dict = dict(s2)

    # 1. Venue & Home Field Advantage (+2.5 pts for host, 0 for neutral)
    if not isinstance(venue, str):
        venue = "team_a_home"
    venue_norm = venue.strip().lower()
    if venue_norm in ("team_a_home", "a_home", "home"):
        hfa = 2.5
        venue_label = f"{t1_dict['school_name']} (Home Field Advantage: +2.5 pts)"
    elif venue_norm in ("team_b_home", "b_home", "away"):
        hfa = -2.5
        venue_label = f"{t2_dict['school_name']} (Home Field Advantage: +2.5 pts)"
    else:
        hfa = 0.0
        venue_label = "Neutral Field (0.0 pts)"

    # 2. Base Rating Differential
    r1 = t1_dict.get("maxpreps_rating") or 0.0
    r2 = t2_dict.get("maxpreps_rating") or 0.0
    rating_diff = round(r1 - r2, 1)

    # 3. Strength of Schedule (SOS) Quality Calibration
    sos1 = t1_dict.get("strength_of_schedule") or 0.0
    sos2 = t2_dict.get("strength_of_schedule") or 0.0
    sos_diff = round(sos1 - sos2, 1)
    sos_adj = round(max(-3.0, min(3.0, 0.15 * sos_diff)), 1)

    # 4. Net Point Spread (positive = Team A favored, negative = Team B favored)
    net_spread_a = round(rating_diff + hfa + sos_adj, 1)

    if net_spread_a > 0:
        favored_team = t1_dict["school_name"]
        spread_display = f"{t1_dict['school_name']} by ~{abs(net_spread_a)} pts"
    elif net_spread_a < 0:
        favored_team = t2_dict["school_name"]
        spread_display = f"{t2_dict['school_name']} by ~{abs(net_spread_a)} pts"
    else:
        favored_team = "Even"
        spread_display = "Even / Pick'em"

    # 5. Win Probabilities (Logistic sigmoid sports power model)
    win_prob_a = round(1.0 / (1.0 + 10.0 ** (-net_spread_a / 13.5)) * 100, 1)
    win_prob_b = round(100.0 - win_prob_a, 1)

    # 6. Projected Scoring & Over/Under
    ppg1 = t1_dict.get("ppg") or 24.0
    papg1 = t1_dict.get("papg") or 24.0
    ppg2 = t2_dict.get("ppg") or 24.0
    papg2 = t2_dict.get("papg") or 24.0

    proj_a = max(3.0, round(0.5 * (ppg1 + papg2) + 0.5 * hfa + 0.25 * rating_diff, 0))
    proj_b = max(3.0, round(0.5 * (ppg2 + papg1) - 0.5 * hfa - 0.25 * rating_diff, 0))
    projected_total = int(proj_a + proj_b)

    # 7. Historical Head-to-Head Encounters
    h2h_rows = conn.execute(
        """
        SELECT date, home_team, home_score, away_team, away_score, margin, winner
        FROM game_scores
        WHERE (LOWER(home_team) LIKE ? AND LOWER(away_team) LIKE ?)
           OR (LOWER(home_team) LIKE ? AND LOWER(away_team) LIKE ?)
        ORDER BY date DESC;
        """,
        (f"%{team1.strip().lower()}%", f"%{team2.strip().lower()}%", f"%{team2.strip().lower()}%", f"%{team1.strip().lower()}%"),
    ).fetchall()
    h2h = [dict(r) for r in h2h_rows]

    t1_wins = sum(1 for g in h2h if (g.get("winner") or "").lower() in t1_dict["school_name"].lower())
    t2_wins = sum(1 for g in h2h if (g.get("winner") or "").lower() in t2_dict["school_name"].lower())
    ties = len(h2h) - t1_wins - t2_wins
    if len(h2h) > 0:
        if t1_wins > t2_wins:
            series_status = f"{t1_dict['school_name']} leads {t1_wins}-{t2_wins}" + (f"-{ties}" if ties else "")
        elif t2_wins > t1_wins:
            series_status = f"{t2_dict['school_name']} leads {t2_wins}-{t1_wins}" + (f"-{ties}" if ties else "")
        else:
            series_status = f"Series tied {t1_wins}-{t2_wins}" + (f"-{ties}" if ties else "")
    else:
        series_status = "No prior head-to-head games recorded in database"

    # 8. Common Opponents Analysis (Current Season by default)
    season_val = (season or "2026").strip()
    season_clause = "AND SUBSTR(date, 1, 4) = ?" if season_val.lower() != "all" else ""
    common_params = [
        f"%{team1.strip().lower()}%", f"%{team1.strip().lower()}%", f"%{team1.strip().lower()}%", f"%{team1.strip().lower()}%", f"%{team1.strip().lower()}%",
    ]
    if season_val.lower() != "all":
        common_params.append(season_val)
    common_params.extend([
        f"%{team2.strip().lower()}%", f"%{team2.strip().lower()}%", f"%{team2.strip().lower()}%", f"%{team2.strip().lower()}%", f"%{team2.strip().lower()}%",
    ])
    if season_val.lower() != "all":
        common_params.append(season_val)

    common_rows = conn.execute(
        f"""
        WITH team1_games AS (
            SELECT CASE WHEN LOWER(home_team) LIKE ? THEN away_team ELSE home_team END as opp,
                   date, home_score, away_score, winner,
                   CASE WHEN LOWER(home_team) LIKE ? THEN home_score ELSE away_score END as pts_for,
                   CASE WHEN LOWER(home_team) LIKE ? THEN away_score ELSE home_score END as pts_against
            FROM game_scores
            WHERE (LOWER(home_team) LIKE ? OR LOWER(away_team) LIKE ?)
              AND home_score IS NOT NULL AND away_score IS NOT NULL
              {season_clause}
        ),
        team2_games AS (
            SELECT CASE WHEN LOWER(home_team) LIKE ? THEN away_team ELSE home_team END as opp,
                   date, home_score, away_score, winner,
                   CASE WHEN LOWER(home_team) LIKE ? THEN home_score ELSE away_score END as pts_for,
                   CASE WHEN LOWER(home_team) LIKE ? THEN away_score ELSE home_score END as pts_against
            FROM game_scores
            WHERE (LOWER(home_team) LIKE ? OR LOWER(away_team) LIKE ?)
              AND home_score IS NOT NULL AND away_score IS NOT NULL
              {season_clause}
        )
        SELECT g1.opp,
               g1.date as t1_date, g1.pts_for as t1_pts_for, g1.pts_against as t1_pts_against, g1.winner as t1_winner,
               g2.date as t2_date, g2.pts_for as t2_pts_for, g2.pts_against as t2_pts_against, g2.winner as t2_winner
        FROM team1_games g1
        JOIN team2_games g2 ON LOWER(g1.opp) = LOWER(g2.opp)
        ORDER BY g1.date DESC;
        """,
        tuple(common_params)
    ).fetchall()
    common_opponents = [dict(r) for r in common_rows]

    conn.close()

    return {
        "matchup": f"{t1_dict['school_name']} vs {t2_dict['school_name']}",
        "implied_spread": spread_display,
        "favored_team": favored_team,
        "net_spread": net_spread_a,
        "team_a": t1_dict,
        "team_b": t2_dict,
        "projected_scores": {
            "team_a_points": int(proj_a),
            "team_b_points": int(proj_b),
            "projected_total": projected_total,
            "projected_winner": t1_dict["school_name"] if proj_a > proj_b else (t2_dict["school_name"] if proj_b > proj_a else "Tie")
        },
        "win_probabilities": {
            "team_a_pct": win_prob_a,
            "team_b_pct": win_prob_b
        },
        "model_breakdown": {
            "venue": venue_norm,
            "venue_description": venue_label,
            "home_field_advantage_pts": hfa,
            "rating_differential_pts": rating_diff,
            "sos_quality_adjustment_pts": sos_adj,
            "formula_explanation": (
                f"Net Spread ({net_spread_a:+.1f} pts) = Rating Diff ({rating_diff:+.1f}) "
                f"+ Venue HFA ({hfa:+.1f}) + SOS Calibration ({sos_adj:+.1f}). "
                f"Win probability calculated via standardized logistic power curve."
            )
        },
        "series_history": {
            "summary": series_status,
            "total_games": len(h2h),
            "team_a_wins": t1_wins,
            "team_b_wins": t2_wins,
            "ties": ties,
            "games": h2h
        },
        "common_opponents_season": season_val,
        "common_opponents": common_opponents,
        "head_to_head_games": h2h,
    }


# --- PLAY-BY-PLAY UPLOAD, INDEXING & INGESTION ---
def clean_identifier(name: Optional[str]) -> str:
    """Sanitizes names into uppercase alphanumeric indexable keys."""
    if not name:
        return ""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name.strip()).strip("_").upper()
    return cleaned


def safe_int(val, default=None):
    if val is None or pd.isna(val):
        return default
    try:
        s = str(val).strip()
        if s.startswith("+"):
            s = s[1:].strip()
        return int(float(s))
    except (ValueError, TypeError):
        return default


def safe_str(val, default=None):
    if val is None or pd.isna(val):
        return default
    s = str(val).strip()
    return s if s else default


def generate_game_id(
    df: pd.DataFrame,
    team: str,
    opponent: Optional[str] = None,
    provided_game_id: Optional[str] = None,
) -> str:
    """
    Generates an indexable, unique game_id if not already provided.
    Checks CSV for existing GAME_ID or DATE columns; falls back to Team+Opponent+Timestamp+UUID.
    """
    if provided_game_id and provided_game_id.strip():
        return clean_identifier(provided_game_id)

    col_map = {col.strip().upper(): col for col in df.columns}

    # 1. Check for game id in CSV columns
    for candidate in ["GAME_ID", "GAME ID", "GAME_TAG", "GAME", "EVENT_ID", "CONTEST_ID"]:
        if candidate in col_map:
            val = df[col_map[candidate]].dropna()
            if not val.empty and str(val.iloc[0]).strip():
                return clean_identifier(str(val.iloc[0]))

    # 2. Extract date if present in CSV
    date_str = ""
    for candidate in ["GAME DATE", "GAME_DATE", "DATE", "PLAY DATE", "CONTEST_DATE"]:
        if candidate in col_map:
            val = df[col_map[candidate]].dropna()
            if not val.empty and str(val.iloc[0]).strip():
                raw_digits = re.sub(r"[^0-9]", "", str(val.iloc[0]))
                if len(raw_digits) >= 6:
                    date_str = raw_digits[:8]
                    break

    if not date_str:
        date_str = datetime.datetime.now().strftime("%Y%m%d")

    team_clean = clean_identifier(team) or "TEAM"
    opp_clean = clean_identifier(opponent) if opponent else None
    if opp_clean:
        return f"GAME_{team_clean}_VS_{opp_clean}_{date_str}"
    return f"GAME_{team_clean}_{date_str}"


def get_game_number_map(conn: sqlite3.Connection) -> dict:
    """
    Returns a dictionary mapping game_id -> integer game number (1, 2, ...).
    Preserves game numbers already encoded in existing short_code strings (e.g. '001_001' -> 1).
    Orders unassigned games by earliest play_id.
    """
    rows = conn.execute("""
        SELECT game_id, MIN(play_id) AS min_pid, MIN(short_code) AS sample_short
        FROM play_by_play
        GROUP BY game_id
        ORDER BY min_pid ASC;
    """).fetchall()

    mapping = {}
    used_numbers = set()
    unassigned = []

    for r in rows:
        gid = r["game_id"]
        sample = r["sample_short"]
        assigned_num = None
        if sample and "_" in sample:
            prefix = sample.split("_")[0]
            if prefix.isdigit():
                assigned_num = int(prefix)
        if assigned_num is not None and assigned_num not in used_numbers:
            mapping[gid] = assigned_num
            used_numbers.add(assigned_num)
        else:
            unassigned.append(gid)

    next_num = 1
    for gid in unassigned:
        while next_num in used_numbers:
            next_num += 1
        mapping[gid] = next_num
        used_numbers.add(next_num)

    return mapping


def ensure_short_codes(conn: sqlite3.Connection):
    """
    Backfills short_code (e.g. '001_001') for any plays that have short_code IS NULL or empty.
    """
    missing = conn.execute("SELECT COUNT(*) FROM play_by_play WHERE short_code IS NULL OR short_code = '';").fetchone()[0]
    if missing == 0:
        return
    game_map = get_game_number_map(conn)
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT play_id, game_id, play_number
        FROM play_by_play
        WHERE short_code IS NULL OR short_code = ''
        ORDER BY play_id ASC;
    """).fetchall()

    for r in rows:
        gid = r["game_id"]
        g_num = game_map.get(gid, 1)
        p_num = r["play_number"] or (r["play_id"])
        sc = f"{g_num:03d}_{p_num:03d}"
        cursor.execute("UPDATE play_by_play SET short_code = ? WHERE play_id = ?;", (sc, r["play_id"]))
    conn.commit()


def normalize_short_code(code: str) -> Optional[str]:
    """
    Normalizes human input like '1_1', '001_001', '01_05', '001-001', 'game 001 play 001',
    'Game 1 Play 1' into standard format '001_001'.
    """
    if not code:
        return None
    s = str(code).strip()
    m = re.match(r'^GAME\s*(\d+)[\s_-]+PLAY\s*(\d+)$', s, re.IGNORECASE)
    if m:
        return f"{int(m.group(1)):03d}_{int(m.group(2)):03d}"

    m2 = re.match(r'^(\d+)[\s_-](\d+)$', s)
    if m2:
        return f"{int(m2.group(1)):03d}_{int(m2.group(2)):03d}"

    return None


@api_router.post("/play-by-play/upload")
async def upload_play_by_play(
    file: UploadFile = File(...),
    team: str = Form("Flagler Palm Coast"),
    opponent: Optional[str] = Form(None),
    game_id: Optional[str] = Form(None),
):
    """
    Uploads a Hudl play-by-play CSV into SQLite.
    Safely parses all numerical and string fields without crashing on shifted or dirty rows.
    Preserves Offense, Defense, and Special Teams snaps with ODK classification.
    Automatically generates unique, indexable game_id, play_code, and clean short_code (e.g. 001_001).
    NOTE: 'is_success', 'is_explosive_pass', and 'is_explosive_run' are left UNDEFINED (NULL).
    """
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a CSV file.")

    content = await file.read()
    try:
        df = pd.read_csv(StringIO(content.decode("utf-8", errors="ignore")))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not parse CSV: {str(e)}")

    # Drop completely empty rows
    df = df.dropna(how="all")
    if df.empty:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")

    col_map = {col: col.strip().upper() for col in df.columns}
    inv_map = {v: k for k, v in col_map.items()}

    def get_val(possible_keys):
        for k in possible_keys:
            if k in inv_map:
                return df[inv_map[k]]
        return None

    odk_series = get_val(["ODK", "EFFECTIVE_ODK", "O/D/K", "OFF/DEF", "PHASE"])
    down_series = get_val(["DN", "DOWN"])
    dist_series = get_val(["DIST", "DISTANCE", "YARDS TO GO", "TG"])
    gain_series = get_val(["GN/LS", "GAIN", "YARDS", "YDS", "GAIN/LOSS", "YARDS GAINED"])
    type_series = get_val(["PLAY TYPE", "PLAY_TYPE", "PLAY_TYPE_LC", "TYPE", "RUN/PASS"])
    qtr_series = get_val(["QTR", "QUARTER"])
    ydl_series = get_val(["YARD LN", "YARDLINE", "YARD_LINE", "YD LN"])
    desc_series = get_val(["RESULT", "RESULT_LC", "PLAY", "PLAY DESCRIPTION", "DESCRIPTION", "COMMENTS"])
    game_series = get_val(["GAME", "OPPONENT", "OPPONENT_NAME", "MATCHUP"])
    season_series = get_val(["SEASON", "YEAR"])

    # Base Game ID generator
    final_game_id = generate_game_id(df, team, opponent, game_id)

    # Detect existing play number column if available in CSV
    play_num_col = None
    for candidate in [
        "PLAY #", "PLAY_NUM", "PLAY NUMBER", "PLAY NO", "PLAY_NO",
        "SNAP #", "SNAP", "CLIP #", "CLIP NUMBER", "PLAY_ID", "PLAY ID",
    ]:
        if candidate in inv_map:
            play_num_col = inv_map[candidate]
            break

    conn = get_db_connection()
    cursor = conn.cursor()

    # Ensure odk and short_code columns exist
    try:
        cursor.execute("ALTER TABLE play_by_play ADD COLUMN odk TEXT;")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE play_by_play ADD COLUMN short_code TEXT;")
    except sqlite3.OperationalError:
        pass
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_pbp_short_code ON play_by_play(short_code);")

    # Determine game number
    game_map = get_game_number_map(conn)
    if final_game_id in game_map:
        game_num = game_map[final_game_id]
    else:
        game_num = max(game_map.values(), default=0) + 1
        game_map[final_game_id] = game_num

    inserted_count = 0
    seen_play_codes = set()
    first_play_code = None
    first_short_code = None

    for idx, (_, row) in enumerate(df.iterrows()):
        d = safe_int(row[down_series.name]) if down_series is not None else None
        dist = safe_int(row[dist_series.name]) if dist_series is not None else None
        gain = safe_int(row[gain_series.name]) if gain_series is not None else None

        raw_ptype = safe_str(row[type_series.name]) if type_series is not None else None
        ptype = None
        if raw_ptype:
            pl = raw_ptype.lower()
            if "run" in pl or "rush" in pl:
                ptype = "run"
            elif "pass" in pl or "complete" in pl or "incomplete" in pl or "interception" in pl:
                ptype = "pass"
            else:
                ptype = pl

        qtr = safe_int(row[qtr_series.name]) if qtr_series is not None else None
        ydl = safe_int(row[ydl_series.name]) if ydl_series is not None else None
        desc = safe_str(row[desc_series.name]) if desc_series is not None else None

        odk = safe_str(row[odk_series.name]) if odk_series is not None else None
        if odk:
            odk = odk.upper()
            if "OFF" in odk: odk = "O"
            elif "DEF" in odk: odk = "D"
            elif "K" in odk or "S" in odk: odk = "K"
            elif odk not in ("O", "D", "K"): odk = odk[:1]

        # Determine opponent and game_id per row if multiple games are in the CSV
        row_opp = safe_str(row[game_series.name]) if game_series is not None else None
        opp_to_use = row_opp or opponent or "OPPONENT"

        row_season = safe_int(row[season_series.name]) if season_series is not None else None
        if row_opp and row_season:
            row_game_id = f"GAME_{clean_identifier(team)}_{row_season}_VS_{clean_identifier(row_opp)}"
        elif row_opp:
            row_game_id = f"GAME_{clean_identifier(team)}_VS_{clean_identifier(row_opp)}"
        else:
            row_game_id = final_game_id

        if row_game_id != final_game_id:
            if row_game_id in game_map:
                row_game_num = game_map[row_game_id]
            else:
                row_game_num = max(game_map.values(), default=0) + 1
                game_map[row_game_id] = row_game_num
        else:
            row_game_num = game_num

        p_num = safe_int(row[play_num_col]) if play_num_col is not None else (idx + 1)
        if p_num is None:
            p_num = idx + 1

        base_code = f"{row_game_id}_P{p_num:03d}"
        if base_code not in seen_play_codes:
            play_code = base_code
            seen_play_codes.add(base_code)
        else:
            play_code = f"{row_game_id}_P{p_num:03d}_{idx+1}"
            seen_play_codes.add(play_code)

        short_code = f"{row_game_num:03d}_{p_num:03d}"

        if first_play_code is None:
            first_play_code = play_code
            first_short_code = short_code

        raw_json = json.dumps(row.dropna().to_dict(), default=str)

        cursor.execute(
            """
            INSERT INTO play_by_play (
                game_id, team, opponent, quarter, down, distance, yardline,
                play_type, yards_gained, is_success, raw_play_data, description,
                play_number, play_code, is_explosive_pass, is_explosive_run, odk, short_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, NULL, ?, ?)
            """,
            (
                row_game_id,
                team,
                opp_to_use,
                qtr,
                d,
                dist,
                ydl,
                ptype,
                gain,
                raw_json,
                desc,
                p_num,
                play_code,
                odk,
                short_code,
            ),
        )
        inserted_count += 1

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "game_id": final_game_id,
        "game_number": game_num,
        "game_code": f"{game_num:03d}",
        "team": team,
        "opponent": opponent,
        "plays_uploaded": inserted_count,
        "sample_play_code": first_play_code or (f"{final_game_id}_P001" if inserted_count > 0 else None),
        "sample_short_code": first_short_code or (f"{game_num:03d}_001" if inserted_count > 0 else None),
        "metrics_status": {
            "success": "undefined",
            "explosive_pass": "undefined",
            "explosive_run": "undefined",
            "note": "Success, explosive pass, and explosive run definitions are left undefined until user defines custom yardage formulas.",
        },
        "message": (
            f"Successfully indexed {inserted_count} plays with Game ID '{final_game_id}' (Game {game_num:03d}) "
            f"and play code (e.g. '{game_num:03d}_001'). Success, explosive pass, and explosive run metrics left undefined (NULL)."
        ),
    }


@api_router.get("/play-by-play/games/list")
def list_ingested_games(team: Optional[str] = None):
    """Lists all unique game IDs and play counts in the database for indexing and retrieval."""
    conn = get_db_connection()
    if team and team.strip():
        rows = conn.execute(
            """
            SELECT game_id, team, opponent, COUNT(*) AS play_count, MIN(created_at) AS ingested_at
            FROM play_by_play
            WHERE LOWER(team) LIKE ?
            GROUP BY game_id, team, opponent
            ORDER BY ingested_at DESC;
            """,
            (f"%{team.strip().lower()}%",),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT game_id, team, opponent, COUNT(*) AS play_count, MIN(created_at) AS ingested_at
            FROM play_by_play
            GROUP BY game_id, team, opponent
            ORDER BY ingested_at DESC;
            """
        ).fetchall()
    conn.close()
    return {"total_games": len(rows), "games": [dict(r) for r in rows]}


@api_router.get("/play-by-play/play/{play_identifier}")
def get_single_play(play_identifier: str):
    """Look up a specific play by short code (e.g. 001_001), play_code (e.g. GAME_FPC_P001), or numeric play_id."""
    conn = get_db_connection()
    ensure_short_codes(conn)
    play = _resolve_play_record(conn, play_identifier)
    if not play:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Play '{play_identifier}' not found.")

    play_dict = dict(play)
    play_id = play_dict["play_id"]
    raw_row = conn.execute(
        """
        SELECT raw_play_data, created_at, is_success, is_explosive_pass, is_explosive_run
        FROM play_by_play
        WHERE play_id = ?;
        """,
        (play_id,),
    ).fetchone()
    conn.close()

    if raw_row:
        play_dict["created_at"] = raw_row["created_at"]
        play_dict["is_success"] = raw_row["is_success"]
        play_dict["is_explosive_pass"] = raw_row["is_explosive_pass"]
        play_dict["is_explosive_run"] = raw_row["is_explosive_run"]
        if raw_row["raw_play_data"]:
            try:
                play_dict["raw_play_data"] = json.loads(raw_row["raw_play_data"])
            except Exception:
                pass

    sc = play_dict.get("short_code")
    g_code = sc.split("_")[0] if sc and "_" in sc else "001"
    play_dict["game_code"] = g_code
    play_dict["display_code"] = sc or f"{g_code}_{play_dict.get('play_number', 1):03d}"
    play_dict["display_label"] = f"Game {g_code} • Play {play_dict.get('play_number', 1):03d}"

    return {"play": play_dict}


@api_router.get("/play-by-play/{team_name}")
def get_team_plays(team_name: str, game_id: Optional[str] = None, limit: int = 100):
    """Retrieves uploaded play-by-play records for a team, with optional game_id filter."""
    conn = get_db_connection()
    ensure_short_codes(conn)
    game_map = get_game_number_map(conn)

    resolved_game_id = game_id
    if game_id and game_id.strip() and game_id.strip().lower() != "all":
        raw_g = game_id.strip()
        if raw_g.isdigit() or (len(raw_g) <= 4 and raw_g.lstrip("0").isdigit()):
            g_target = int(raw_g)
            for gid, num in game_map.items():
                if num == g_target:
                    resolved_game_id = gid
                    break

    if resolved_game_id and resolved_game_id.strip():
        rows = conn.execute(
            """
            SELECT play_id, play_code, short_code, play_number, game_id, team, opponent, quarter, down, distance,
                   yardline, play_type, yards_gained, is_success, is_explosive_pass, is_explosive_run,
                   description, created_at
            FROM play_by_play
            WHERE LOWER(team) LIKE ? AND (game_id = ? OR LOWER(game_id) LIKE ?)
            ORDER BY play_number ASC, play_id ASC
            LIMIT ?;
            """,
            (f"%{team_name.strip().lower()}%", resolved_game_id.strip(), f"%{resolved_game_id.strip().lower()}%", limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT play_id, play_code, short_code, play_number, game_id, team, opponent, quarter, down, distance,
                   yardline, play_type, yards_gained, is_success, is_explosive_pass, is_explosive_run,
                   description, created_at
            FROM play_by_play
            WHERE LOWER(team) LIKE ?
            ORDER BY play_number ASC, play_id ASC
            LIMIT ?;
            """,
            (f"%{team_name.strip().lower()}%", limit),
        ).fetchall()

    plays = []
    for r in rows:
        p_dict = dict(r)
        g_num = game_map.get(p_dict["game_id"], 1)
        g_code = f"{g_num:03d}"
        sc = p_dict.get("short_code") or f"{g_code}_{p_dict.get('play_number', 1):03d}"
        p_dict["short_code"] = sc
        p_dict["game_number"] = g_num
        p_dict["game_code"] = g_code
        p_dict["display_code"] = sc
        p_dict["display_label"] = f"Game {g_code} • Play {p_dict.get('play_number', 1):03d}"
        plays.append(p_dict)
    conn.close()

    # Group plays by game_id for game-level progress bars
    game_dict = {}
    for p in plays:
        gid = p.get("game_id") or "UNKNOWN_GAME"
        if gid not in game_dict:
            game_dict[gid] = {
                "game_id": gid,
                "opponent": p.get("opponent") or "",
                "total_plays": 0,
                "runs": 0,
                "passes": 0,
                "total_gain": 0,
                "stuff_count": 0,
                "plays": []
            }
        g = game_dict[gid]
        g["total_plays"] += 1
        g["plays"].append(p)
        ptype = (p.get("play_type") or "").strip().lower()
        gain = p.get("yards_gained") or 0
        g["total_gain"] += gain
        if "run" in ptype or "rush" in ptype:
            g["runs"] += 1
            if gain <= 0:
                g["stuff_count"] += 1
        elif "pass" in ptype:
            g["passes"] += 1

    game_summaries = []
    for gid, g in game_dict.items():
        tot = g["total_plays"] or 1
        run_pct = round((g["runs"] / tot) * 100, 1)
        pass_pct = round((g["passes"] / tot) * 100, 1)
        avg_gain = round(g["total_gain"] / tot, 1)
        stuff_rate = round((g["stuff_count"] / (g["runs"] or 1)) * 100, 1)
        game_summaries.append({
            "game_id": gid,
            "opponent": g["opponent"],
            "total_plays": g["total_plays"],
            "runs": g["runs"],
            "passes": g["passes"],
            "run_pct": run_pct,
            "pass_pct": pass_pct,
            "total_gain": g["total_gain"],
            "avg_gain": avg_gain,
            "stuff_rate_pct": stuff_rate,
            "stuff_count": g["stuff_count"],
        })

    return {
        "team": team_name,
        "game_id": game_id,
        "count": len(plays),
        "game_summaries": game_summaries,
        "plays": plays,
        "metrics_status": {
            "success": "undefined",
            "explosive_pass": "undefined",
            "explosive_run": "undefined",
        },
    }



# --- PLAYER PARTICIPATION & SNAP COUNTS MODELS & ENDPOINTS ---

class PlayerParticipationItem(BaseModel):
    athlete_id: Optional[str] = None
    player_name: str
    jersey_number: Optional[str] = None
    position: Optional[str] = None
    team: Optional[str] = None
    player_code: Optional[str] = None


class PlayParticipationRequest(BaseModel):
    players: List[PlayerParticipationItem] = []
    team: Optional[str] = None


class BatchParticipationRequest(BaseModel):
    play_ids: List[int]
    players: List[PlayerParticipationItem] = []
    team: Optional[str] = None


def _resolve_play_record(conn: sqlite3.Connection, play_identifier: str):
    if not play_identifier:
        return None
    raw_ident = str(play_identifier).strip()

    # 1. Try normalized short_code (e.g. '001_001')
    norm = normalize_short_code(raw_ident)
    if norm:
        row = conn.execute(
            """
            SELECT play_id, play_code, short_code, play_number, game_id, team, opponent,
                   quarter, down, distance, yardline, play_type, yards_gained, odk, description
            FROM play_by_play
            WHERE short_code = ?;
            """,
            (norm,),
        ).fetchone()
        if row:
            return row

    # 2. Try integer play_id
    if raw_ident.isdigit():
        row = conn.execute(
            """
            SELECT play_id, play_code, short_code, play_number, game_id, team, opponent,
                   quarter, down, distance, yardline, play_type, yards_gained, odk, description
            FROM play_by_play
            WHERE play_id = ?;
            """,
            (int(raw_ident),),
        ).fetchone()
        if row:
            return row

    # 3. Try short_code direct match, play_code direct match or lowercase match
    return conn.execute(
        """
        SELECT play_id, play_code, short_code, play_number, game_id, team, opponent,
               quarter, down, distance, yardline, play_type, yards_gained, odk, description
        FROM play_by_play
        WHERE short_code = ? OR play_code = ? OR LOWER(play_code) = ?;
        """,
        (raw_ident, raw_ident, raw_ident.lower()),
    ).fetchone()


@api_router.get("/participation/games")
def get_participation_games(team: Optional[str] = None):
    """
    Returns list of games with total plays, how many plays have participation logged,
    and completion percentages for tracking personnel tagging progress.
    Includes sequential game_number (e.g. 1) and game_code (e.g. '001').
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    game_map = get_game_number_map(conn)

    team_filter = ""
    params = []
    if team and team.strip():
        team_filter = "WHERE LOWER(p.team) LIKE ?"
        params.append(f"%{team.strip().lower()}%")

    query = f"""
        SELECT 
            p.game_id,
            p.team,
            p.opponent,
            COUNT(DISTINCT p.play_id) AS total_plays,
            COUNT(DISTINCT pp.play_id) AS logged_plays,
            MIN(p.play_number) AS min_play_num,
            MIN(p.created_at) AS first_created
        FROM play_by_play p
        LEFT JOIN play_participation pp ON p.play_id = pp.play_id
        {team_filter}
        GROUP BY p.game_id, p.team, p.opponent
        ORDER BY first_created DESC, p.game_id DESC;
    """
    rows = conn.execute(query, params).fetchall()
    games = []
    for r in rows:
        tot = r["total_plays"] or 0
        logged = r["logged_plays"] or 0
        pct = round((logged / tot * 100), 1) if tot > 0 else 0.0
        g_num = game_map.get(r["game_id"], 1)
        g_code = f"{g_num:03d}"
        opp = r["opponent"] or "Opponent"
        games.append({
            "game_id": r["game_id"],
            "game_number": g_num,
            "game_code": g_code,
            "display_name": f"Game {g_code}: {r['team']} vs {opp}",
            "team": r["team"],
            "opponent": opp,
            "total_plays": tot,
            "logged_plays": logged,
            "pct_logged": pct,
        })
    conn.close()
    return {"total_games": len(games), "games": games}


@api_router.get("/participation/plays")
def get_participation_plays(
    team: Optional[str] = None,
    game_id: Optional[str] = None,
    limit: int = 500,
):
    """
    Retrieves all plays for a team/game along with currently assigned participating players.
    Returns short_code (e.g. 001_001), game_code (e.g. 001), and display_label for easy reading.
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    game_map = get_game_number_map(conn)

    resolved_game_id = game_id
    if game_id and game_id.strip() and game_id.strip() != "all":
        raw_g = game_id.strip()
        if raw_g.isdigit() or (len(raw_g) <= 4 and raw_g.lstrip("0").isdigit()):
            g_target = int(raw_g)
            for gid, num in game_map.items():
                if num == g_target:
                    resolved_game_id = gid
                    break

    where = []
    params = []
    if team and team.strip():
        where.append("LOWER(team) LIKE ?")
        params.append(f"%{team.strip().lower()}%")
    if resolved_game_id and resolved_game_id.strip() and resolved_game_id.strip() != "all":
        where.append("(game_id = ? OR LOWER(game_id) LIKE ?)")
        params.extend([resolved_game_id.strip(), f"%{resolved_game_id.strip().lower()}%"])

    where_sql = f"WHERE {' AND '.join(where)}" if where else ""

    plays = conn.execute(
        f"""
        SELECT play_id, play_code, short_code, play_number, game_id, team, opponent,
               quarter, down, distance, yardline, play_type, yards_gained, odk, description
        FROM play_by_play
        {where_sql}
        ORDER BY play_number ASC, play_id ASC
        LIMIT ?;
        """,
        params + [limit],
    ).fetchall()

    play_ids = [p["play_id"] for p in plays]
    part_map = {}
    if play_ids:
        placeholders = ",".join(["?"] * len(play_ids))
        parts = conn.execute(
            f"""
            SELECT participation_id, play_id, athlete_id, player_name, jersey_number, position, team
            FROM play_participation
            WHERE play_id IN ({placeholders})
            ORDER BY CAST(jersey_number AS INTEGER) ASC, jersey_number ASC, player_name ASC;
            """,
            play_ids,
        ).fetchall()
        for r in parts:
            pid = r["play_id"]
            if pid not in part_map:
                part_map[pid] = []
            part_map[pid].append(dict(r))

    res = []
    for p in plays:
        p_dict = dict(p)
        g_num = game_map.get(p_dict["game_id"], 1)
        g_code = f"{g_num:03d}"
        sc = p_dict.get("short_code") or f"{g_code}_{p_dict.get('play_number', 1):03d}"
        p_dict["short_code"] = sc
        p_dict["game_number"] = g_num
        p_dict["game_code"] = g_code
        p_dict["display_code"] = sc
        p_dict["display_label"] = f"Game {g_code} • Play {p_dict.get('play_number', 1):03d}"
        p_parts = part_map.get(p["play_id"], [])
        p_dict["participating_players"] = p_parts
        p_dict["participating_count"] = len(p_parts)
        res.append(p_dict)

    conn.close()
    return {
        "team": team,
        "game_id": game_id,
        "total_plays": len(res),
        "plays": res,
    }


@api_router.get("/play-by-play/play/{play_identifier}/participation")
def get_play_participation(play_identifier: str):
    """
    Returns participation roster logged for a single play.
    Accepts short_code (e.g. '001_001'), play_code, or play_id.
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    play = _resolve_play_record(conn, play_identifier)
    if not play:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Play '{play_identifier}' not found.")

    play_id = play["play_id"]
    rows = conn.execute(
        """
        SELECT participation_id, play_id, athlete_id, player_code, player_name, jersey_number, position, team, created_at
        FROM play_participation
        WHERE play_id = ?
        ORDER BY CAST(jersey_number AS INTEGER) ASC, jersey_number ASC, player_name ASC;
        """,
        (play_id,),
    ).fetchall()
    conn.close()

    return {
        "play_id": play_id,
        "play_code": play["play_code"],
        "short_code": play["short_code"],
        "display_code": play["short_code"] or play["play_code"],
        "team": play["team"],
        "game_id": play["game_id"],
        "total_players": len(rows),
        "players": [dict(r) for r in rows],
    }


@api_router.post("/play-by-play/play/{play_identifier}/participation")
def set_play_participation(
    play_identifier: str,
    req: PlayParticipationRequest,
):
    """
    Sets or updates the complete player participation list for a single play.
    Accepts short_code (e.g. '001_001'), play_code, or numeric play_id.
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    play = _resolve_play_record(conn, play_identifier)
    if not play:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Play '{play_identifier}' not found.")

    play_id = play["play_id"]
    target_team = req.team or play["team"]

    cursor = conn.cursor()
    cursor.execute("DELETE FROM play_participation WHERE play_id = ?", (play_id,))

    inserted = []
    seen = set()
    for p in req.players:
        name = (p.player_name or "").strip()
        if not name:
            continue
        key = (name.lower(), (p.jersey_number or "").strip())
        if key in seen:
            continue
        seen.add(key)

        p_code = getattr(p, "player_code", None)
        if not p_code:
            match = resolve_player(conn, p.athlete_id or name, target_team)
            if match:
                p_code = match["player_code"]

        cursor.execute(
            """
            INSERT INTO play_participation (play_id, athlete_id, player_name, jersey_number, position, team, player_code)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (play_id, p.athlete_id, name, p.jersey_number, p.position, target_team, p_code),
        )
        inserted.append({
            "athlete_id": p.athlete_id,
            "player_code": p_code,
            "player_name": name,
            "jersey_number": p.jersey_number,
            "position": p.position,
            "team": target_team,
        })

    conn.commit()
    conn.close()

    readable_id = play["short_code"] or play["play_code"]
    return {
        "status": "success",
        "play_id": play_id,
        "play_code": play["play_code"],
        "short_code": play["short_code"],
        "display_code": readable_id,
        "team": target_team,
        "total_players": len(inserted),
        "players": inserted,
        "message": f"Successfully assigned {len(inserted)} players to play {readable_id}.",
    }


@api_router.post("/play-by-play/play/{play_identifier}/participation/copy-from/{source_identifier}")
def copy_play_participation(
    play_identifier: str,
    source_identifier: str,
):
    """
    Quickly copies personnel groupings from a previous play to the current play with 1 click.
    Accepts short_code (e.g. '001_001'), play_code, or numeric play_id for both target and source.
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    target_play = _resolve_play_record(conn, play_identifier)
    source_play = _resolve_play_record(conn, source_identifier)

    if not target_play:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Target play '{play_identifier}' not found.")
    if not source_play:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Source play '{source_identifier}' not found.")

    src_players = conn.execute(
        """
        SELECT athlete_id, player_code, player_name, jersey_number, position, team
        FROM play_participation
        WHERE play_id = ?
        ORDER BY CAST(jersey_number AS INTEGER) ASC, jersey_number ASC, player_name ASC;
        """,
        (source_play["play_id"],),
    ).fetchall()

    target_id = target_play["play_id"]
    target_team = target_play["team"]

    cursor = conn.cursor()
    cursor.execute("DELETE FROM play_participation WHERE play_id = ?", (target_id,))

    copied = []
    for sp in src_players:
        cursor.execute(
            """
            INSERT INTO play_participation (play_id, athlete_id, player_name, jersey_number, position, team, player_code)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (target_id, sp["athlete_id"], sp["player_name"], sp["jersey_number"], sp["position"], target_team, sp["player_code"]),
        )
        copied.append(dict(sp))

    conn.commit()
    conn.close()

    from_label = source_play["short_code"] or source_play["play_code"]
    to_label = target_play["short_code"] or target_play["play_code"]
    return {
        "status": "success",
        "copied_from": from_label,
        "copied_to": to_label,
        "count": len(copied),
        "players": copied,
        "message": f"Copied {len(copied)} participating players from {from_label} to {to_label}.",
    }


@api_router.post("/play-by-play/batch-participation")
def batch_save_participation(req: BatchParticipationRequest):
    """
    Batch applies a lineup / personnel grouping to multiple plays in a single atomic request.
    """
    if not req.play_ids:
        raise HTTPException(status_code=400, detail="play_ids list must not be empty.")

    conn = get_db_connection()
    cursor = conn.cursor()
    total_assigned_plays = 0

    for pid in req.play_ids:
        play = conn.execute("SELECT play_id, team, play_code, short_code FROM play_by_play WHERE play_id = ?", (pid,)).fetchone()
        if not play:
            continue
        play_team = req.team or play["team"]
        cursor.execute("DELETE FROM play_participation WHERE play_id = ?", (pid,))

        seen = set()
        for p in req.players:
            name = (p.player_name or "").strip()
            if not name:
                continue
            key = (name.lower(), (p.jersey_number or "").strip())
            if key in seen:
                continue
            seen.add(key)
            p_code = getattr(p, "player_code", None)
            if not p_code:
                match = resolve_player(conn, p.athlete_id or name, play_team)
                if match:
                    p_code = match["player_code"]
            cursor.execute(
                """
                INSERT INTO play_participation (play_id, athlete_id, player_name, jersey_number, position, team, player_code)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (pid, p.athlete_id, name, p.jersey_number, p.position, play_team, p_code),
            )
        total_assigned_plays += 1

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "plays_updated": total_assigned_plays,
        "players_count": len(req.players),
        "message": f"Successfully applied {len(req.players)} players to {total_assigned_plays} plays.",
    }


@api_router.delete("/play-by-play/play/{play_identifier}/participation")
def clear_play_participation(play_identifier: str):
    """
    Clears all logged player participation for a single play.
    Accepts short_code (e.g. '001_001'), play_code, or numeric play_id.
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    play = _resolve_play_record(conn, play_identifier)
    if not play:
        conn.close()
        raise HTTPException(status_code=404, detail=f"Play '{play_identifier}' not found.")

    cursor = conn.cursor()
    cursor.execute("DELETE FROM play_participation WHERE play_id = ?", (play["play_id"],))
    count = cursor.rowcount
    conn.commit()
    conn.close()

    readable_id = play["short_code"] or play["play_code"]
    return {
        "status": "success",
        "play_id": play["play_id"],
        "play_code": play["play_code"],
        "short_code": play["short_code"],
        "display_code": readable_id,
        "cleared_count": count,
        "message": f"Cleared participation for play {readable_id}.",
    }


@api_router.get("/snap-counts/{team_name}")
def get_snap_counts(
    team_name: str,
    game_id: Optional[str] = None,
    season: Optional[str] = None,
    include_zero_snaps: bool = False,
    position: Optional[str] = None,
):
    """
    Computes comprehensive snap counts, snap percentages, and phase splits (Offense, Defense, Special Teams, Run/Pass)
    based on recorded player participation.
    """
    conn = get_db_connection()
    clean_team = team_name.strip().lower()

    # Base WHERE clause on play_by_play
    play_where = ["LOWER(team) LIKE ?"]
    join_where = ["LOWER(pbp.team) LIKE ?"]
    play_params = [f"%{clean_team}%"]
    if game_id and game_id.strip() and game_id.strip() != "all":
        play_where.append("(game_id = ? OR LOWER(game_id) LIKE ?)")
        join_where.append("(pbp.game_id = ? OR LOWER(pbp.game_id) LIKE ?)")
        play_params.extend([game_id.strip(), f"%{game_id.strip().lower()}%"])

    where_sql = " AND ".join(play_where)
    join_where_sql = " AND ".join(join_where)

    # 1. Total team plays in scope
    total_plays_row = conn.execute(
        f"""
        SELECT 
            COUNT(*) AS total_plays,
            SUM(CASE WHEN odk = 'O' OR odk LIKE '%OFF%' THEN 1 ELSE 0 END) AS offense_plays,
            SUM(CASE WHEN odk = 'D' OR odk LIKE '%DEF%' THEN 1 ELSE 0 END) AS defense_plays,
            SUM(CASE WHEN odk = 'K' OR odk LIKE '%K%' OR odk LIKE '%ST%' OR odk LIKE '%SPEC%' THEN 1 ELSE 0 END) AS st_plays,
            SUM(CASE WHEN LOWER(play_type) LIKE '%run%' OR LOWER(play_type) LIKE '%rush%' THEN 1 ELSE 0 END) AS run_plays,
            SUM(CASE WHEN LOWER(play_type) LIKE '%pass%' THEN 1 ELSE 0 END) AS pass_plays
        FROM play_by_play
        WHERE {where_sql};
        """,
        play_params,
    ).fetchone()

    tot_plays = (total_plays_row["total_plays"] if total_plays_row else 0) or 0
    tot_offense = (total_plays_row["offense_plays"] if total_plays_row else 0) or 0
    tot_defense = (total_plays_row["defense_plays"] if total_plays_row else 0) or 0
    tot_st = (total_plays_row["st_plays"] if total_plays_row else 0) or 0
    tot_run = (total_plays_row["run_plays"] if total_plays_row else 0) or 0
    tot_pass = (total_plays_row["pass_plays"] if total_plays_row else 0) or 0

    # Preload roster map for clean player_code and position resolution
    roster_code_map = {}
    r_codes = conn.execute("SELECT athlete_id, player_name, player_code FROM rosters WHERE LOWER(school_name) LIKE ?;", (f"%{clean_team}%",)).fetchall()
    for rc in r_codes:
        if rc["athlete_id"]:
            roster_code_map[rc["athlete_id"]] = rc["player_code"]
        if rc["player_name"]:
            roster_code_map[rc["player_name"].lower()] = rc["player_code"]

    # 2. Query player snap counts joined to play_by_play
    part_query = f"""
        SELECT 
            pp.player_name,
            pp.jersey_number,
            pp.position,
            pp.athlete_id,
            MAX(pp.player_code) AS player_code,
            COUNT(DISTINCT pp.play_id) AS total_snaps,
            SUM(CASE WHEN pbp.odk = 'O' OR pbp.odk LIKE '%OFF%' THEN 1 ELSE 0 END) AS offense_snaps,
            SUM(CASE WHEN pbp.odk = 'D' OR pbp.odk LIKE '%DEF%' THEN 1 ELSE 0 END) AS defense_snaps,
            SUM(CASE WHEN pbp.odk = 'K' OR pbp.odk LIKE '%K%' OR pbp.odk LIKE '%ST%' OR pbp.odk LIKE '%SPEC%' THEN 1 ELSE 0 END) AS st_snaps,
            SUM(CASE WHEN LOWER(pbp.play_type) LIKE '%run%' OR LOWER(pbp.play_type) LIKE '%rush%' THEN 1 ELSE 0 END) AS run_snaps,
            SUM(CASE WHEN LOWER(pbp.play_type) LIKE '%pass%' THEN 1 ELSE 0 END) AS pass_snaps
        FROM play_participation pp
        JOIN play_by_play pbp ON pp.play_id = pbp.play_id
        WHERE {join_where_sql}
        GROUP BY pp.player_name, pp.jersey_number
        ORDER BY total_snaps DESC, CAST(pp.jersey_number AS INTEGER) ASC;
    """
    player_rows = conn.execute(part_query, play_params).fetchall()

    player_counts = []
    seen_players = set()
    for r in player_rows:
        p_name = r["player_name"]
        j_num = r["jersey_number"]
        pos = r["position"] or ""
        seen_players.add(p_name.lower())

        if position and position.strip() and position.strip().upper() != "ALL":
            pos_filter = position.strip().upper()
            if pos_filter not in pos.upper():
                continue

        t_snaps = r["total_snaps"] or 0
        o_snaps = r["offense_snaps"] or 0
        d_snaps = r["defense_snaps"] or 0
        s_snaps = r["st_snaps"] or 0
        r_snaps = r["run_snaps"] or 0
        p_snaps = r["pass_snaps"] or 0

        tot_pct = round((t_snaps / tot_plays * 100), 1) if tot_plays > 0 else 0.0
        off_pct = round((o_snaps / tot_offense * 100), 1) if tot_offense > 0 else 0.0
        def_pct = round((d_snaps / tot_defense * 100), 1) if tot_defense > 0 else 0.0
        st_pct = round((s_snaps / tot_st * 100), 1) if tot_st > 0 else 0.0

        p_code = r["player_code"] or roster_code_map.get(r["athlete_id"]) or roster_code_map.get(p_name.lower()) or ""

        player_counts.append({
            "athlete_id": r["athlete_id"],
            "player_code": p_code,
            "player_name": p_name,
            "jersey_number": j_num,
            "position": pos,
            "total_snaps": t_snaps,
            "total_pct": tot_pct,
            "offense_snaps": o_snaps,
            "offense_pct": off_pct,
            "defense_snaps": d_snaps,
            "defense_pct": def_pct,
            "st_snaps": s_snaps,
            "st_pct": st_pct,
            "run_snaps": r_snaps,
            "pass_snaps": p_snaps,
        })

    # If include_zero_snaps is True, bring in remaining roster athletes
    if include_zero_snaps:
        roster_rows = conn.execute(
            """
            SELECT athlete_id, player_code, player_name, jersey_number, positions, class_year
            FROM rosters
            WHERE LOWER(school_name) LIKE ?
            ORDER BY CAST(jersey_number AS INTEGER) ASC;
            """,
            (f"%{clean_team}%",),
        ).fetchall()
        for rr in roster_rows:
            p_name = rr["player_name"]
            if p_name.lower() in seen_players:
                continue
            pos = rr["positions"] or ""
            if position and position.strip() and position.strip().upper() != "ALL":
                pos_filter = position.strip().upper()
                if pos_filter not in pos.upper():
                    continue

            player_counts.append({
                "athlete_id": rr["athlete_id"],
                "player_code": rr["player_code"] or "",
                "player_name": p_name,
                "jersey_number": rr["jersey_number"],
                "position": pos,
                "class_year": rr["class_year"],
                "total_snaps": 0,
                "total_pct": 0.0,
                "offense_snaps": 0,
                "offense_pct": 0.0,
                "defense_snaps": 0,
                "defense_pct": 0.0,
                "st_snaps": 0,
                "st_pct": 0.0,
                "run_snaps": 0,
                "pass_snaps": 0,
            })

    conn.close()

    return {
        "team": team_name,
        "team_code": get_team_code(team_name),
        "game_id": game_id or "all",
        "summary": {
            "total_plays": tot_plays,
            "offense_plays": tot_offense,
            "defense_plays": tot_defense,
            "st_plays": tot_st,
            "run_plays": tot_run,
            "pass_plays": tot_pass,
            "active_players": len([p for p in player_counts if p["total_snaps"] > 0]),
            "total_roster_evaluated": len(player_counts),
        },
        "player_counts": player_counts,
    }


@api_router.get("/snap-counts/{team_name}/export")
def export_snap_counts_csv(
    team_name: str,
    game_id: Optional[str] = Query(None),
    include_zero_snaps: bool = Query(False),
    passkey: Optional[str] = Depends(verify_passkey),
):
    """
    Exports computed snap counts as a CSV spreadsheet.
    """
    res = get_snap_counts(team_name=team_name, game_id=game_id, include_zero_snaps=include_zero_snaps)
    output = StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Player ID",
        "Jersey Number",
        "Player Name",
        "Position",
        "Total Snaps",
        "Total Snap %",
        "Offense Snaps",
        "Offense Snap %",
        "Defense Snaps",
        "Defense Snap %",
        "ST Snaps",
        "ST Snap %",
        "Run Snaps",
        "Pass Snaps",
    ])

    for p in res.get("player_counts", []):
        writer.writerow([
            p.get("player_code") or "",
            p.get("jersey_number") or "",
            p.get("player_name") or "",
            p.get("position") or "",
            p.get("total_snaps", 0),
            f"{p.get('total_pct', 0.0)}%",
            p.get("offense_snaps", 0),
            f"{p.get('offense_pct', 0.0)}%",
            p.get("defense_snaps", 0),
            f"{p.get('defense_pct', 0.0)}%",
            p.get("st_snaps", 0),
            f"{p.get('st_pct', 0.0)}%",
            p.get("run_snaps", 0),
            p.get("pass_snaps", 0),
        ])

    csv_data = output.getvalue().encode("utf-8")
    t_clean = clean_identifier(team_name)
    g_clean = clean_identifier(game_id) if game_id and game_id != "all" else "all_games"
    filename = f"snap_counts_{t_clean}_{g_clean}.csv"

    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@api_router.get("/snap-counts/{team_name}/player/{player_name}/plays")
def get_player_snaps_detail(
    team_name: str,
    player_name: str,
    game_id: Optional[str] = None,
):
    """
    Returns every individual play on which the requested player was on the field.
    Accepts player name, player_code (e.g. 'FPC_010'), shorthand numeric ID ('010'), or jersey number ('#6').
    """
    conn = get_db_connection()
    ensure_short_codes(conn)
    ensure_player_codes(conn)
    game_map = get_game_number_map(conn)
    clean_team = team_name.strip().lower()

    # Resolve player identity flexibly
    resolved_player = resolve_player(conn, player_name, clean_team)
    real_player_name = resolved_player["player_name"] if resolved_player else player_name
    p_code = resolved_player["player_code"] if resolved_player else None
    ath_id = resolved_player["athlete_id"] if resolved_player else None

    resolved_game_id = game_id
    if game_id and game_id.strip() and game_id.strip() != "all":
        raw_g = game_id.strip()
        if raw_g.isdigit() or (len(raw_g) <= 4 and raw_g.lstrip("0").isdigit()):
            g_target = int(raw_g)
            for gid, num in game_map.items():
                if num == g_target:
                    resolved_game_id = gid
                    break

    where = ["LOWER(pp.team) LIKE ?"]
    params = [f"%{clean_team}%"]

    if p_code or ath_id:
        where.append("(LOWER(pp.player_name) = ? OR pp.player_code = ? OR pp.athlete_id = ?)")
        params.extend([real_player_name.strip().lower(), (p_code or "").upper(), ath_id or ""])
    else:
        where.append("LOWER(pp.player_name) = ?")
        params.append(real_player_name.strip().lower())

    if resolved_game_id and resolved_game_id.strip() and resolved_game_id.strip() != "all":
        where.append("(pbp.game_id = ? OR LOWER(pbp.game_id) LIKE ?)")
        params.extend([resolved_game_id.strip(), f"%{resolved_game_id.strip().lower()}%"])

    where_sql = " AND ".join(where)

    rows = conn.execute(
        f"""
        SELECT pbp.play_id, pbp.play_code, pbp.short_code, pbp.play_number, pbp.game_id, pbp.opponent,
               pbp.quarter, pbp.down, pbp.distance, pbp.yardline, pbp.play_type,
               pbp.yards_gained, pbp.odk, pbp.description, pp.jersey_number, pp.position, pp.player_code
        FROM play_participation pp
        JOIN play_by_play pbp ON pp.play_id = pbp.play_id
        WHERE {where_sql}
        ORDER BY pbp.game_id ASC, pbp.play_number ASC, pbp.play_id ASC;
        """,
        params,
    ).fetchall()

    plays = []
    for r in rows:
        p_dict = dict(r)
        g_num = game_map.get(p_dict["game_id"], 1)
        g_code = f"{g_num:03d}"
        sc = p_dict.get("short_code") or f"{g_code}_{p_dict.get('play_number', 1):03d}"
        p_dict["short_code"] = sc
        p_dict["game_number"] = g_num
        p_dict["game_code"] = g_code
        p_dict["display_code"] = sc
        p_dict["display_label"] = f"Game {g_code} • Play {p_dict.get('play_number', 1):03d}"
        plays.append(p_dict)

    conn.close()

    return {
        "team": team_name,
        "player_name": real_player_name,
        "player_code": p_code or (plays[0]["player_code"] if plays and plays[0].get("player_code") else ""),
        "jersey_number": resolved_player["jersey_number"] if resolved_player else (plays[0]["jersey_number"] if plays else ""),
        "position": (resolved_player["positions"] if resolved_player and resolved_player["positions"] else (plays[0]["position"] if plays else "")),
        "game_id": game_id or "all",
        "total_snaps": len(plays),
        "plays": plays,
    }


@api_router.post("/play-by-play/seed-sample")
def seed_sample_plays(
    team: str = "Flagler Palm Coast",
    opponent: str = "Tocoi Creek",
    game_id: Optional[str] = None,
):
    """
    Seeds a sample 15-play Hudl film dataset into the database so coaches can immediately
    test participation tagging and compute snap counts out of the box.
    """
    sample_csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sample_hudl_test_export.csv")
    if not os.path.exists(sample_csv_path):
        raise HTTPException(status_code=404, detail="Sample CSV not found.")

    target_game_id = game_id or f"GAME_{clean_identifier(team)}_VS_{clean_identifier(opponent)}_SAMPLE"

    conn = get_db_connection()
    cursor = conn.cursor()

    existing = cursor.execute("SELECT COUNT(*) FROM play_by_play WHERE game_id = ?", (target_game_id,)).fetchone()[0]
    if existing > 0:
        conn.close()
        return {
            "status": "already_exists",
            "game_id": target_game_id,
            "plays_uploaded": existing,
            "message": f"Game '{target_game_id}' is already loaded with {existing} plays.",
        }

    # Determine game number
    game_map = get_game_number_map(conn)
    if target_game_id in game_map:
        game_num = game_map[target_game_id]
    else:
        game_num = max(game_map.values(), default=0) + 1
        game_map[target_game_id] = game_num

    df = pd.read_csv(sample_csv_path)
    inserted_count = 0
    first_short_code = None
    for idx, row in df.iterrows():
        p_num = idx + 1
        play_code = f"{target_game_id}_P{p_num:03d}"
        short_code = f"{game_num:03d}_{p_num:03d}"
        if first_short_code is None:
            first_short_code = short_code
        d = safe_int(row.get("DN"))
        dist = safe_int(row.get("DIST"))
        gain = safe_int(row.get("GN/LS"))
        raw_ptype = safe_str(row.get("PLAY TYPE"))
        ptype = raw_ptype.lower() if raw_ptype else None
        qtr = safe_int(row.get("QTR"))
        ydl = safe_int(row.get("YARD LN"))
        desc = safe_str(row.get("COMMENTS")) or safe_str(row.get("RESULT"))
        odk = safe_str(row.get("ODK")) or "O"
        raw_json = json.dumps(row.dropna().to_dict(), default=str)

        cursor.execute(
            """
            INSERT INTO play_by_play (
                game_id, team, opponent, quarter, down, distance, yardline,
                play_type, yards_gained, is_success, raw_play_data, description,
                play_number, play_code, is_explosive_pass, is_explosive_run, odk, short_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, NULL, ?, ?)
            """,
            (target_game_id, team, opponent, qtr, d, dist, ydl, ptype, gain, raw_json, desc, p_num, play_code, odk, short_code),
        )
        inserted_count += 1

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "game_id": target_game_id,
        "game_number": game_num,
        "game_code": f"{game_num:03d}",
        "sample_short_code": first_short_code,
        "team": team,
        "opponent": opponent,
        "plays_uploaded": inserted_count,
        "message": f"Successfully loaded {inserted_count} sample plays for 'Game {game_num:03d}' ({target_game_id}).",
    }


# --- OPPONENT & SELF-SCOUTING TENDENCIES ENGINE ---

@api_router.get("/scouting/teams")
def get_scoutable_teams():
    """Returns all teams and opponents that have uploaded game film in the database, including scheduled opponents."""
    conn = get_db_connection()
    team_rows = conn.execute(
        """
        SELECT team, COUNT(*) as play_count, COUNT(DISTINCT game_id) as game_count
        FROM play_by_play
        GROUP BY team
        ORDER BY play_count DESC;
        """
    ).fetchall()
    opp_rows = conn.execute(
        """
        SELECT opponent as team, COUNT(*) as play_count, COUNT(DISTINCT game_id) as game_count
        FROM play_by_play
        WHERE opponent IS NOT NULL AND opponent != 'OPPONENT' AND opponent != ''
        GROUP BY opponent
        ORDER BY play_count DESC;
        """
    ).fetchall()

    # Scheduled opponents for Flagler Palm Coast
    sched_rows = conn.execute(
        """
        SELECT DISTINCT CASE 
            WHEN LOWER(home_team) LIKE '%flagler%' THEN away_team 
            ELSE home_team 
        END as opp
        FROM game_scores
        WHERE (LOWER(home_team) LIKE '%flagler%' OR LOWER(away_team) LIKE '%flagler%')
          AND home_team IS NOT NULL AND away_team IS NOT NULL;
        """
    ).fetchall()
    conn.close()

    teams_dict = {}
    for r in team_rows:
        teams_dict[r["team"]] = {
            "team": r["team"],
            "play_count": r["play_count"],
            "game_count": r["game_count"],
            "category": "Our Team / Ingested Team",
        }
    for r in opp_rows:
        if r["team"] not in teams_dict:
            teams_dict[r["team"]] = {
                "team": r["team"],
                "play_count": r["play_count"],
                "game_count": r["game_count"],
                "category": "Opponent",
            }
        else:
            teams_dict[r["team"]]["play_count"] += r["play_count"]

    for s in sched_rows:
        opp_name = s["opp"]
        if opp_name and opp_name not in teams_dict:
            teams_dict[opp_name] = {
                "team": opp_name,
                "play_count": 0,
                "game_count": 1,
                "category": "2026 Scheduled Opponent",
            }

    return {"total_teams": len(teams_dict), "teams": list(teams_dict.values())}


@api_router.get("/scouting/report/{team_name}")
def get_scouting_report(
    team_name: str,
    game_id: Optional[str] = None,
    phase: Optional[str] = "all",
    mode: Optional[str] = "opponent",
    season: Optional[str] = "2026",
):
    """
    Computes situational football tendencies (Down & Distance, Run/Pass ratio,
    Yards Per Play, Field Zone) from uploaded Hudl play-by-play film.
    Supports both Opponent Scouting and Self-Scouting with Offense / Defense phase flipping.
    """
    conn = get_db_connection()
    clean_team = team_name.strip().lower()
    phase = (phase or "all").strip().lower()
    mode = (mode or "opponent").strip().lower()

    params = []
    where_clauses = []

    # 1. Team & Phase Filtering
    # If mode == "self" or user selected Flagler Palm Coast directly in self mode:
    if mode == "self" or ("flagler" in clean_team and mode != "opponent"):
        where_clauses.append("LOWER(team) LIKE ?")
        params.append(f"%{clean_team}%")
        if phase == "offense":
            where_clauses.append("(odk IN ('O', 'OFF') OR odk IS NULL)")
        elif phase == "defense":
            where_clauses.append("odk IN ('D', 'DEF')")
    else:
        # mode == "opponent": We are scouting an opponent (e.g. Matanzas, Spruce Creek, Creekside)
        # When scouting Opponent Offense:
        # In FPC film, FPC is `team` and Opponent is `opponent`. FPC on Defense (odk = 'D') is Opponent Offense!
        # If Opponent was tagged as `team`, then odk = 'O' is their offense.
        if phase == "offense":
            where_clauses.append(
                "((LOWER(opponent) LIKE ? AND (odk IN ('D', 'DEF') OR odk IS NULL)) OR (LOWER(team) LIKE ? AND odk IN ('O', 'OFF')))"
            )
            params.extend([f"%{clean_team}%", f"%{clean_team}%"])
        elif phase == "defense":
            # Opponent Defense:
            # In FPC film, FPC on Offense (odk = 'O') is Opponent Defense!
            # If Opponent was tagged as `team`, then odk = 'D' is their defense.
            where_clauses.append(
                "((LOWER(opponent) LIKE ? AND odk IN ('O', 'OFF')) OR (LOWER(team) LIKE ? AND odk IN ('D', 'DEF')))"
            )
            params.extend([f"%{clean_team}%", f"%{clean_team}%"])
        else: # phase == "all"
            where_clauses.append("(LOWER(opponent) LIKE ? OR LOWER(team) LIKE ?)")
            params.extend([f"%{clean_team}%", f"%{clean_team}%"])

    if season and season.strip().lower() != "all":
        s_val = season.strip()
        where_clauses.append("(game_id LIKE ? OR game_id LIKE ?)")
        params.extend([f"{s_val}%", f"%_{s_val}_%"])

    if game_id and game_id.strip() and game_id.upper() != "ALL":
        where_clauses.append("(game_id = ? OR LOWER(game_id) LIKE ?)")
        params.extend([game_id.strip(), f"%{game_id.strip().lower()}%"])

    where_sql = " AND ".join(where_clauses)
    query = f"""
        SELECT play_id, play_code, play_number, game_id, team, opponent, quarter, down, distance,
               yardline, play_type, yards_gained, is_success, is_explosive_pass, is_explosive_run,
               description, odk, created_at
        FROM play_by_play
        WHERE {where_sql}
        ORDER BY play_number ASC, play_id ASC;
    """
    rows = conn.execute(query, tuple(params)).fetchall()

    conn.close()

    plays = [dict(r) for r in rows]
    total_plays = len(plays)

    if total_plays == 0:
        return {
            "team": team_name,
            "game_id": game_id or "ALL",
            "season": season or "2026",
            "available_seasons": ["2026", "2024", "2023", "2022", "2021", "2020", "2019", "all"],
            "total_plays": 0,
            "metrics_status": {
                "success": "undefined",
                "explosive_pass": "undefined",
                "explosive_run": "undefined",
            },
            "message": f"No play-by-play film found for '{team_name}' in season {season or '2026'}. Upload a Hudl CSV in the Film tab to generate scouting analytics.",
            "plays": [],
        }

    # Run vs Pass Tendency
    runs = [p for p in plays if p.get("play_type") == "run"]
    passes = [p for p in plays if p.get("play_type") == "pass"]
    other_plays = [p for p in plays if p.get("play_type") not in ("run", "pass")]

    run_count = len(runs)
    pass_count = len(passes)
    rp_total = run_count + pass_count or total_plays

    run_pct = round((run_count / rp_total) * 100.0, 1) if rp_total > 0 else 0.0
    pass_pct = round((pass_count / rp_total) * 100.0, 1) if rp_total > 0 else 0.0

    gains = [p["yards_gained"] for p in plays if p.get("yards_gained") is not None]
    rush_gains = [p["yards_gained"] for p in runs if p.get("yards_gained") is not None]
    pass_gains = [p["yards_gained"] for p in passes if p.get("yards_gained") is not None]

    avg_gain = round(sum(gains) / len(gains), 1) if gains else 0.0
    avg_rush_gain = round(sum(rush_gains) / len(rush_gains), 1) if rush_gains else 0.0
    avg_pass_gain = round(sum(pass_gains) / len(pass_gains), 1) if pass_gains else 0.0

    # Tendencies by Down
    downs_summary = {}
    for d in [1, 2, 3, 4]:
        d_plays = [p for p in plays if p.get("down") == d]
        d_runs = [p for p in d_plays if p.get("play_type") == "run"]
        d_passes = [p for p in d_plays if p.get("play_type") == "pass"]
        d_gains = [p["yards_gained"] for p in d_plays if p.get("yards_gained") is not None]
        d_tot = len(d_plays)
        rp_d = len(d_runs) + len(d_passes) or d_tot
        downs_summary[f"down_{d}"] = {
            "down": d,
            "total_plays": d_tot,
            "run_count": len(d_runs),
            "pass_count": len(d_passes),
            "run_pct": round((len(d_runs) / rp_d) * 100.0, 1) if rp_d > 0 else 0.0,
            "pass_pct": round((len(d_passes) / rp_d) * 100.0, 1) if rp_d > 0 else 0.0,
            "avg_gain": round(sum(d_gains) / len(d_gains), 1) if d_gains else 0.0,
        }

    # Tendencies by Distance (Short: 1-3, Medium: 4-7, Long: 8+)
    def dist_stats(min_d, max_d, label):
        sub = [p for p in plays if p.get("distance") is not None and min_d <= p["distance"] <= max_d]
        r_sub = [p for p in sub if p.get("play_type") == "run"]
        p_sub = [p for p in sub if p.get("play_type") == "pass"]
        g_sub = [p["yards_gained"] for p in sub if p.get("yards_gained") is not None]
        tot = len(sub)
        rp = len(r_sub) + len(p_sub) or tot
        return {
            "label": label,
            "total_plays": tot,
            "run_count": len(r_sub),
            "pass_count": len(p_sub),
            "run_pct": round((len(r_sub) / rp) * 100.0, 1) if rp > 0 else 0.0,
            "pass_pct": round((len(p_sub) / rp) * 100.0, 1) if rp > 0 else 0.0,
            "avg_gain": round(sum(g_sub) / len(g_sub), 1) if g_sub else 0.0,
        }

    distance_summary = {
        "short_1_3": dist_stats(1, 3, "Short (1-3 yds)"),
        "medium_4_7": dist_stats(4, 7, "Medium (4-7 yds)"),
        "long_8_plus": dist_stats(8, 99, "Long (8+ yds)"),
    }

    # Field Zones (Backed up <= 20, Open field 21-79, Red zone >= 80)
    def zone_stats(min_y, max_y, label):
        sub = [p for p in plays if p.get("yardline") is not None and min_y <= p["yardline"] <= max_y]
        r_sub = [p for p in sub if p.get("play_type") == "run"]
        p_sub = [p for p in sub if p.get("play_type") == "pass"]
        g_sub = [p["yards_gained"] for p in sub if p.get("yards_gained") is not None]
        tot = len(sub)
        rp = len(r_sub) + len(p_sub) or tot
        return {
            "zone": label,
            "total_plays": tot,
            "run_count": len(r_sub),
            "pass_count": len(p_sub),
            "run_pct": round((len(r_sub) / rp) * 100.0, 1) if rp > 0 else 0.0,
            "pass_pct": round((len(p_sub) / rp) * 100.0, 1) if rp > 0 else 0.0,
            "avg_gain": round(sum(g_sub) / len(g_sub), 1) if g_sub else 0.0,
        }

    zone_summary = {
        "backed_up": zone_stats(0, 20, "Backed Up (Own 1-20)"),
        "open_field": zone_stats(21, 79, "Open Field (Own 21 - Opp 21)"),
        "red_zone": zone_stats(80, 100, "Red Zone (Inside Opp 20)"),
    }

    # Stuffs (runs <= 0 yds)
    stuffs = [p for p in runs if p.get("yards_gained") is not None and p["yards_gained"] <= 0]
    stuff_rate = round((len(stuffs) / len(runs)) * 100.0, 1) if runs else 0.0

    return {
        "team": team_name,
        "game_id": game_id or "ALL",
        "season": season or "2026",
        "available_seasons": ["2026", "2024", "2023", "2022", "2021", "2020", "2019", "all"],
        "total_plays": total_plays,
        "run_pass_ratio": {
            "run_count": run_count,
            "pass_count": pass_count,
            "other_count": len(other_plays),
            "run_pct": run_pct,
            "pass_pct": pass_pct,
        },
        "yards_metrics": {
            "avg_gain_per_play": avg_gain,
            "avg_rush_gain": avg_rush_gain,
            "avg_pass_gain": avg_pass_gain,
            "total_yards": sum(gains),
            "total_rush_yards": sum(rush_gains),
            "total_pass_yards": sum(pass_gains),
            "stuff_count": len(stuffs),
            "stuff_rate_pct": stuff_rate,
        },
        "downs_tendencies": downs_summary,
        "distance_tendencies": distance_summary,
        "zone_tendencies": zone_summary,
        "metrics_status": {
            "success": "undefined",
            "explosive_pass": "undefined",
            "explosive_run": "undefined",
            "note": "Success, explosive pass, and explosive run definitions are left undefined until user specifies custom formulas.",
        },
        "plays": plays,
    }


@api_router.get("/scouting/export-report")
def export_scouting_report(
    team_name: str,
    game_id: Optional[str] = Query(None, description="Optional Game ID filter"),
    phase: str = Query("offense", description="Phase: offense, defense, or all"),
    mode: str = Query("opponent", description="Scout perspective: opponent or self"),
    season: Optional[str] = Query("2026", description="Season year (e.g. '2026', '2024', or 'all')"),
    passkey: Optional[str] = Depends(verify_passkey),
):
    """
    Generates an executive coaching report in standalone HTML format.
    Includes KPI summaries, visual tendency charts, and tendency tables.
    Omits raw play-by-play data tables.
    Directly saves a copy to the user's Downloads directory and returns it as a file download.
    Gracefully handles zero-snap state by providing a clean pre-game planning briefing template.
    """
    report = get_scouting_report(team_name=team_name, game_id=game_id, phase=phase, mode=mode, season=season)
    total_plays = report.get("total_plays", 0)

    clean_team = re.sub(r'[^a-zA-Z0-9]', '_', team_name)
    timestamp_str = datetime.datetime.now().strftime("%Y-%m-%d %I:%M %p")
    file_timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    season_tag = (season or "2026").upper()
    filename = f"Scouting_Report_{clean_team}_{phase.upper()}_{season_tag}_{file_timestamp}.html"

    rp = report.get("run_pass_ratio", {"run_count": 0, "pass_count": 0, "run_pct": 0.0, "pass_pct": 0.0})
    ym = report.get("yards_metrics", {"avg_gain_per_play": 0.0, "avg_rush_gain": 0.0, "avg_pass_gain": 0.0, "stuff_rate_pct": 0.0, "stuff_count": 0})
    dt = report.get("downs_tendencies", {})
    dist = report.get("distance_tendencies", {})
    zt = report.get("zone_tendencies", {})

    phase_label = phase.upper()
    mode_label = "OPPONENT SCOUT" if mode == "opponent" else "SELF-SCOUT"
    team_title = html.escape(team_name)
    game_label = html.escape(game_id) if game_id else f"ALL GAMES ({season_tag} SEASON)"

    # Down tendency rows & visual charts
    down_rows_html = ""
    down_chart_bars = ""
    for down in [1, 2, 3, 4]:
        s = dt.get(f"down_{down}", {"total_plays": 0, "run_pct": 0.0, "pass_pct": 0.0, "avg_gain": 0.0})
        down_rows_html += f"""
        <tr>
            <td><strong>{down} Down</strong></td>
            <td><strong>{s.get('total_plays', 0)}</strong></td>
            <td><strong style="color:#b45309;">{s.get('run_pct', 0.0)}%</strong></td>
            <td><strong style="color:#1d4ed8;">{s.get('pass_pct', 0.0)}%</strong></td>
            <td><strong>{s.get('avg_gain', 0.0)} yds</strong></td>
        </tr>
        """
        down_chart_bars += f"""
        <div style="margin-bottom: 10px;">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:3px;">
                <span><strong>{down} Down</strong> ({s.get('total_plays', 0)} plays, {s.get('avg_gain', 0.0)} ypp)</span>
                <span><span style="color:#b45309; font-weight:700;">{s.get('run_pct', 0.0)}% Run</span> | <span style="color:#1d4ed8; font-weight:700;">{s.get('pass_pct', 0.0)}% Pass</span></span>
            </div>
            <div style="display:flex; height:18px; border-radius:4px; overflow:hidden; background:#e2e8f0;">
                <div style="width:{s.get('run_pct', 0.0)}%; background:#b45309;"></div>
                <div style="width:{s.get('pass_pct', 0.0)}%; background:#1d4ed8;"></div>
            </div>
        </div>
        """

    # Distance rows
    dist_rows_html = ""
    if dist:
        for k, s in dist.items():
            dist_rows_html += f"""
            <tr>
                <td><strong>{html.escape(s.get('label', ''))}</strong></td>
                <td><strong>{s.get('total_plays', 0)}</strong></td>
                <td><strong style="color:#b45309;">{s.get('run_pct', 0.0)}%</strong></td>
                <td><strong style="color:#1d4ed8;">{s.get('pass_pct', 0.0)}%</strong></td>
                <td><strong>{s.get('avg_gain', 0.0)} yds</strong></td>
            </tr>
            """
    else:
        for label in ["Short (1-3 yds)", "Medium (4-7 yds)", "Long (8+ yds)"]:
            dist_rows_html += f"<tr><td><strong>{label}</strong></td><td>0</td><td>0.0%</td><td>0.0%</td><td>0.0 yds</td></tr>"

    # Zone rows
    zone_rows_html = ""
    if zt:
        for k, s in zt.items():
            zone_rows_html += f"""
            <tr>
                <td><strong>{html.escape(s.get('zone', ''))}</strong></td>
                <td><strong>{s.get('total_plays', 0)}</strong></td>
                <td><strong style="color:#b45309;">{s.get('run_pct', 0.0)}%</strong></td>
                <td><strong style="color:#1d4ed8;">{s.get('pass_pct', 0.0)}%</strong></td>
                <td><strong>{s.get('avg_gain', 0.0)} yds</strong></td>
            </tr>
            """
    else:
        for z in ["Backed Up (Own 1-20)", "Open Field (Own 21 - Opp 21)", "Red Zone (Inside Opp 20)"]:
            zone_rows_html += f"<tr><td><strong>{z}</strong></td><td>0</td><td>0.0%</td><td>0.0%</td><td>0.0 yds</td></tr>"

    stuff_color = "#b91c1c" if ym.get('stuff_rate_pct', 0.0) > 25.0 else "#047857"

    if total_plays == 0:
        chart_section_html = """
        <div style="background:#eff6ff; border:1px solid #bfdbfe; border-radius:6px; padding:16px; margin-bottom:20px; color:#1e40af; font-size:12px;">
            <strong>Pending Film Ingestion:</strong> 0 snaps recorded for this season/filter. The situational tables below are formatted as a game-planning briefing template. Ingest game film in the Film tab to generate live visual tendency splits.
        </div>
        """
    else:
        chart_section_html = f"""
        <div class="chart-box">
            <div class="section-title">Visual Tendency Charts</div>
            <div style="margin-bottom: 20px;">
                <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px;">
                    <strong>Overall Play Call Split</strong>
                    <span><strong style="color:#b45309;">{rp['run_pct']}% Run ({rp['run_count']})</strong> &bull; <strong style="color:#1d4ed8;">{rp['pass_pct']}% Pass ({rp['pass_count']})</strong></span>
                </div>
                <div style="display:flex; height:24px; border-radius:6px; overflow:hidden; background:#e2e8f0;">
                    <div style="width:{rp['run_pct']}%; background:#b45309; display:flex; align-items:center; justify-content:center; color:#fff; font-size:11px; font-weight:700;">{rp['run_pct'] if rp['run_pct'] > 15 else ''}%</div>
                    <div style="width:{rp['pass_pct']}%; background:#1d4ed8; display:flex; align-items:center; justify-content:center; color:#fff; font-size:11px; font-weight:700;">{rp['pass_pct'] if rp['pass_pct'] > 15 else ''}%</div>
                </div>
            </div>

            <div style="font-size:12px; font-weight:700; margin-bottom:8px; color:#1e3a8a;">Down-by-Down Run vs Pass Breakdown</div>
            {down_chart_bars}
        </div>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Coaching Report - {team_title} ({phase_label})</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background: #f8fafc;
            color: #0f172a;
            margin: 0;
            padding: 32px 20px;
            line-height: 1.5;
        }}
        .report-container {{
            max-width: 1080px;
            margin: 0 auto;
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 32px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.06);
        }}
        .header {{
            border-bottom: 2px solid #1e3a8a;
            padding-bottom: 20px;
            margin-bottom: 24px;
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
        }}
        .title {{
            font-size: 22px;
            font-weight: 800;
            color: #1e3a8a;
            letter-spacing: -0.02em;
        }}
        .subtitle {{
            font-size: 13px;
            color: #64748b;
            margin-top: 6px;
        }}
        .badge {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 700;
            text-transform: uppercase;
        }}
        .badge-blue {{ background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }}
        .badge-gold {{ background: #fffbeb; color: #b45309; border: 1px solid #fde68a; }}
        .badge-neutral {{ background: #f1f5f9; color: #475569; border: 1px solid #cbd5e1; }}
        .metrics-banner {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 10px 16px;
            margin-bottom: 24px;
            font-size: 12px;
            display: flex;
            gap: 12px;
            align-items: center;
            flex-wrap: wrap;
        }}
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 16px;
            margin-bottom: 28px;
        }}
        .kpi-card {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 16px;
        }}
        .kpi-title {{
            font-size: 11px;
            font-weight: 700;
            color: #64748b;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}
        .kpi-val {{
            font-size: 24px;
            font-weight: 800;
            color: #1e3a8a;
            margin-top: 4px;
        }}
        .kpi-sub {{
            font-size: 11px;
            color: #64748b;
            margin-top: 4px;
        }}
        .section-title {{
            font-size: 14px;
            font-weight: 800;
            color: #1e3a8a;
            text-transform: uppercase;
            letter-spacing: 0.03em;
            margin-bottom: 12px;
            border-bottom: 1px solid #e2e8f0;
            padding-bottom: 6px;
        }}
        .chart-box {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 18px;
            margin-bottom: 24px;
        }}
        .table-grid {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 16px;
            margin-bottom: 24px;
        }}
        .table-box {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 14px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 12px;
            margin-top: 6px;
        }}
        th {{
            background: #e2e8f0;
            color: #334155;
            text-align: left;
            padding: 6px 8px;
            font-weight: 700;
            font-size: 10px;
            text-transform: uppercase;
        }}
        td {{
            padding: 6px 8px;
            border-bottom: 1px solid #e2e8f0;
        }}
        .btn-print {{
            background: #1e3a8a;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 6px;
            font-weight: 700;
            font-size: 12px;
            cursor: pointer;
        }}
        @media print {{
            body {{ background: #fff; padding: 0; }}
            .report-container {{ border: none; box-shadow: none; padding: 0; max-width: 100%; }}
            .no-print {{ display: none !important; }}
            .kpi-grid, .table-grid, .chart-box {{ break-inside: avoid; }}
        }}
    </style>
</head>
<body>
    <div class="report-container">
        <div class="header">
            <div>
                <div class="title">FLORIDA CLASS 6A FOOTBALL - COACHING SCOUTING REPORT</div>
                <div class="subtitle">
                    Program: <strong>{team_title}</strong> &bull; Perspective: <strong>{mode_label}</strong> &bull; Phase: <strong>{phase_label}</strong> &bull; Game: <strong>{game_label}</strong>
                </div>
            </div>
            <div style="text-align: right;">
                <button class="btn-print no-print" onclick="window.print()">Print / Save PDF</button>
                <div style="font-size: 11px; color: #64748b; margin-top: 6px;">Generated: {timestamp_str}</div>
            </div>
        </div>

        <div class="metrics-banner">
            <strong>Custom Metrics Status:</strong>
            <span class="badge badge-neutral">Success: UNDEFINED (NULL)</span>
            <span class="badge badge-neutral">Explosive Pass: UNDEFINED (NULL)</span>
            <span class="badge badge-neutral">Explosive Run: UNDEFINED (NULL)</span>
            <span style="color:#64748b; margin-left:auto; font-size:11px;">(Formulas unconfigured)</span>
        </div>

        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-title">Evaluated Snaps</div>
                <div class="kpi-val">{report['total_plays']} <span style="font-size:13px; font-weight:600; color:#1d4ed8;">plays</span></div>
                <div class="kpi-sub">Phase: {phase_label}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Run / Pass Ratio</div>
                <div class="kpi-val" style="color:#b45309; font-size:20px;">{rp['run_pct']}% Run / {rp['pass_pct']}% Pass</div>
                <div class="kpi-sub">{rp['run_count']} runs, {rp['pass_count']} passes</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Yards Per Play (YPP)</div>
                <div class="kpi-val" style="color:#047857;">{ym['avg_gain_per_play']} <span style="font-size:13px;">yds</span></div>
                <div class="kpi-sub">Rush: {ym['avg_rush_gain']} yds | Pass: {ym['avg_pass_gain']} yds</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Run Stuff Rate (&lt;=0 Yds)</div>
                <div class="kpi-val" style="color:{stuff_color};">{ym['stuff_rate_pct']}%</div>
                <div class="kpi-sub">{ym['stuff_count']} run stops at or behind line</div>
            </div>
        </div>

        {chart_section_html}

        <div class="table-grid">
            <div class="table-box">
                <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:#1e3a8a;">Tendency by Down</div>
                <table>
                    <thead><tr><th>Down</th><th>Plays</th><th>Run%</th><th>Pass%</th><th>Avg</th></tr></thead>
                    <tbody>
                        {down_rows_html}
                    </tbody>
                </table>
            </div>

            <div class="table-box">
                <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:#1e3a8a;">Tendency by Distance</div>
                <table>
                    <thead><tr><th>Situation</th><th>Plays</th><th>Run%</th><th>Pass%</th><th>Avg</th></tr></thead>
                    <tbody>
                        {dist_rows_html}
                    </tbody>
                </table>
            </div>

            <div class="table-box">
                <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:#1e3a8a;">Tendency by Field Zone</div>
                <table>
                    <thead><tr><th>Zone</th><th>Plays</th><th>Run%</th><th>Pass%</th><th>Avg</th></tr></thead>
                    <tbody>
                        {zone_rows_html}
                    </tbody>
                </table>
            </div>
        </div>
    </div>
</body>
</html>"""

    # Directly save a copy to the user's Downloads directory
    downloads_dir = os.path.expanduser("~/Downloads")
    filepath = None
    if os.path.exists(downloads_dir):
        try:
            filepath = os.path.join(downloads_dir, filename)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(html_content)
        except Exception:
            pass

    return Response(
        content=html_content,
        media_type="text/html",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-Filename": filename,
            "X-Export-Filepath": filepath or "",
        }
    )


@api_router.get("/scouting/export-pdf")
def export_scouting_pdf(
    team_name: str = Query("Spruce Creek", description="Opponent team name to scout"),
    host_team: str = Query("Flagler Palm Coast", description="Host team"),
    venue: str = Query("team_a_home", description="Venue: team_a_home, team_b_home, neutral"),
    season: str = Query("2026", description="Season year"),
    passkey: Optional[str] = Depends(verify_passkey),
):
    """
    Exports a print-ready multi-page Coaching PDF Dossier with Cover Page Matchup Predictor,
    live team stats, calibrated win probability, 2026 common opponents, all-time series,
    statewide statistical leaderboards, and Opponent Offense & Defense breakdowns.
    Directly saves a copy to ~/Downloads/ and returns it as a binary PDF attachment.
    """
    import tempfile
    import shutil
    from generate_coaching_report import generate_html_report, convert_html_to_pdf

    clean_team = re.sub(r'[^a-zA-Z0-9]', '_', team_name)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    pdf_filename = f"Coaching_Dossier_FPC_vs_{clean_team}_{season}_{timestamp}.pdf"

    downloads_dir = os.path.expanduser("~/Downloads")
    desktop_dir = os.path.expanduser("~/Desktop")

    temp_html = os.path.join(tempfile.gettempdir(), f"report_{clean_team}_{timestamp}.html")
    generate_html_report(temp_html)

    pdf_path = os.path.join(downloads_dir, pdf_filename)
    success = convert_html_to_pdf(temp_html, pdf_path)

    # Also place a copy on Desktop
    desktop_copy = os.path.join(desktop_dir, f"FPC_vs_{clean_team}_Game_Week_Scouting_Report.pdf")
    if success and os.path.exists(pdf_path):
        try:
            shutil.copy2(pdf_path, desktop_copy)
        except Exception:
            pass

    if not success or not os.path.exists(pdf_path):
        with open(temp_html, "r", encoding="utf-8") as f:
            html_text = f.read()
        return Response(
            content=html_text,
            media_type="text/html",
            headers={"Content-Disposition": f'inline; filename="{pdf_filename.replace(".pdf", ".html")}"'}
        )

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{pdf_filename}"',
            "X-Export-Filename": pdf_filename,
            "X-Export-Filepath": pdf_path,
        }
    )


# --- DATABASE MANAGEMENT & SYNCHRONIZATION STATE ---
db_update_lock = threading.Lock()
db_update_state = {
    "is_running": False,
    "current_target": None,
    "progress_message": "Database is ready.",
    "last_updated": None,
    "last_result": None,
    "error": None,
}


def run_database_update(target: str):
    global db_update_state
    try:
        conn = sqlite3.connect(DB_PATH, timeout=60)
        results = {}

        if target in ("teams", "all"):
            with db_update_lock:
                db_update_state["progress_message"] = "Fetching statewide teams and standings..."
            from scripts.pull_6a_statewide import pull_teams
            results["teams"] = pull_teams(conn)

        if target in ("ratings", "all"):
            with db_update_lock:
                db_update_state["progress_message"] = "Fetching official computer ratings and Strength of Schedule..."
            from scripts.pull_raw_scores_and_ratings import pull_official_ratings
            pull_official_ratings(conn)
            results["ratings"] = "Updated"

        if target in ("scores", "all"):
            with db_update_lock:
                db_update_state["progress_message"] = "Fetching raw game scores and margins across Class 6A..."
            from scripts.pull_raw_scores_and_ratings import pull_all_raw_scores
            pull_all_raw_scores(conn)
            results["scores"] = "Updated"

        if target in ("leaderboards", "all"):
            with db_update_lock:
                db_update_state["progress_message"] = "Fetching 17 statewide stat leaderboards..."
            from scripts.enrich_database import pull_all_leaderboards
            pull_all_leaderboards(conn)
            results["leaderboards"] = "Updated"

        if target in ("rosters", "all"):
            with db_update_lock:
                db_update_state["progress_message"] = "Fetching Class 6A player rosters (5,000+ athletes)..."
            from scripts.enrich_database import pull_all_rosters
            pull_all_rosters(conn)
            results["rosters"] = "Updated"

        conn.close()
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with db_update_lock:
            db_update_state["is_running"] = False
            db_update_state["progress_message"] = f"Completed update for '{target}'."
            db_update_state["last_updated"] = now_str
            db_update_state["last_result"] = results
            db_update_state["error"] = None
    except Exception as exc:
        with db_update_lock:
            db_update_state["is_running"] = False
            db_update_state["progress_message"] = f"Update failed: {str(exc)}"
            db_update_state["error"] = str(exc)


@api_router.get("/data/status")
def get_database_status():
    """Returns database summary counts and background synchronization state."""
    conn = get_db_connection()
    cursor = conn.cursor()

    def get_count(table: str, where_clause: str = "") -> int:
        try:
            sql = f"SELECT count(*) FROM {table} {where_clause};"
            cursor.execute(sql)
            return cursor.fetchone()[0]
        except Exception:
            return 0

    counts = {
        "teams": get_count("teams"),
        "ratings": get_count("teams", "WHERE maxpreps_rating IS NOT NULL"),
        "scores": get_count("game_scores"),
        "leaderboards": get_count("player_leaderboards"),
        "rosters": get_count("rosters"),
        "plays": get_count("play_by_play"),
        "participations": get_count("play_participation"),
    }
    conn.close()

    with db_update_lock:
        state_copy = dict(db_update_state)

    return {
        "counts": counts,
        "update_state": state_copy,
    }


@api_router.post("/data/update/{target}")
def trigger_database_update(target: str):
    """
    Triggers an asynchronous database update for the specified component.
    Accepted targets: 'teams', 'ratings', 'scores', 'leaderboards', 'rosters', 'all'.
    """
    valid_targets = {"teams", "ratings", "scores", "leaderboards", "rosters", "all"}
    target = target.lower().strip()
    if target not in valid_targets:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid target '{target}'. Must be one of: {', '.join(sorted(valid_targets))}",
        )

    with db_update_lock:
        if db_update_state["is_running"]:
            return {
                "status": "busy",
                "message": f"An update job is already in progress ({db_update_state['current_target']}). Please wait for it to complete.",
                "current_target": db_update_state["current_target"],
            }
        db_update_state["is_running"] = True
        db_update_state["current_target"] = target
        db_update_state["progress_message"] = f"Initializing update for '{target}'..."
        db_update_state["error"] = None

    worker_thread = threading.Thread(
        target=run_database_update,
        args=(target,),
        daemon=True,
    )
    worker_thread.start()

    return {
        "status": "started",
        "target": target,
        "message": f"Database update for '{target}' started in the background.",
    }


# Include protected API router
app.include_router(api_router)


# --- BROWSER UPLOAD PAGE WITH PASSKEY AUTHENTICATION ---
@app.get("/upload", response_class=HTMLResponse)
def upload_page():
    """Serves a clean, interactive browser upload page with passkey authentication."""
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <title>Upload Play-by-Play CSV | Florida 6A Analytics</title>
      <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f8fafc; color: #0f172a; margin: 0; padding: 40px 20px; display: flex; justify-content: center; }}
        .card {{ background: #ffffff; border-radius: 12px; padding: 32px; max-width: 560px; width: 100%; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.06), 0 2px 4px -2px rgba(0,0,0,0.04); border: 1px solid #e2e8f0; }}
        h1 {{ margin-top: 0; font-size: 22px; color: #0f172a; font-weight: 700; }}
        p {{ color: #64748b; font-size: 14px; line-height: 1.5; }}
        .form-group {{ margin-bottom: 20px; }}
        label {{ display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; color: #334155; }}
        input[type="text"], input[type="password"], input[type="file"] {{ width: 100%; box-sizing: border-box; padding: 10px 12px; border-radius: 6px; border: 1px solid #cbd5e1; background: #ffffff; color: #0f172a; font-size: 14px; outline: none; transition: border-color 0.2s; }}
        input[type="text"]:focus, input[type="password"]:focus {{ border-color: #1d4ed8; }}
        .btn {{ background: #1e3a8a; color: white; border: none; border-radius: 6px; padding: 12px 20px; font-size: 15px; font-weight: 600; cursor: pointer; width: 100%; transition: background 0.2s; }}
        .btn:hover {{ background: #1d4ed8; }}
        .badge {{ display: inline-block; background: #f1f5f9; padding: 6px 10px; border-radius: 6px; font-size: 12px; color: #475569; margin-top: 10px; border: 1px solid #e2e8f0; }}
        #result {{ margin-top: 20px; padding: 14px; border-radius: 6px; display: none; font-size: 14px; }}
        .success {{ background: #ecfdf5; color: #065f46; border: 1px solid #10b981; }}
        .error {{ background: #fef2f2; color: #991b1b; border: 1px solid #ef4444; }}
      </style>
    </head>
    <body>
      <div class="card">
        <h1>Private Play-by-Play Upload</h1>
        <p>Drop an exported <strong>Hudl Assist / Hudl Sideline</strong> CSV file below. Enter your team passkey to authenticate.</p>
        <div class="badge">Success, explosive pass, and explosive run metrics left undefined (NULL) until coach formulas are set.</div>
        <form id="uploadForm" style="margin-top: 20px;" enctype="multipart/form-data">
          <div class="form-group">
            <label for="passkey">API Passkey</label>
            <input type="password" id="passkey" placeholder="Enter passkey to authorize" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" required>
          </div>
          <div class="form-group">
            <label for="team">Team Name</label>
            <input type="text" id="team" name="team" value="Flagler Palm Coast" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" required>
          </div>
          <div class="form-group">
            <label for="opponent">Opponent Name (Optional)</label>
            <input type="text" id="opponent" name="opponent" placeholder="e.g. Matanzas, Tocoi Creek" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false">
          </div>
          <div class="form-group">
            <label for="game_id">Game ID (Optional)</label>
            <input type="text" id="game_id" name="game_id" placeholder="e.g. 2026_WK1_FPC_MAT" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false">
          </div>
          <div class="form-group">
            <label for="file">Select CSV File</label>
            <input type="file" id="file" name="file" accept=".csv" required>
          </div>
          <button type="submit" class="btn" id="submitBtn">Upload & Ingest Snaps</button>
        </form>
        <div id="result"></div>
      </div>
      <script>
        const savedKey = localStorage.getItem('fpc_passkey') || '{API_PASSKEY}';
        if (savedKey) document.getElementById('passkey').value = savedKey;

        const form = document.getElementById('uploadForm');
        const resDiv = document.getElementById('result');
        const btn = document.getElementById('submitBtn');
        form.addEventListener('submit', async (e) => {{
          e.preventDefault();
          btn.disabled = true;
          btn.innerText = 'Uploading...';
          resDiv.style.display = 'none';

          const passkey = document.getElementById('passkey').value.trim();
          localStorage.setItem('fpc_passkey', passkey);

          const formData = new FormData(form);
          formData.delete('passkey');

          try {{
            const resp = await fetch('/api/play-by-play/upload', {{
              method: 'POST',
              headers: {{ 'X-API-Key': passkey }},
              body: formData
            }});
            const data = await resp.json();
            if (resp.ok) {{
              resDiv.className = 'success';
              resDiv.innerHTML = `<strong>Success!</strong> Ingested & indexed <strong>${{data.plays_uploaded}}</strong> plays for ${{data.team}}.<br><strong>Game ID:</strong> <code>${{data.game_id}}</code><br><strong>Sample Play Code:</strong> <code>${{data.sample_play_code || ''}}</code><br><br><a href="/api/play-by-play/${{encodeURIComponent(data.team)}}?passkey=${{encodeURIComponent(passkey)}}" target="_blank" style="color:#047857; font-weight:600; text-decoration:underline;">View Ingested Plays API</a> &bull; <a href="/dashboard" style="color:#1d4ed8; font-weight:600; text-decoration:underline; margin-left:8px;">Open Dashboard</a>`;
              resDiv.style.display = 'block';
              document.getElementById('file').value = '';
            }} else {{
              throw new Error(data.detail || 'Upload failed');
            }}
          }} catch (err) {{
            resDiv.className = 'error';
            resDiv.innerText = err.message;
            resDiv.style.display = 'block';
          }} finally {{
            btn.disabled = false;
            btn.innerText = 'Upload & Ingest Snaps';
          }}
        }});
      </script>
    </body>
    </html>
    """
