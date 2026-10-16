import asyncio
import re
import ssl
import urllib.parse as up
import urllib.request
from playwright.async_api import async_playwright
import pandas as pd
import numpy as np
import nest_asyncio


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        print("Navigating to results page...")
        await page.goto("https://elitefootballcombine.com/results", timeout=60000)
        await page.wait_for_load_state("networkidle")

        links = await page.eval_on_selector_all(
            "a",
            "elements => elements.map(e => ({text: e.innerText.trim(), href: e.href}))",
        )

        event_links = [
            l
            for l in links
            if l["href"]
            and ("elitefootballcombine.com" in l["href"])
            and (
                "result" in l["href"]
                or "slmfca" in l["href"]
                or "top" in l["href"]
                or any(char.isdigit() for char in l["text"])
            )
        ]

        print(f"Found {len(event_links)} event links.")

        all_data = []
        ssl_context = ssl._create_unverified_context()

        for event in event_links:
            print(f"Scraping: {event['text']} ({event['href']})")
            try:
                await page.goto(event["href"], timeout=30000)
                await page.wait_for_load_state("networkidle")

                iframes = await page.eval_on_selector_all(
                    "iframe", "frames => frames.map(f => f.src)"
                )
                for src in iframes:
                    print(f"  -> Found embedded iframe / sheet source: {src}")

                    if "docs.google.com/spreadsheets" in src:
                        csv_export_url = (
                            src.replace("/pubhtml", "/pub?output=csv").split("?")[0]
                            + "?output=csv"
                        )

                        print(f"  -> Downloading sheet CSV from: {csv_export_url}")
                        try:
                            with urllib.request.urlopen(
                                csv_export_url, context=ssl_context
                            ) as response:
                                df_sheet = pd.read_csv(response)
                                df_sheet["Event"] = event["text"]
                                df_sheet["Source_URL"] = event["href"]
                                all_data.append(df_sheet)
                                print("     Successfully downloaded sheet rows!")
                        except Exception as err:
                            print(f"  -> Error reading sheet: {err}")
            except Exception as e:
                print(f"  -> Error navigating to {event['href']}: {e}")

        await browser.close()

        if not all_data:
            print("\nNo data collected.")
            return

        # Concatenate raw sheets
        raw_df = pd.concat(all_data, ignore_index=True)
        raw_df.to_csv("elite_football_combine_playwright_results.csv", index=False)
        print(
            f"\nSaved raw results ({len(raw_df)} rows). Starting robust extraction"
            " & feature engineering..."
        )

        # --- PARSING & FEATURE ENGINEERING HELPERS ---
        cleaned_rows = []

        def get_col(row, possible_names):
            for name in possible_names:
                if name in row and pd.notna(row[name]):
                    val = row[name]
                    if str(val).strip().lower() not in ["nan", "none", "", "nat"]:
                        return val
            return np.nan

        def convert_broad_jump(val):
            if pd.isna(val):
                return np.nan
            val_str = str(val).strip()
            try:
                if "'" in val_str:
                    parts = val_str.replace('"', "").split("'")
                    feet = float(parts[0]) if parts[0] else 0.0
                    inches = float(parts[1]) if len(parts) > 1 and parts[1] else 0.0
                    return (feet * 12) + inches
                else:
                    return float(val_str)
            except:
                return np.nan

        def extract_state(school_str):
            if pd.isna(school_str):
                return np.nan
            match = re.search(r"\b([A-Z]{2})\s*\)", str(school_str))
            return match.group(1) if match else np.nan

        def categorize_position(pos):
            if pd.isna(pos):
                return "UNKNOWN"
            p = str(pos).upper().strip()
            if p in ["QB", "QUARTERBACK"]:
                return "QB"
            elif p in ["RB", "FB", "RUNNING BACK", "HALFBACK"]:
                return "RB"
            elif p in ["WR", "TE", "WIDE RECEIVER", "TIGHT END", "ATH"]:
                return "WR/TE/ATH"
            elif p in ["OL", "OT", "OG", "C", "OFFENSIVE LINEMAN", "TACKLE", "GUARD"]:
                return "OL"
            elif p in ["DL", "DE", "DT", "DEFENSIVE LINEMAN", "EDGE"]:
                return "DL"
            elif p in ["LB", "LINEBACKER", "ILB", "OLB"]:
                return "LB"
            elif p in [
                "DB",
                "CB",
                "S",
                "FS",
                "SS",
                "DEFENSIVE BACK",
                "CORNERBACK",
                "SAFETY",
            ]:
                return "DB"
            elif p in ["K", "P", "KICKER", "PUNTER", "LS"]:
                return "K/P/LS"
            else:
                return "OTHER"

        def parse_year(text):
            if pd.isna(text):
                return np.nan
            match = re.search(r"(20\d{2}|201\d|200\d)", str(text))
            return int(match.group(1)) if match else np.nan

        def compute_grade_level(event_yr, grad_yr):
            if pd.isna(event_yr) or pd.isna(grad_yr):
                return np.nan
            diff = int(grad_yr) - int(event_yr)
            if diff == 1:
                return "Senior"
            elif diff == 2:
                return "Junior"
            elif diff == 3:
                return "Sophomore"
            elif diff == 4:
                return "Freshman"
            elif diff > 4:
                return "Middle School / Youth"
            else:
                return "Post-Grad / Alumni"

        for idx, row in raw_df.iterrows():
            event = row.get("Event")
            source = row.get("Source_URL")

            fname = get_col(row, ["First Name", "FIRST ", "FIRST", "First"])
            lname = get_col(row, ["Last Name", "LAST ", "LAST", "Last"])

            if pd.isna(fname) and pd.isna(lname):
                continue

            school = get_col(row, ["High School", "SCHOOL", "School"])
            pos = get_col(row, ["POS", "Pos", "POSITION:", "Position:"])
            class_year_raw = get_col(row, ["Class of", "CLASS", "Class of:", "Class"])

            height = get_col(
                row,
                [
                    "Height",
                    "HEIGHT",
                    "HEIGHT (in)",
                    "Height.1",
                    "Height ",
                    "Height Inches",
                ],
            )
            weight = get_col(row, ["Weight", "WEIGHT", "Bench Weight", "Bench Wt. "])
            forty = get_col(
                row,
                [
                    "40 Yard",
                    "40 Laser",
                    "40",
                    "40 Laser ",
                    "40 Yard Dash",
                    "40 Laser.1",
                    "40 LASER PRORATED",
                ],
            )
            pro_agility = get_col(
                row,
                ["Pro-Agility", "Pro A ", "PRO A", "Pro-A", "L-Cone ", "L Cone "],
            )
            broad = get_col(row, ["Broad J", "BROAD J", "Broad Jump"])
            vert = get_col(
                row,
                ["Vert", "Vertical J", "VERTICAL J", "Vertical", "Vert Leap"],
            )
            power_ball = get_col(row, ["PowerBall", "Power Ball", "Power Ball Toss "])
            bench_reps = get_col(row, ["Bench Reps", "Bench "])
            vert_reach = get_col(row, ["Vert Reach", "Vertical Reach"])

            # Extract years
            event_yr = parse_year(event)
            if pd.isna(event_yr):
                event_yr = parse_year(source)
            grad_yr = parse_year(class_year_raw)

            cleaned_rows.append(
                {
                    "Event": event,
                    "First Name": str(fname).strip() if pd.notna(fname) else np.nan,
                    "Last Name": str(lname).strip() if pd.notna(lname) else np.nan,
                    "Class": str(class_year_raw).strip()
                    if pd.notna(class_year_raw)
                    else np.nan,
                    "Event Year": event_yr,
                    "Graduation Year": grad_yr,
                    "Grade Level": compute_grade_level(event_yr, grad_yr),
                    "High School": str(school).strip() if pd.notna(school) else np.nan,
                    "Extracted State": extract_state(school),
                    "Position": str(pos).strip().upper() if pd.notna(pos) else np.nan,
                    "Position Group": categorize_position(pos),
                    "Height": height,
                    "Weight": weight,
                    "40 Yard Dash": forty,
                    "Pro Agility / Shuttle": pro_agility,
                    "Broad Jump": broad,
                    "Broad Jump (Inches)": convert_broad_jump(broad),
                    "Vertical Jump": vert,
                    "Power Ball": power_ball,
                    "Bench Reps": bench_reps,
                    "Vertical Reach": vert_reach,
                    "Source URL": source,
                }
            )

        clean_df = pd.DataFrame(cleaned_rows)
        clean_df = clean_df.drop_duplicates().reset_index(drop=True)

        # Convert numeric metrics and handle outliers
        numeric_cols = [
            "Height",
            "Weight",
            "40 Yard Dash",
            "Pro Agility / Shuttle",
            "Vertical Jump",
            "Power Ball",
            "Bench Reps",
            "Vertical Reach",
        ]
        for col in numeric_cols:
            clean_df[col] = pd.to_numeric(clean_df[col], errors="coerce")

        clean_df.loc[
            (clean_df["Height"] < 60) | (clean_df["Height"] > 85), "Height"
        ] = np.nan
        clean_df.loc[
            (clean_df["Weight"] < 80) | (clean_df["Weight"] > 450), "Weight"
        ] = np.nan
        clean_df.loc[
            (clean_df["40 Yard Dash"] < 4.0) | (clean_df["40 Yard Dash"] > 7.0),
            "40 Yard Dash",
        ] = np.nan

        # Calculate BMI
        clean_df["BMI"] = np.where(
            (clean_df["Weight"].notnull())
            & (clean_df["Height"].notnull())
            & (clean_df["Height"] > 0),
            (clean_df["Weight"] / (clean_df["Height"] ** 2)) * 703,
            np.nan,
        )

        output_filename = "elite_football_combine_with_grades.csv"
        clean_df.to_csv(output_filename, index=False)
        print(
            f"\nPipeline complete! Saved {len(clean_df)} enhanced rows with grade"
            f' levels to "{output_filename}".'
        )


nest_asyncio.apply()
asyncio.run(main())