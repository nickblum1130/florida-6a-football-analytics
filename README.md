# Florida Class 6A High School Football Analytics Platform & Scouting Engine

An executive analytics platform, interactive scouting dashboard, and private API service for football scouting, game simulation, and team evaluation across Florida Class 6A.

---

## Quick-Start Guide for Coaches and Athletic Staff (No Coding Required)

This software is packaged so coaches, athletic directors, and team staff can run it immediately on any Mac or Windows computer without installing Python or running command-line code.

### Option 1: Standalone Desktop Application (Recommended)

1. Go to the project's **Releases** page on GitHub.
2. Download the pre-built zip for your computer:
   - **Mac Users**: Download `Florida6A-macOS.zip`.
   - **Windows Users**: Download `Florida6A-Windows.zip`.
3. Unzip the downloaded file:
   - **On Mac**: Double-click `Florida6A-macOS.zip` to unpack `Florida6A.app`.
   - **On Windows**: Double-click `Florida6A-Windows.zip` to extract the `Florida6A` folder, then open `Florida6A.exe`.

#### Important Note for Mac Users (Opening for the First Time):
Because this is a private team application and not downloaded from the Apple Mac App Store, macOS Gatekeeper may show a notice: *"Florida6A cannot be opened because Apple cannot check it for malicious software"*.
- **To Open in 2 Seconds**:
  1. In Finder, **Right-click** (or **Control-click**) on `Florida6A.app`.
  2. Select **Open** from the menu.
  3. Click **Open** on the confirmation dialog.
  4. The application opens immediately and will launch with a regular double-click in the future.

---

### Option 2: 1-Click Launchers (If Downloading the Repository ZIP)

If you downloaded the code as a ZIP file from the green **Code -> Download ZIP** button on GitHub:
1. Unzip the folder onto your Desktop or Documents folder.
2. Double-click the launcher script for your system:
   - **On Mac**: Double-click `Launch-App.command`.
   - **On Windows**: Double-click `Launch-App.bat`.
3. The script automatically verifies your setup and opens the interactive dashboard in your default browser.

---

## How to Use the Analytics & Scouting Dashboard

The dashboard is structured into dedicated operational workspaces:

### 1. Power Rankings & Statewide Standings
- Track all 81 Florida Class 6A varsity programs.
- View official MaxPreps Freeman Computer Ratings, Strength of Schedule (SOS), Points For/Against, scoring averages (PPG and PAPG), and win streaks.
- Click any school name to jump directly to their program profile, roster, and schedule.
- Click **Predict** on any row to load that program directly into the Matchup Simulator.

### 2. Calibrated Matchup Predictor & Probability Engine
The Matchup Predictor uses a verified, deterministic rating model based on power rating differentials, strength of schedule quality calibration, venue home field advantage, logistic win probabilities, and spread-coupled score projections:
- **Host / Venue Selector**:
  - **Team A Host (+2.5 pts)**: Accounts for high school home field advantage (travel fatigue, crowd noise, field familiarity).
  - **Team B Host (+2.5 pts)**: Flips the home field advantage to Team B (-2.5 to Team A).
  - **Neutral Field (0.0 pts)**: Simulates a neutral site or state championship venue.
- **Strength of Schedule Calibration**:
  - `SOS_adj = clamp(0.15 * (SOS_A - SOS_B), -3.0, +3.0)` dampens extreme schedule imbalances while rewarding programs tested against elite competition.
- **Net Implied Point Spread (S)**:
  - `Net Spread (S) = (Rating_A - Rating_B) + HFA + SOS_adj`.
- **Win Probability Power Curve**:
  - `P(Win_A) = 1.0 / (1.0 + 10.0 ** (-S / 13.5)) * 100%`, where the 13.5 divisor reflects the empirical standard deviation of point margins in Florida high school football.
- **Spread-Coupled Projected Final Score**:
  - Combined scoring pace: `Expected_Total = clamp(0.6 * Combined_Scoring + 0.4 * 46.0, 28, 72)`.
  - Derived scores: `Score_A = round((Total + S) / 2)`, `Score_B = round((Total - S) / 2)`.
  - Mathematically guarantees `Score_A - Score_B == round(S)` across all 9,720 statewide permutations (zero inverted winners or spread-score contradictions).
- **All-Time Series History**: Automatically pulls all head-to-head matchups between the two programs across seasons (2019 through 2026), including final scores, dates, and series records (e.g. Flagler Palm Coast vs Matanzas: 6-0 all-time).
- **Common Opponents**: Displays shared opponents both teams have faced, with dates, game margins, and outcomes.
- **Interactive Documentation**: Accessible in the dashboard via the expandable **View Mathematical Model & Probability Methodology** accordion, or programmatically via `GET /api/model/methodology`.

### 3. Opponent & Self-Scouting Tendencies Engine
Analyze down-and-distance tendencies, run-to-pass splits, and field zone behavior using ingested Hudl play-by-play film:
- **Opponent Scout vs Self-Scout**:
  - **Opponent Scout**: Evaluates upcoming opponents.
  - **Self-Scout**: Evaluates Flagler Palm Coast.
