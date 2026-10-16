#!/usr/bin/env python3
"""Convenience root runner for scripts/upload_hudl.py"""
import sys
from scripts.upload_hudl import main, ingest_csv

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Upload Hudl play-by-play CSV to SQLite.")
    parser.add_argument("csv_path", help="Path to the Hudl CSV file")
    parser.add_argument("--team", default="Flagler Palm Coast", help="Team name (default: Flagler Palm Coast)")
    parser.add_argument("--opponent", default=None, help="Opponent team name")
    parser.add_argument("--game-id", default=None, help="Optional Game ID tag")
    args = parser.parse_args()

    ingest_csv(args.csv_path, args.team, args.opponent, args.game_id)
