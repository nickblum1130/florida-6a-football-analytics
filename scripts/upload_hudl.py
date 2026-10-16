"""
CLI script to upload and ingest Hudl play-by-play CSVs into the SQLite database (`florida_6a.db`).
Automatically indexes each game with a unique game_id and every snap with play_code and play_number.
Note: The success metric is left UNDEFINED (NULL) per user requirements until defined.
"""

import argparse
import datetime
import json
import os
import re
import sqlite3
import uuid
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "florida_6a.db")


def clean_identifier(name: str) -> str:
    """Sanitizes names into uppercase alphanumeric indexable keys."""
    if not name:
        return ""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name.strip()).strip("_").upper()
    return cleaned


def generate_game_id(
    df: pd.DataFrame,
    team: str,
    opponent: str = None,
    provided_game_id: str = None,
) -> str:
    """Generates an indexable, unique game_id if not already provided."""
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
    uid = uuid.uuid4().hex[:6].upper()

    if opp_clean:
        return f"GAME_{team_clean}_VS_{opp_clean}_{date_str}_{uid}"
    return f"GAME_{team_clean}_{date_str}_{uid}"


def ingest_csv(
    file_path: str,
    team_name: str,
    opponent_name: str = None,
    game_id: str = None,
    db_path: str = DB_PATH,
) -> int:
    df = pd.read_csv(file_path)

    # Normalize column names
    col_map = {col: col.strip().upper() for col in df.columns}
    inv_map = {v: k for k, v in col_map.items()}

    def get_val(possible_keys, default=None):
        for k in possible_keys:
            if k in inv_map:
                return df[inv_map[k]]
        return default

    # 1. Filter to Offense if 'ODK' exists
    odk_series = get_val(["ODK", "O/D/K", "OFF/DEF"])
    if odk_series is not None:
        mask = odk_series.astype(str).str.strip().str.upper().isin(["O", "OFF", "OFFENSE"])
        df = df[mask]

    # 2. Extract key variables
    down_series = get_val(["DN", "DOWN"])
    dist_series = get_val(["DIST", "DISTANCE", "YARDS TO GO", "TG"])
    gain_series = get_val(["GN/LS", "GAIN", "YARDS", "YDS", "GAIN/LOSS", "YARDS GAINED"])
    type_series = get_val(["PLAY TYPE", "PLAY_TYPE", "TYPE", "RUN/PASS"])
    qtr_series = get_val(["QTR", "QUARTER"])
    ydl_series = get_val(["YARD LN", "YARDLINE", "YARD_LINE", "YD LN"])
    desc_series = get_val(["RESULT", "PLAY", "PLAY DESCRIPTION", "DESCRIPTION", "COMMENTS"])

    # Determine unique, indexable game ID
    final_game_id = generate_game_id(df, team_name, opponent_name, game_id)

    # Detect existing play number column if available in CSV
    play_num_col = None
    for candidate in [
        "PLAY #", "PLAY_NUM", "PLAY NUMBER", "PLAY NO", "PLAY_NO",
        "SNAP #", "SNAP", "CLIP #", "CLIP NUMBER", "PLAY_ID", "PLAY ID",
    ]:
        if candidate in inv_map:
            play_num_col = inv_map[candidate]
            break

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    count = 0
    for idx, (_, row) in enumerate(df.iterrows()):
        d = int(row[down_series.name]) if down_series is not None and pd.notna(row[down_series.name]) else None
        dist = int(row[dist_series.name]) if dist_series is not None and pd.notna(row[dist_series.name]) else None
        gain = int(row[gain_series.name]) if gain_series is not None and pd.notna(row[gain_series.name]) else None
        ptype = str(row[type_series.name]).strip().lower() if type_series is not None and pd.notna(row[type_series.name]) else None
        qtr = int(row[qtr_series.name]) if qtr_series is not None and pd.notna(row[qtr_series.name]) else None
        ydl = int(row[ydl_series.name]) if ydl_series is not None and pd.notna(row[ydl_series.name]) else None
        desc = str(row[desc_series.name]).strip() if desc_series is not None and pd.notna(row[desc_series.name]) else None

        # Play number & code indexing
        p_num = None
        if play_num_col is not None and pd.notna(row[play_num_col]):
            try:
                p_num = int(float(str(row[play_num_col]).strip()))
            except (ValueError, TypeError):
                p_num = idx + 1
        else:
            p_num = idx + 1

        play_code = f"{final_game_id}_P{p_num:03d}"
        raw_json = json.dumps(row.dropna().to_dict())

        cursor.execute(
            """
            INSERT INTO play_by_play (
                game_id, team, opponent, quarter, down, distance, yardline,
                play_type, yards_gained, is_success, raw_play_data, description,
                play_number, play_code, is_explosive_pass, is_explosive_run
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                final_game_id,
                team_name,
                opponent_name or "OPPONENT",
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
            ),
        )
        count += 1

    conn.commit()
    conn.close()
    print(f"✅ Successfully uploaded and indexed {count} plays for '{team_name}' into {db_path}.")
    print(f"👉 Indexed under Game ID: '{final_game_id}'")
    print(f"👉 Sample Play Index: '{final_game_id}_P001'")
    print("👉 Note: Success, explosive pass, and explosive run metrics left UNDEFINED (NULL) per instructions.")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Upload Hudl play-by-play CSV to SQLite.")
    parser.add_argument("csv_path", help="Path to the Hudl CSV file")
    parser.add_argument("--team", default="Flagler Palm Coast", help="Team name (default: Flagler Palm Coast)")
    parser.add_argument("--opponent", default=None, help="Opponent team name")
    parser.add_argument("--game-id", default=None, help="Optional Game ID tag")
    parser.add_argument("--db", default=DB_PATH, help=f"Database file path (default: {DB_PATH})")
    args = parser.parse_args()

    ingest_csv(args.csv_path, args.team, args.opponent, args.game_id, args.db)