- **Offense vs Defense Phase Toggle**:
  - **Offense Snaps**: When scouting an opponent, evaluates the opponent's play-calling with the ball. When self-scouting, evaluates FPC offensive execution.
  - **Defense Snaps**: Automatically inverts film so coaches can evaluate how an opponent defends against the offense, or evaluate FPC defensive stops.
  - **All Snaps**: Evaluates all film combined.
- **Export Coaching Report (HTML / Printable PDF)**:
  - Click **Export Coaching Report (HTML)** to download a self-contained, standalone HTML report.
  - Includes KPI cards, down tendencies, distance tendencies, field zone tendencies, and full snap logs.
  - Formatted with print styles so coaches can press **Print / Save PDF** to generate clean physical scouting sheets for team meetings.

### 4. Film Upload & 2026 Schedule Queue
- **Flagler Palm Coast 2026 Season Schedule**: Displays the complete 10-game schedule (including Creekside, Atlantic Coast, and Orange Park) with scores, home/away designation, and ingested snap counts.
- **1-Click Upload Trigger**: Click **Upload Film** on any upcoming opponent to automatically pre-fill the team, opponent name, and game ID.
- **CSV Ingestion**: Drag and drop any Hudl CSV export. The system automatically creates clean game and play indices (`GAME_FPC_VS_CREEKSIDE_P001`, etc.) without losing defensive snaps.
- **Text Inputs**: Autocorrect and spellcheck are disabled on all search and play-by-play fields.

### 5. Program Explorer & Rosters
- Browse full rosters for all Class 6A programs (over 5,000 athletes in the database).
- Filter by position (QB, RB, WR, TE, OL, DL, LB, DB, K/P).
- View heights, weights, jersey numbers, and graduation classes.

### 6. Statewide Stat Leaderboards
- Search statewide leaders across 17 MaxPreps categories (Passing, Rushing, Receiving, Tackles, Sacks, Interceptions, Field Goals, Punts, and Returns).

### 7. Database Management
- Check the record counts in the local SQLite database.
- Trigger single-category or statewide refreshes to sync the database with live updates.

---

## Passkey Authentication

All private analytics endpoints and data modifications require passkey authentication:

### Team Passkey
```text
flagler-palm-coast-1974
```

- When using the Dashboard, enter the passkey in the **Passkey** box in the top-right header and click **Save**.
- To change the passkey, edit the `API_PASSKEY` line in the `.env` file and restart the application.

---

## Developer and IT Setup Guide

For technical staff, software engineers, or IT administrators who want to run the project from source or deploy to servers.

### System Requirements
- Python 3.9, 3.10, 3.11, or 3.12
- SQLite 3 (included with Python)
- macOS, Linux, or Windows

### 1. Clone Repository & Setup Virtual Environment
```bash
git clone https://github.com/JakeBlumengarten/florida-6a-football-analytics.git
cd florida-6a-football-analytics

# Create virtual environment
python3 -m venv .venv

# Activate virtual environment
# macOS / Linux:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Run Automated Unit Tests
```bash
python3 tests/test_api.py
```
All 13 unit tests should pass, verifying API routes, passkey authentication, matchup spread calibration, schedule endpoints, and film indexing.

### 4. Launch the Local Development Server
```bash
python3 -m uvicorn app:app --port 8000 --reload
```
Open **http://localhost:8000/dashboard** in any web browser.

### 5. Sharing Over Team Wi-Fi / Facility Local Network
To allow coaching staff on the same Wi-Fi network to access the platform from their laptops or iPads:
```bash
python3 -m uvicorn app:app --host 0.0.0.0 --port 8000
```
Coaches navigate to `http://<HOST_IP_ADDRESS>:8000/dashboard` in their browser and authenticate with the team passkey.

---

## Standalone App Compilation

To recompile the standalone desktop application from source:
```bash
python3 build_app.py
```
This generates:
- `dist/Florida6A.app` (macOS Application bundle)
- `dist/Florida6A-macOS.zip` (macOS distributable archive)
- `dist/Florida6A-Windows.zip` (Windows executable archive when run on Windows)

---

## Summary of Core API Endpoints

All endpoints require passkey authentication via `?passkey=flagler-palm-coast-1974` query parameter or `X-API-Key: flagler-palm-coast-1974` header.

| Endpoint | Method | Purpose |
|---|---|---|
| `/dashboard` | `GET` | Interactive scouting dashboard web interface |
| `/api/rankings` | `GET` | Statewide power rankings, ratings, SOS, and team logos |
| `/api/matchup/{team1}/{team2}` | `GET` | Deterministic game prediction with venue HFA and series history |
| `/api/scouting/report/{team}` | `GET` | Situational tendencies (down, distance, zone) with phase filtering |
| `/api/scouting/teams` | `GET` | List of all programs with ingested film and scheduled opponents |
| `/api/team/{team}/schedule` | `GET` | Program schedule, past scores, and upcoming opponent queue |
| `/api/team/{team}/roster` | `GET` | Varsity athlete roster for any Class 6A school |
| `/api/stats/leaders` | `GET` | Leaders across 17 statistical categories |
| `/api/play-by-play/upload` | `POST` | Hudl play-by-play CSV ingestion and auto-indexing |
| `/api/data/status` | `GET` | Database record counts and synchronization status |

---

## License & Support

Developed for Florida Class 6A high school football programs. Maintained for Flagler Palm Coast coaching staff and authorized analysts.
