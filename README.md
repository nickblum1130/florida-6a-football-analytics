# Florida Class 6A High School Football Analytics Platform & API

An analytics engine, scraper pipeline, and FastAPI service for scouting, evaluating, and comparing high school football teams across **Florida Class 6A**.

![Python Version](https://img.shields.io/badge/python-3.9+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-3.0.0-green.svg)
![SQLite](https://img.shields.io/badge/SQLite-florida__6a.db-blue.svg)

> 🏈 **Need to upload game film or Hudl play-by-play?**  
> Check out the step-by-step **[How to Upload Game Data Guide (No Coding Required)](HOW_TO_UPLOAD.md)**.

---

## Overview

This repository provides an automated data extraction and analytics platform for Florida Class 6A high school football:
- **81 High Schools**: Complete win/loss records, district records, point differentials, and scoring averages.
- **MaxPreps Freeman Computer Ratings**: Official state rankings, computer ratings, and Strength of Schedule (SOS) metrics.
- **425 Head-to-Head Game Results**: Raw game scores, margins of victory, and capped blowout margins (21-point cap).
- **1,413 Player Leaderboards Across 17 Categories**: Passing, Rushing, Receiving, Scoring, Touchdowns, Total Yards, Tackles, Sacks, Interceptions, Field Goals, PATs, Punting, and Returns.
- **5,024 High School Football Rosters**: Player names, jersey numbers, positions, heights, weights, and graduation classes for every 6A school.
- **Matchup Predictor**: Implied point spread and head-to-head comparison engine between any two programs.
- **Play-by-Play CSV Ingestion**: Compatible with Hudl Assist / Hudl Sideline CSV exports with success metric customization.

---

## Quickstart

### 1. Installation
```bash
git clone https://github.com/JakeBlumengarten/florida-6a-football-analytics.git
cd florida-6a-football-analytics

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Launch the API Server
```bash
uvicorn app:app --reload --port 8000
```
- **Interactive Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc Interactive Docs**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## Documentation

Full interactive documentation, cURL requests, response schemas, and ingestion guides are available in:
**[API_DOCUMENTATION.md](API_DOCUMENTATION.md)**

---

## Data Pipeline CLI Scripts

- `pull_6a_statewide.py`: Re-scrapes all 81 teams, records, and primary stat leaderboards.
- `pull_raw_scores_and_ratings.py`: Re-scrapes 425 raw scores and official MaxPreps ratings.
- `enrich_database.py`: Re-scrapes all 17 leaderboards and all 5,000+ player rosters.
- `upload_hudl.py`: CLI script to ingest Hudl play-by-play CSVs into `florida_6a.db`.
