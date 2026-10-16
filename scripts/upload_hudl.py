"""
CLI script to upload and ingest Hudl play-by-play CSVs into the SQLite database (`florida_6a.db`).
Note: The success metric is left UNDEFINED (NULL) per user requirements until defined.
"""

import argparse
import json
import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "florida_6a.db")


def ingest_csv(
    file_path: str,
    team_name: str,
    opponent_name: str = None,
    game_id: str = None,
    db_path: str = DB_PATH,
) -> int:
    df = pd.read_csv(file_path)

    # Normalize column names: strip spaces and convert to uppercase for flexible matching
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

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    count = 0
    for idx, row in df.iterrows():
        d = int(row[down_series.name]) if down_series is not None and pd.notna(row[down_series.name]) else None
        dist = int(row[dist_series.name]) if dist_series is not None and pd.notna(row[dist_series.name]) else None
        gain = int(row[gain_series.name]) if gain_series is not None and pd.notna(row[gain_series.name]) else None
        ptype = str(row[type_series.name]).strip().lower() if type_series is not None and pd.notna(row[type_series.name]) else None
        qtr = int(row[qtr_series.name]) if qtr_series is not None and pd.notna(row[qtr_series.name]) else None
        ydl = int(row[ydl_series.name]) if ydl_series is not None and pd.notna(row[ydl_series.name]) else None
        desc = str(row[desc_series.name]).strip() if desc_series is not None and pd.notna(row[desc_series.name]) else None

        # Convert full row to JSON so no original data is lost
        raw_json = json.dumps(row.dropna().to_dict())

        cursor.execute(
            """
            INSERT INTO play_by_play (
                game_id, team, opponent, quarter, down, distance, yardline,
                play_type, yards_gained, is_success, raw_play_data, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                game_id or "GAME_UPLOAD",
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
            ),
        )
        count += 1

    conn.commit()
    conn.close()
    print(f"Successfully uploaded {count} plays for '{team_name}' into {db_path}.")
    print("Note: 'is_success' has been left UNDEFINED (NULL) per instructions.")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Upload Hudl play-by-play CSV to SQLite.")
    parser.add_argument("csv_path", help="Path to the Hudl CSV file")
    parser.add_argument("--team", default="Flagler Palm Coast", help="Team name (default: Flagler Palm Coast)")
    parser.add_argument("--opponent", default=None, help="Opponent team name")
    parser.add_argument("--game-id", default=None, help="Optional Game ID tag")
    args = parser.parse_args()

    ingest_csv(args.csv_path, args.team, args.opponent, args.game_id)
