# Florida Class 6A High School Football Analytics Platform & API

An analytics engine, scraper pipeline, and FastAPI service for scouting, evaluating, and comparing high school football teams across **Florida Class 6A**.

![Python Version](https://img.shields.io/badge/python-3.9+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-3.1.0-green.svg)
![SQLite](https://img.shields.io/badge/SQLite-florida__6a.db-blue.svg)
![Security](https://img.shields.io/badge/Auth-Passkey_Protected-red.svg)

> 🏈 **Need to upload game film or Hudl play-by-play?**  
> Check out the step-by-step **[How to Upload Game Data Guide (No Coding Required)](HOW_TO_UPLOAD.md)**.  
> Technical API specifications and JSON schemas are in **[API_DOCUMENTATION.md](API_DOCUMENTATION.md)**.

---

## Table of Contents
1. [Overview & Database Stats](#overview--database-stats)
2. [Project File Structure](#project-file-structure)
3. [Authentication & Passkey Security](#authentication--passkey-security)
4. [Step-by-Step: How to Start Up the Host](#step-by-step-how-to-start-up-the-host)
5. [Complete API Endpoints Guide](#complete-api-endpoints-guide)
6. [How to Upload Hudl CSVs](#how-to-upload-hudl-csvs)
7. [Running Data Pipeline Scripts](#running-data-pipeline-scripts)
8. [Running Automated Tests](#running-automated-tests)

---

## Overview & Database Stats

The local database (`florida_6a.db`) is pre-populated with data from across Florida Class 6A:
- **81 High Schools**: Complete win/loss records, district standings, points for/against, scoring averages, and streaks.
- **MaxPreps Freeman Computer Ratings**: Official state rankings (1 to 81), computer ratings, and Strength of Schedule (SOS) metrics.
- **425 Head-to-Head Game Results**: Full regular season scores, home/away outcomes, raw point margins, and capped blowout margins (21-point cap).
- **1,413 Player Leaderboards Across All 17 Categories**: Passing, Rushing, Receiving, Scoring, Touchdowns, Total Yards, Tackles, Sacks, Interceptions, Field Goals, PATs, Punting, Kickoffs, and Returns.
- **5,024 High School Football Rosters**: Player names, jersey numbers, positions, heights, weights, and graduation classes for every 6A school.
- **Matchup Predictor**: Implied point spread and head-to-head comparison engine between any two programs.
- **Play-by-Play CSV Ingestion**: Compatible with Hudl Assist / Hudl Sideline CSV exports with success metric customization.

---

## Project File Structure

The project has been organized into modular directories:

```text
FPC/
├── app.py                      # Main FastAPI application & API endpoints
├── florida_6a.db               # SQLite database (all 81 teams, 425 games, 5K rosters)
├── upload_hudl.py              # Root convenience runner for CSV ingestion
├── requirements.txt            # Python dependencies
├── .env                        # Local secret configuration (ignored by git)
├── .env.example                # Example template for team credentials
├── .gitignore                  # Excludes .env, virtual environments, and caches
│
├── API_DOCUMENTATION.md        # Technical reference, cURL commands, and JSON schemas
├── HOW_TO_UPLOAD.md            # Simple, non-technical guide for coaches & parents
├── README.md                   # Complete system manual (this document)
│
├── scripts/                    # Scraper pipelines and data tools
│   ├── pull_6a_statewide.py    # Pulls 81 teams and primary leaderboards
│   ├── pull_raw_scores_and_ratings.py # Pulls 425 game scores and official ratings/SOS
│   ├── enrich_database.py      # Pulls all 17 leaderboards and 5,000+ rosters
│   ├── upload_hudl.py          # Core Hudl CSV ingestion logic
│   └── scrape_combine.py       # Elite combine scraper
│
├── data/                       # Data storage
│   └── raw/                    # Raw JSON and CSV data extracts from MaxPreps
│       ├── maxpreps_6a_raw.json
│       ├── maxpreps_6a_teams.csv
│       ├── maxpreps_6a_table_1.csv
│       ├── elite_football_combine_playwright_results.csv
│       └── elite_football_combine_with_grades.csv
│
└── tests/                      # Automated test suites
    ├── test_api.py             # Offline unit tests for all endpoints
    └── test_maxpreps.py        # MaxPreps connection test script
```

---

## Authentication & Passkey Security

All `/api/*` data endpoints are private and locked behind passkey authentication to prevent unauthorized data scraping.

### Current Team Passkey
```text
flagler-palm-coast-1974
```

### Where to Change the Password
Open your local [`.env`](.env) file in any text editor:
```ini
API_PASSKEY=your-new-password-here
```
*(When you restart the host, the new passkey takes effect immediately).*

### How to Authenticate
1. **In Any Web Browser (Clickable Links)**:  
   Append `?passkey=flagler-palm-coast-1974` to any URL:  
   `http://localhost:8000/api/rankings?limit=10&passkey=flagler-palm-coast-1974`
2. **In Interactive Swagger Docs (`/docs`)**:  
   Open [http://localhost:8000/docs](http://localhost:8000/docs), click the green **Authorize** 🔒 button at the top right, enter the passkey, and click Authorize.
3. **In Web Upload UI (`/upload`)**:  
   Enter the passkey into the **API Passkey 🔑** field.
4. **In cURL or Code**:  
   Pass the HTTP header: `-H "X-API-Key: flagler-palm-coast-1974"`

---

## Step-by-Step: How to Start Up the Host

### 👥 For Anyone Cloning This Repository (3 Steps to Run)

If someone else on the team clones this repository, they can start the API and browse the data immediately with **zero configuration**:

```bash
# Step 1: Clone the repository and enter the directory
git clone https://github.com/JakeBlumengarten/florida-6a-football-analytics.git
cd florida-6a-football-analytics

# Step 2: Install required libraries
pip install -r requirements.txt

# Step 3: Start the server!
python3 -m uvicorn app:app --port 8000 --reload
```

> **Why it works out of the box**:
> 1. **Database Already Included**: The local SQLite database (`florida_6a.db`) is already checked into the repository with all 81 schools, 425 game scores, 1,413 leaders, and 5,024 rosters. Collaborators **do not need to scrape anything**.
> 2. **Passkey Already Configured**: The default passkey **`flagler-palm-coast-1974`** works automatically. (They can override it anytime by creating their own `.env` file).

---

### 🐳 Optional: Running with Docker (1 Command)
If someone prefers Docker and doesn't want to install Python locally:

```bash
docker build -t fpc-analytics .
docker run -p 8000:8000 fpc-analytics
```
Then open [http://localhost:8000/docs](http://localhost:8000/docs) in any browser!

---

### ☁️ Optional: 1-Click Free Cloud Deployment (Render / Railway)
If you want to host this online 24/7 so anyone can access it from their phone or laptop anywhere in the world without running code locally:
1. Push this repository to GitHub.
2. Go to **[Render.com](https://render.com)** or **[Railway.app](https://railway.app)**.
3. Click **New Web Service** and select this GitHub repository.
4. It will automatically detect `Procfile` and deploy your API with a public URL (e.g. `https://fpc-analytics.onrender.com`).

---

### For the Project Owner (Local Host)

Follow these steps to run the server on your local machine:

#### Step 1: Open Terminal and Navigate to the Folder
```bash
cd /Users/jakeblumengarten/FPC
```

#### Step 2: Activate the Virtual Environment
```bash
source .venv/bin/activate
```

#### Step 3: Launch the API Server
```bash
python3 -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

#### Why `--host 0.0.0.0`?
- **`localhost:8000`**: Lets you access the API on your own laptop.
- **`0.0.0.0`**: Allows any other phone, tablet, or laptop on the same Wi-Fi/local network to access the upload form or API using your computer's IP address (e.g. `http://100.70.108.36:8000/upload`).

### Step 4: Open in Your Browser
Once running, open any of these pages:
- **Interactive Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Web Upload Page**: [http://localhost:8000/upload](http://localhost:8000/upload)
- **ReDoc UI**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

### How to Stop the Host
In your terminal window, press:
```text
CTRL + C
```
Or if running in the background, run: `pkill -f "uvicorn app:app"`

---

## Complete API Endpoints Guide

> **Note**: Replace `{PASSKEY}` with `flagler-palm-coast-1974` in all URLs below.

### 1. Root Catalog & System Status
- **Method**: `GET /`
- **Authentication**: None (Public)
- **Description**: Returns database statistics and route descriptions.
- **URL**: [http://localhost:8000/](http://localhost:8000/)

---

### 2. Statewide Power Rankings & SOS
- **Method**: `GET /api/rankings`
- **Parameters**: `limit` (int, default: 81)
- **Description**: Returns all 81 schools ranked by official MaxPreps Computer Rating, Strength of Schedule (SOS), record, and point differential.
- **Example URL**: [http://localhost:8000/api/rankings?limit=10&passkey=flagler-palm-coast-1974](http://localhost:8000/api/rankings?limit=10&passkey=flagler-palm-coast-1974)

```bash
curl -H "X-API-Key: flagler-palm-coast-1974" "http://localhost:8000/api/rankings?limit=5"
```

---

### 3. Head-to-Head Matchup Predictor
- **Method**: `GET /api/matchup/{team1}/{team2}`
- **Description**: Compares two teams side-by-side, predicts the point spread based on the Freeman Rating differential, and pulls head-to-head game history.
- **Example URL**: [http://localhost:8000/api/matchup/Flagler/Tocoi?passkey=flagler-palm-coast-1974](http://localhost:8000/api/matchup/Flagler/Tocoi?passkey=flagler-palm-coast-1974)

**Sample Output**:
```json
{
  "matchup": "Flagler Palm Coast vs Tocoi Creek",
  "implied_spread": "Flagler Palm Coast by ~4.2 pts",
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
    "school_name": "Tocoi Creek",
    "official_rank": 40,
    "maxpreps_rating": 46.54,
    "strength_of_schedule": 30.65,
    "record": "5-2",
    "ppg": 24.1,
    "papg": 16.0,
    "streak": "1L"
  }
}
```

---

### 4. Statewide Stat Leaders Across 17 Categories
- **Method**: `GET /api/stats/leaders`
- **Parameters**:
  - `subgroup` (optional): `Passing`, `Rushing`, `Receiving`, `Scoring`, `Touchdowns`, `Total Yards`, `Tackles`, `Sacks`, `Interceptions`, `Field Goals`, `PAT`, `Kick Scoring`, `Punts`, `Punt Returns`, `Kickoffs`, `Kickoff Returns`, `Total Returns`
  - `limit` (default: 25)
- **Example URL**: [http://localhost:8000/api/stats/leaders?subgroup=Passing&limit=5&passkey=flagler-palm-coast-1974](http://localhost:8000/api/stats/leaders?subgroup=Passing&limit=5&passkey=flagler-palm-coast-1974)

---

### 5. Statewide Rosters Scouting Search
- **Method**: `GET /api/rosters/search`
- **Parameters**: `position` (e.g. `QB`, `DE`, `OL`), `class_year` (e.g. `Sr.`, `Jr.`), `min_weight` (lbs), `min_height_inches`, `school_name`, `limit`.
- **Description**: Search through 5,024 varsity athletes across Florida Class 6A.
- **Example URL**: [http://localhost:8000/api/rosters/search?position=DE&min_weight=220&limit=5&passkey=flagler-palm-coast-1974](http://localhost:8000/api/rosters/search?position=DE&min_weight=220&limit=5&passkey=flagler-palm-coast-1974)

---

### 6. Team-Specific Roster Lookup
- **Method**: `GET /api/team/{team_name}/roster`
- **Description**: Instant roster lookup for any school.
- **Example URL**: [http://localhost:8000/api/team/Flagler%20Palm%20Coast/roster?passkey=flagler-palm-coast-1974](http://localhost:8000/api/team/Flagler%20Palm%20Coast/roster?passkey=flagler-palm-coast-1974)

---

### 7. Team Schedule & Score Breakdown
- **Method**: `GET /api/team/{team_name}/schedule`
- **Description**: Returns all completed and scheduled games with scores and margins.
- **Example URL**: [http://localhost:8000/api/team/Flagler%20Palm%20Coast/schedule?passkey=flagler-palm-coast-1974](http://localhost:8000/api/team/Flagler%20Palm%20Coast/schedule?passkey=flagler-palm-coast-1974)

---

## How to Upload Hudl CSVs

### Method 1: Web Browser UI (Easiest for Non-Technical Users)
1. Open **[http://localhost:8000/upload](http://localhost:8000/upload)**
2. Enter the passkey: `flagler-palm-coast-1974`
3. Select your CSV file and click **"Upload & Ingest Snaps"**.

### Method 2: Terminal CLI Script
```bash
python3 upload_hudl.py /path/to/game.csv --team "Flagler Palm Coast" --opponent "Matanzas"
```

### Method 3: cURL Command
```bash
curl -X POST "http://localhost:8000/api/play-by-play/upload" \
  -H "X-API-Key: flagler-palm-coast-1974" \
  -F "file=@/path/to/game.csv" \
  -F "team=Flagler Palm Coast" \
  -F "opponent=Matanzas"
```

---

## Running Data Pipeline Scripts

To refresh the database from MaxPreps at any time:

```bash
# 1. Pull all 81 teams and records
python3 scripts/pull_6a_statewide.py

# 2. Pull 425 raw scores, official ratings, and Strength of Schedule
python3 scripts/pull_raw_scores_and_ratings.py

# 3. Pull all 17 leaderboards and 5,000+ rosters
python3 scripts/enrich_database.py
```

---

## Running Automated Tests

Run the built-in offline test suite to verify that all endpoints and database connections are healthy:

```bash
python3 tests/test_api.py
```

Output:
```text
Running API Tests with Passkey: flagler-palm-coast-1974 ...
✓ Root endpoint passed
✓ Unauthorized 401 check passed
✓ Rankings endpoint passed
✓ Matchup predictor passed
✓ Roster search passed
✓ Browser upload UI passed

All tests passed successfully! ✨
```
