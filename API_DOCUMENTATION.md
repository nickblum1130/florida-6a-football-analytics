# Florida Class 6A Football Analytics Platform & API

A high-performance Python FastAPI service and SQLite database engine for analyzing, scouting, and comparing high school football teams across Florida Class 6A.

---

## Key Highlights & Dataset Size

The local database (`florida_6a.db`) comes pre-populated and ready to query:
- **81 High Schools**: Complete records, points for/against, point differential, scoring offense/defense averages, and home/away splits across all of Florida Class 6A.
- **Official MaxPreps Computer Ratings & Strength of Schedule (SOS)**: Live Freeman ratings (1 to 81) and national/state SOS metrics.
- **425 Head-to-Head Game Results**: Full regular season game scores with winner, loser, raw margins, and capped margins (21-point blowout cap).
- **1,413 Leaderboard Athletes Across All 17 Stat Categories**: Passing, Rushing, Receiving, Scoring, Touchdowns, Total Offense, Tackles, Sacks, Interceptions, Field Goals, PATs, Punting, Kickoffs, and Returns.
- **5,024 High School Football Rosters**: Player names, jersey numbers, positions, height, weight, and graduation classes for every 6A program.
- **Play-by-Play Ingestion Engine**: Ready to ingest Hudl CSV exports via HTTP POST or CLI.

---

## Quickstart

### 1. Requirements & Setup
Make sure you have Python 3.9+ installed.

```bash
# Clone or navigate to the repository directory
cd /path/to/FPC

# (Optional) Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install required dependencies
pip install fastapi uvicorn requests beautifulsoup4 pandas python-multipart
```

### 2. Launch the API Server
Start the local API with hot-reload enabled:

```bash
uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

Once running:
- **Interactive Swagger Documentation**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **ReDoc Interactive Documentation**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- **Root Health & Endpoint Index**: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

---

## 🔒 Authentication & Passkey Security

All `/api/*` endpoints are private and protected against unauthorized data scraping.

To access the API, you must provide the passkey:

### Default Passkey
`flagler-palm-coast-1974`
*(You can customize this anytime by setting the `API_PASSKEY` environment variable).*

### How to Authenticate:
1. **HTTP Header (Recommended for scripts/cURL)**:
   Add header: `X-API-Key: flagler-palm-coast-1974`
   ```bash
   curl -H "X-API-Key: flagler-palm-coast-1974" "http://127.0.0.1:8000/api/rankings"
   ```
2. **URL Query Parameter (Easiest for browser links)**:
   Append `?passkey=flagler-palm-coast-1974` to any URL:
   `http://127.0.0.1:8000/api/rankings?passkey=flagler-palm-coast-1974`
3. **Interactive Swagger Docs (`/docs`)**:
   Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs), click the green **Authorize** button at the top right, enter the passkey, and click Authorize.
4. **Browser Upload UI (`/upload`)**:
   Enter the passkey in the **API Passkey** field when uploading files.

---

### 1. Root & Catalog
`GET /`
Returns API metadata, database counts, and all available route descriptions.

---

### 2. Statewide Power Rankings & Ratings
`GET /api/rankings`

Returns official MaxPreps Computer Ratings, Strength of Schedule (SOS), and records for all 81 schools.

- **Query Parameters**:
  - `limit` (int, default: 81): Max number of teams to return.

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/rankings?limit=5"
```

**Example JSON Response**:
```json
{
  "total_teams": 5,
  "rankings": [
    {
      "official_rank": 1,
      "school_name": "Columbus",
      "record": "7-1",
      "win_pct": 0.875,
      "maxpreps_rating": 91.58,
      "strength_of_schedule": 43.63,
      "rank_movement": "0",
      "points_for": 343,
      "points_against": 93,
      "point_differential": 250,
      "scoring_offense": 42.9,
      "scoring_defense": 11.6,
      "streak": "5W"
    },
    {
      "official_rank": 2,
      "school_name": "Vero Beach",
      "record": "7-1",
      "win_pct": 0.875,
      "maxpreps_rating": 79.66,
      "strength_of_schedule": 42.94,
      "rank_movement": "4",
      "points_for": 225,
      "points_against": 107,
      "point_differential": 118,
      "scoring_offense": 28.1,
      "scoring_defense": 13.4,
      "streak": "5W"
    }
  ]
}
```

---

### 3. Head-to-Head Matchup Comparison & Calibrated Probability Engine
`GET /api/matchup/{team1}/{team2}`

Compares two Class 6A programs side-by-side using a deterministic, calibrated rating model. Calculates the venue-adjusted net point spread, logistic win probabilities, pace-adjusted projected final scores, multi-year head-to-head series records, and current-season common opponents.

- **Path Parameters**:
  - `team1` (string): First team name (e.g. `Flagler Palm Coast` or `Flagler`)
  - `team2` (string): Second team name (e.g. `Tocoi Creek`, `Spruce Creek`, or `DeLand`)

- **Query Parameters**:
  - `venue` (string, optional, default: `"team_a_home"`):
    - `"team_a_home"` / `"home"`: Awards +2.5 points Home Field Advantage to Team A.
    - `"team_b_home"` / `"away"`: Awards +2.5 points Home Field Advantage to Team B (-2.5 to Team A).
    - `"neutral"`: Neutral site (0.0 points HFA).
  - `season` (string, optional, default: `"2026"`): Filter year for common opponents (use `"all"` for all historical seasons).
  - `passkey` (string, required): API passkey authentication.

- **Mathematical Model & Formulas**:
  1. **Rating Differential ($\Delta R$)**:
     $$\Delta R = \text{Rating}_A - \text{Rating}_B$$
  2. **Strength of Schedule (SOS) Calibration**:
     $$\text{SOS}_{\text{adj}} = \text{clamp}(0.15 \times (\text{SOS}_A - \text{SOS}_B), -3.0, +3.0)$$
  3. **Net Point Spread ($S$)**:
     $$S = \Delta R + \text{HFA} + \text{SOS}_{\text{adj}}$$
     *(Positive indicates Team A is favored by $S$ points; negative indicates Team B is favored by $|S|$ points).*
  4. **Calibrated Win Probability (Logistic Power Model)**:
     $$P(\text{Win}_A) = \frac{1}{1 + 10^{-S / 13.5}} \times 100\%, \quad P(\text{Win}_B) = 100\% - P(\text{Win}_A)$$
     *The 13.5 divisor reflects the empirical standard deviation of point differentials in high school football.*
  5. **Spread-Coupled Projected Final Scores**:
     $$\text{Expected Total} = \text{clamp}(0.6 \times \text{Combined Scoring Pace} + 0.4 \times 46.0, 28.0, 72.0)$$
     $$\text{Score}_A = \text{round}\left(\frac{\text{Expected Total} + S}{2}\right), \quad \text{Score}_B = \text{round}\left(\frac{\text{Expected Total} - S}{2}\right)$$
     *Mathematically guarantees $\text{Score}_A - \text{Score}_B = \text{round}(S)$, strictly preventing contradictions between spread and final score.*

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/matchup/Flagler/Spruce%20Creek?venue=team_a_home&passkey=flagler-palm-coast-1974"
```

**Example JSON Response**:
```json
{
  "matchup": "Flagler Palm Coast vs Spruce Creek",
  "implied_spread": "Spruce Creek by ~9.6 pts",
  "favored_team": "Spruce Creek",
  "net_spread": -9.6,
  "team_a": {
    "school_name": "Flagler Palm Coast",
    "official_rank": 33,
    "maxpreps_rating": 50.74,
    "strength_of_schedule": 22.33,
    "record": "6-1",
    "ppg": 33.9,
    "papg": 10.4,
    "streak": "2W"
  },
  "team_b": {
    "school_name": "Spruce Creek",
    "official_rank": 18,
    "maxpreps_rating": 60.58,
    "strength_of_schedule": 37.81,
    "record": "4-4",
    "ppg": 17.0,
    "papg": 23.6,
    "streak": "4L"
  },
  "projected_scores": {
    "team_a_points": 17,
    "team_b_points": 27,
    "projected_total": 44,
    "projected_winner": "Spruce Creek"
  },
  "win_probabilities": {
    "team_a_pct": 16.3,
    "team_b_pct": 83.7
  },
  "model_breakdown": {
    "venue": "team_a_home",
    "venue_description": "Flagler Palm Coast (Home Field Advantage: +2.5 pts)",
    "home_field_advantage_pts": 2.5,
    "rating_differential_pts": -9.8,
    "sos_quality_adjustment_pts": -2.3,
    "expected_total_pts": 43.9,
    "formula_explanation": "Net Spread (-9.6 pts) = Rating Diff (-9.8) + Venue HFA (+2.5) + SOS Calibration (-2.3). Win probability calculated via standardized logistic power curve. Projected scores mathematically derived from expected total (43.9 O/U) and net spread."
  },
  "series_history": {
    "summary": "Series tied 2-2",
    "total_games": 4,
    "team_a_wins": 2,
    "team_b_wins": 2,
    "ties": 0,
    "games": [...]
  },
  "common_opponents": [...]
}
```

---

### 3B. Prediction Model Methodology & Specifications
`GET /api/model/methodology`

Returns structured machine-readable specifications and mathematical definitions for all components of the rating and prediction engine.

- **Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/model/methodology?passkey=flagler-palm-coast-1974"
```

---

### 4. Statewide Stat Leaders Across 17 Categories
`GET /api/stats/leaders`

Pulls the top ranked high school players in any category across the state.

- **Query Parameters**:
  - `subgroup` (string, optional): One of the 17 categories:
    - `Passing`, `Rushing`, `Receiving`, `Scoring`, `Touchdowns`, `Total Yards`
    - `Tackles`, `Sacks`, `Interceptions`
    - `Field Goals`, `PAT`, `Kick Scoring`, `Punts`, `Punt Returns`, `Kickoffs`, `Kickoff Returns`, `Total Returns`
  - `limit` (int, default: 25): Number of players to retrieve.

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/stats/leaders?subgroup=Passing&limit=3"
```

**Example JSON Response**:
```json
{
  "count": 3,
  "leaders": [
    {
      "rank": 1,
      "player_name": "Hudson West",
      "school_name": "Sarasota",
      "position": "QB",
      "stat_header": "Yds",
      "primary_stat": 1997.0,
      "stat_details": {
        "Yds": "1997",
        "Yds/G": "285.3",
        "Comp": "117",
        "Att": "176",
        "Pct": "0.665",
        "TD": "25",
        "Int": "2",
        "Rate": "140",
        "GP": "7"
      },
      "athlete_url": "https://www.maxpreps.com/fl/sarasota/sarasota-sailors/athletes/hudson-west/football/stats/?careerid=cdfpfv9ij78o8"
    }
  ]
}
```

---

### 5. Statewide Rosters & Player Search
`GET /api/rosters/search`

Filter through 5,000+ players across Florida Class 6A by position, class year, size, or school.

- **Query Parameters**:
  - `position` (string): e.g. `QB`, `WR`, `OL`, `DE`, `LB`, `CB`
  - `class_year` (string): e.g. `Sr.`, `Jr.`, `So.`, `Fr.`
  - `min_weight` (int): Minimum weight in lbs (e.g. `250`)
  - `min_height_inches` (int): Minimum height in inches (e.g. `74` for 6'2")
  - `school_name` (string): Filter to a specific school
  - `limit` (int, default: 50)

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/rosters/search?position=DE&min_weight=220&limit=5"
```

---

### 6. Team-Specific Roster Lookup
`GET /api/team/{team_name}/roster`

Instant roster lookup for any school in Class 6A.

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/team/Flagler%20Palm%20Coast/roster"
```

---

### 7. Team Schedule & Score Breakdown
`GET /api/team/{team_name}/schedule`

Returns all completed and scheduled games with scores, margins, and opponents.

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/team/Flagler%20Palm%20Coast/schedule"
```

---

### 8. Play-by-Play CSV Upload (Hudl Ingestion)
`POST /api/play-by-play/upload`

Uploads an exported Hudl CSV file into the database.

- **Request Format**: `multipart/form-data`
- **Fields**:
  - `file`: The `.csv` file (required)
  - `team`: Team name (string, default: `"Flagler Palm Coast"`)
  - `opponent`: Opponent name (string, optional)
  - `game_id`: Identifier tag (string, optional)

**Example cURL Upload**:
```bash
curl -X POST "http://127.0.0.1:8000/api/play-by-play/upload" \
  -F "file=@/path/to/hudl_export.csv" \
  -F "team=Flagler Palm Coast" \
  -F "opponent=Matanzas"
```

**Alternative CLI Ingestion Tool**:
```bash
python3 upload_hudl.py /path/to/hudl_export.csv --team "Flagler Palm Coast" --opponent "Matanzas"
```

---

### 9. View Ingested Team Plays
`GET /api/play-by-play/{team_name}`

Returns all down-by-down plays recorded for a school.

**Example Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/play-by-play/Flagler%20Palm%20Coast"
```

---

### 10. Player Participation Tagging per Play
`POST /api/play-by-play/play/{play_code}/participation`
`GET /api/play-by-play/play/{play_code}/participation`
`POST /api/play-by-play/play/{target_code}/participation/copy-from/{source_code}`
`POST /api/play-by-play/batch-participation`
`DELETE /api/play-by-play/play/{play_code}/participation`

Tag 11-man personnel participation per play, copy lineups from previous plays across drives, and batch-assign lineups to a series of plays.

**Example Tag Participation**:
```bash
curl -X POST "http://127.0.0.1:8000/api/play-by-play/play/2026_WK1_FPC_P001/participation?passkey=flagler-palm-coast-1974" \
  -H "Content-Type: application/json" \
  -d '{
    "team": "Flagler Palm Coast",
    "players": [
      {"jersey_number": "6", "player_name": "Alex Roberts", "position": "QB"},
      {"jersey_number": "2", "player_name": "Troy Reddin", "position": "RB"},
      {"jersey_number": "8", "player_name": "Stephen Bisulca", "position": "TE"}
    ]
  }'
```

---

### 11. Computed Snap Counts & Share Percentages
`GET /api/snap-counts/{team_name}`
`GET /api/snap-counts/{team_name}/player/{player_name}/plays`

Computes official snap volume, total snap percentage (% of team plays), phase share percentages (Offense %, Defense %, Special Teams %), and run vs pass participation splits.

- **Query Parameters**:
  - `game_id` (string, optional): Filter by specific game ID or `"all"`
  - `include_zero_snaps` (bool, default: `false`): Include all roster athletes with 0 snaps
  - `position` (string, optional): Filter by position (e.g. `QB`, `RB`, `WR`, `OL`, `DL`, `LB`, `DB`, `K`)

**Example Snap Counts Request**:
```bash
curl -X GET "http://127.0.0.1:8000/api/snap-counts/Flagler%20Palm%20Coast?game_id=2026_WK1_FPC_MAT&passkey=flagler-palm-coast-1974"
```

---

### 12. Export Snap Counts Spreadsheet
`GET /api/snap-counts/{team_name}/export`

Downloads a coaching-ready CSV spreadsheet containing jersey numbers, player names, positions, total snaps, snap percentages, offense/defense/ST splits, and run/pass participation.

---

## Standalone Data Pipeline Scripts

You can refresh or rerun any component of the data pipeline via terminal:

| Script | Command | Purpose |
| :--- | :--- | :--- |
| **Statewide Pipeline** | `python3 pull_6a_statewide.py` | Scrapes all 81 teams, records, and primary leaderboards into SQLite |
| **Ratings & Raw Scores** | `python3 pull_raw_scores_and_ratings.py` | Scrapes 425 raw game scores and official MaxPreps ratings/SOS |
| **Database Enrichment** | `python3 enrich_database.py` | Scrapes all 17 leaderboards and all 5,000+ player rosters |
| **Hudl CSV Ingester** | `python3 upload_hudl.py <file.csv>` | Ingests play-by-play CSV with game and play indices |

---

## Database Architecture (`florida_6a.db`)

SQLite database with indices for sub-millisecond API responses:

- `teams`: 81 Class 6A high schools with overall records, division records, PF/PA, points per game, MaxPreps rating, SOS, and movement.
- `game_scores`: 425 regular season games with home/away teams, scores, raw margin, and capped margin at 21 points.
- `player_leaderboards`: 1,413 ranked players across 17 statistical categories.
- `rosters`: 5,024 varsity players with jersey number, position, height, weight, class year, and athlete URL.
- `play_by_play`: Ingested down-and-distance snaps with raw row JSON.
- `play_participation`: Individual player participation logged for each down/snap, linking `play_id` to player name, jersey number, position, and team.
- `v_6a_power_rankings`: View ranking all 81 teams by win % and point differential.
- `v_team_matchup_overview`: View formatted for head-to-head team scouting comparisons.

