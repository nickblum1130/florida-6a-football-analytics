# How to Upload Game Play-by-Play Data (No Technical Experience Needed)

This guide is designed for coaches, video coordinators, team staff, and analysts to upload Hudl play-by-play game film into the analytics platform.

---

## Step-by-Step Instructions

### Step 1: Open the Dashboard or Upload Page
Open Google Chrome, Safari, or Microsoft Edge and navigate to:
- **Interactive Dashboard**: [http://localhost:8000/dashboard](http://localhost:8000/dashboard) (Click the **Film & Play-by-Play** tab)
- **Direct Upload Page**: [http://localhost:8000/upload](http://localhost:8000/upload)

---

### Step 2: Enter the Team Passkey
To protect private scouting data, enter the team passkey:
```text
flagler-palm-coast-1974
```
Your browser will remember this passkey automatically for future sessions.

---

### Step 3: Choose an Upcoming Game from the Schedule or Enter Details Manually
- **Using the 2026 Schedule Queue (Easiest)**:
  1. In the **Film & Play-by-Play** tab, look at the **Flagler Palm Coast 2026 Season Schedule & Upcoming Opponent Queue** table at the top.
  2. Find the game you want to ingest film for (e.g. Creekside, Atlantic Coast, Orange Park).
  3. Click **Upload Film**.
  4. The form below is automatically pre-filled with the team name, opponent name, and formatted Game ID!
- **Manual Ingestion**:
  1. **Team Name**: Defaults to `Flagler Palm Coast`.
  2. **Opponent Name** (Optional): Enter opponent (e.g. `Matanzas`, `Tocoi Creek`, `Creekside`).
  3. **Game ID** (Optional): Enter a custom tag or leave blank for automatic generation.

---

### Step 4: Select CSV File & Ingest
1. Click **Choose File** (or **Browse**) and select your Hudl `.csv` file.
2. Click **Ingest Snaps Into Database**.
3. In 1 to 2 seconds, the system processes and indexes every play.
4. Both offensive snaps (`ODK = O`) and defensive snaps (`ODK = D`) are preserved and indexed with unique play codes (e.g. `GAME_FPC_VS_CREEKSIDE_P001`).
5. A green confirmation banner displays the total plays uploaded and indexed Game ID.

---

## How to Export the CSV from Hudl

If exporting directly from Hudl:
1. Log into [Hudl.com](https://www.hudl.com).
2. Go to **Video** and select the game you want to export.
3. In the breakdown data grid, click the **Export** button (or three dots menu) in the upper-right corner of the breakdown table.
4. Select **Export to CSV**.
5. Upload that file into the platform using the steps above.

---

## Column Recognition

The ingestion engine automatically recognizes all standard variations of Hudl column names:
- **ODK / Phase**: `ODK`, `Effective_ODK`, `O/D/K`, `Phase`, `Off/Def`
- **Down**: `DN`, `Down`, `DOWN`
- **Distance**: `DIST`, `Distance`, `Yards to Go`, `TG`
- **Yards Gained**: `GN/LS`, `Gain`, `GAIN`, `Yards`, `Yards Gained`
- **Play Type**: `Play_type_LC`, `Play Type`, `Type`, `Run/Pass`
- **Quarter**: `QTR`, `Quarter`
- **Yard Line**: `YARD LN`, `Yardline`, `Yard_Line`, `YD LN`
- **Play Number**: `PLAY #`, `Play Number`, `Clip #`, `Snap #`
- **Game / Opponent**: Automatically detects multi-game CSVs and indexes plays per game.
