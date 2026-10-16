import httpx
import pandas as pd

# Load Class 6A Standings into a DataFrame
data = httpx.get("http://127.0.0.1:8001/api/standings", timeout=30.0).json()
df_standings = pd.DataFrame(data["standings"])
print(
    df_standings[
        [
            "Team",
            "Class_W-L",
            "Overall_W-L",
            "Overall_Point_Diff",
            "Overall_Streak",
        ]
    ]
)

# Load a specific team's roster into a DataFrame
roster_data = httpx.get(
    "http://127.0.0.1:8001/api/team/Flagler Palm Coast/roster", timeout=30.0
).json()
df_roster = pd.DataFrame(roster_data["roster"])
print(df_roster.head())
