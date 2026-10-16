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
4. [Step-by-Step Setup: For Anyone Cloning from GitHub](#step-by-step-setup-for-anyone-cloning-from-github)
5. [Starting the Host & Local Network Sharing](#starting-the-host--local-network-sharing)
6. [Free 1-Click Cloud Deployment (Render / Railway)](#free-1-click-cloud-deployment-render--railway)
7. [Running with Docker](#running-with-docker)
8. [Complete API Endpoints Guide](#complete-api-endpoints-guide)
9. [How to Upload Hudl CSVs](#how-to-upload-hudl-csvs)
10. [Updating the Database (Running Scrapers)](#updating-the-database-running-scrapers)
11. [Troubleshooting Common Issues](#troubleshooting-common-issues)

---

## Overview & Database Stats

The local database (`florida_6a.db`) is already pre-populated with complete, production-grade data from across Florida Class 6A:
- **81 High Schools**: Complete win/loss records, district standings, points for/against, scoring averages, and streaks.
- **MaxPreps Freeman Computer Ratings**: Official state rankings (1 to 81), computer ratings, and Strength of Schedule (SOS) metrics.
- **425 Head-to-Head Game Results**: Full regular season scores, home/away outcomes, raw point margins, and capped blowout margins (21-point cap).
- **1,413 Player Leaderboards Across All 17 Categories**: Passing, Rushing, Receiving, Scoring, Touchdowns, Total Yards, Tackles, Sacks, Interceptions, Field Goals, PATs, Punting, Kickoffs, and Returns.
- **5,024 High School Football Rosters**: Player names, jersey numbers, positions, heights, weights, and graduation classes for every 6A school.
- **Matchup Predictor**: Implied point spread and head-to-head comparison engine between any two programs.
- **Play-by-Play Ingestion Engine**: Compatible with Hudl Assist / Hudl Sideline CSV exports with success metric customization.

---

## Project File Structure

```text
florida-6a-football-analytics/
├── app.py                         # FastAPI server with passkey authentication
├── florida_6a.db                  # Pre-populated SQLite database (81 teams, 425 games, 5K rosters)
├── upload_hudl.py                 # Convenience CLI runner for Hudl play-by-play
├── requirements.txt               # Python dependencies
├── Procfile                       # 1-click cloud deployment file (Render, Railway, Heroku)
├── Dockerfile                     # Container definition for 1-command Docker execution
├── .env.example                   # Template for private credentials
├── .gitignore                     # Excludes .env, virtual environments, and caches
│
├── README.md                      # Complete system manual (this document)
├── HOW_TO_UPLOAD.md               # Visual upload guide for coaches & non-technical staff
├── API_DOCUMENTATION.md           # Full technical specifications & JSON schemas
│
├── scripts/                       # Scraper pipelines and data tools
│   ├── pull_6a_statewide.py       # Scrapes all 81 schools and primary leaderboards
│   ├── pull_raw_scores_and_ratings.py # Scrapes 425 game scores and official ratings/SOS
│   ├── enrich_database.py         # Scrapes all 17 leaderboards and 5,024 rosters
│   ├── upload_hudl.py             # Core Hudl CSV ingestion logic
│   └── scrape_combine.py          # Elite combine data scraper
│
├── data/raw/                      # Raw JSON and CSV data extracts from MaxPreps
│   ├── maxpreps_6a_raw.json
│   ├── maxpreps_6a_teams.csv
│   └── maxpreps_6a_table_1.csv
│
└── tests/                         # Automated test suite
    ├── test_api.py                # Offline unit test suite (All 6 tests passing)
    └── test_maxpreps.py           # Connection diagnostic script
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

## Step-by-Step Setup: For Anyone Cloning from GitHub

If you or a collaborator are downloading this repository onto a fresh computer (Mac, Windows, or Linux), follow these exact steps:

### Prerequisites
- **Git**: Installed by default on Mac/Linux. ([Download Git for Windows](https://git-scm.com))
- **Python 3.9+**: ([Download Python](https://www.python.org/downloads/)) — make sure to check *"Add Python to PATH"* during Windows installation.

---

### Step 1: Clone the Repository
Open your terminal (macOS Terminal, Linux Shell, or Windows PowerShell) and run:

```bash
git clone https://github.com/JakeBlumengarten/florida-6a-football-analytics.git
cd florida-6a-football-analytics
```

---

### Step 2: Create and Activate a Virtual Environment
A virtual environment keeps your project dependencies isolated.

- **On macOS / Linux**:
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

- **On Windows (PowerShell)**:
  ```powershell
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  ```
  *(If Windows restricts scripts, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` first)*.

- **On Windows (Command Prompt)**:
  ```cmd
  python -m venv .venv
  .venv\Scripts\activate.bat
  ```

---

### Step 3: Install Required Dependencies
Run:
```bash
pip install -r requirements.txt
```

---

### Step 4: Verify Your Installation (Run the Test Suite)
Run the offline unit tests to confirm the database and API are healthy:

```bash
python3 tests/test_api.py
```
*(On Windows, use `python tests/test_api.py`)*.

You should see:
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

---

## Starting the Host & Local Network Sharing

### Option A: Standard Local Startup (Single Machine)
Run:
```bash
python3 -m uvicorn app:app --port 8000 --reload
```
Once started, open your web browser to:
- **Interactive Documentation**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Web Upload Form**: [http://localhost:8000/upload](http://localhost:8000/upload)

---

### Option B: Share on Team Wi-Fi / Local Network
If you want other coaches, analysts, or teammates in the same room/facility to access the upload form or API from their own laptops or phones:

```bash
python3 -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

#### How Others Connect:
1. Find your computer's local IP address:
   - **Mac**: Run `ipconfig getifaddr en0` in terminal (e.g., `100.70.108.36` or `192.168.1.15`).
   - **Windows**: Run `ipconfig` in Command Prompt and look for `IPv4 Address`.
2. Give your teammates the link:
   ```text
   http://YOUR_LOCAL_IP:8000/upload
   ```
   *(Example: `http://100.70.108.36:8000/upload`)*.
3. They enter the passkey `flagler-palm-coast-1974` and can upload files directly into your database!

---

### How to Stop the Host
To shut down the server, go to your terminal window and press:
```text
CTRL + C
```

---

## Free 1-Click Cloud Deployment (Render / Railway)

If you don't want anyone to run terminal commands or keep a laptop open, you can deploy this API to the cloud in **2 minutes for free** so it runs 24/7 on a public web link (e.g. `https://fpc-analytics.onrender.com`):

### Deploying to Render.com (Recommended - Free Tier):
1. Sign up for a free account at **[Render.com](https://render.com)**.
2. Click **New +** at the top right and select **Web Service**.
3. Connect your GitHub account and select this repository: `JakeBlumengarten/florida-6a-football-analytics`.
4. Render will auto-detect settings:
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Click **Create Web Service**.
6. Render builds the app in ~60 seconds and gives you a free HTTPS web URL! Anyone can now open `https://your-app.onrender.com/upload` from anywhere in the world.

---

## Running with Docker

If you or a collaborator have Docker installed, you can build and run the entire platform with zero Python installation required:

```bash
# 1. Build the Docker container
docker build -t fpc-analytics .

# 2. Run the container
docker run -p 8000:8000 fpc-analytics
```

Then open [http://localhost:8000/docs](http://localhost:8000/docs) in your browser.

---

## Complete API Endpoints Guide

> **Authentication**: All endpoints below require the passkey `flagler-palm-coast-1974`.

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

## Updating the Database (Running Scrapers)

Whenever Friday night games finish and you want to pull the latest statewide scores, ratings, and stats:

```bash
# 1. Update 81 teams, records, and primary leaderboards
python3 scripts/pull_6a_statewide.py

# 2. Update 425 raw scores, official ratings, and Strength of Schedule
python3 scripts/pull_raw_scores_and_ratings.py

# 3. Update all 17 leaderboards and 5,000+ player rosters
python3 scripts/enrich_database.py
```

---

## Troubleshooting Common Issues

### Issue 1: "Address already in use" (Port 8000 is busy)
If you get an error saying port 8000 is already occupied:
- **On Mac/Linux**: Run `lsof -ti :8000 | xargs kill -9`
- Or simply run the app on a different port: `python3 -m uvicorn app:app --port 8080 --reload`

### Issue 2: "Access Denied: Invalid or missing API passkey"
Make sure you include `?passkey=flagler-palm-coast-1974` in the URL, or click the **Authorize** button in Swagger UI (`/docs`) and enter the passkey.

### Issue 3: "Command 'python3' not found" (Windows Users)
On Windows, Python is often installed as `python` rather than `python3`. Use `python` instead:
```cmd
python -m uvicorn app:app --port 8000 --reload
```
