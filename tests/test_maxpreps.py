import json
import re
from bs4 import BeautifulSoup
import pandas as pd
import requests
import urllib3

# Disable macOS SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

url = "https://www.maxpreps.com/fl/football/26-27/class/class-6a/?statedivisionid=a29bd3e7-c609-4863-832e-5d9907097811"
headers = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.5",
}

print(f"Fetching MaxPreps 6A page...")
response = requests.get(url, headers=headers, verify=False, timeout=30)
print(f"Status Code: {response.status_code}")

if response.status_code == 200:
    soup = BeautifulSoup(response.text, "html.parser")
    print(f"Page Title: {soup.title.string if soup.title else 'No title'}")

    # 1. Check for Next.js embedded JSON data (__NEXT_DATA__)
    next_data_script = soup.find("script", id="__NEXT_DATA__")
    if next_data_script:
        print("\nFound __NEXT_DATA__ JSON payload!")
        data = json.loads(next_data_script.string)

        # Save raw JSON to inspect in Positron/VS Code
        with open("maxpreps_6a_raw.json", "w") as f:
            json.dump(data, f, indent=2)
        print(
            "Saved full page data to 'maxpreps_6a_raw.json'. Top-level keys inside"
            " pageProps:"
        )
        page_props = data.get("props", {}).get("pageProps", {})
        print(list(page_props.keys()))

    # 2. Extract any HTML tables directly (Standings / Rankings)
    tables = pd.read_html(response.text)
    print(f"\nFound {len(tables)} HTML tables on the page.")
    for i, df in enumerate(tables):
        print(f"\n--- Table {i + 1} Preview ---")
        print(df.head(5))
        df.to_csv(f"maxpreps_6a_table_{i + 1}.csv", index=False)

    # 3. Grab all team links on the page
    team_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        name = a.get_text(strip=True)
        if "/fl/" in href and "/football/" in href and "class-6a" not in href:
            full_url = (
                f"https://www.maxpreps.com{href}" if href.startswith("/") else href
            )
            team_links.append({"Team_Name": name, "URL": full_url})

    if team_links:
        df_teams = pd.DataFrame(team_links).drop_duplicates(subset=["URL"])
        df_teams.to_csv("maxpreps_6a_teams.csv", index=False)
        print(f"\nSaved {len(df_teams)} unique team links to 'maxpreps_6a_teams.csv'!")
        print(df_teams.head(10))
else:
    print("Blocked or failed to load. We may need to use Playwright instead.")
