# 🏈 How to Upload Game Play-by-Play (No Experience Needed!)

This guide is designed for **coaches, video coordinators, team parents, and analysts** to easily upload game data into the analytics database without needing any technical or coding knowledge.

---

## 🚀 Quick Step-by-Step Instructions

### Step 1: Open the App or Upload Link in Your Browser
Click or copy one of the links below into Google Chrome, Safari, or Microsoft Edge:

- **Full Interactive Analytics Dashboard**:  
  👉 **[http://localhost:8000/dashboard](http://localhost:8000/dashboard)** *(Click the "📥 Film & Play-by-Play" tab)*
- **Direct Single-Purpose Upload Page**:  
  👉 **[http://localhost:8000/upload](http://localhost:8000/upload)**
- **If you are on another laptop or phone on the same Wi-Fi/network**:  
  👉 **[http://100.70.108.36:8000/dashboard](http://100.70.108.36:8000/dashboard)**

---

### Step 2: Enter the Secret Passkey 🔑
To protect team scouting data from the public, enter the team passkey:

```text
flagler-palm-coast-1974
```
*(Your browser will remember this passkey automatically for future uploads).*

---

### Step 3: Fill in Game Details & Choose Your File
1. **Team Name**: Defaults to `Flagler Palm Coast`.
2. **Opponent Name** *(Optional)*: Enter who FPC played (e.g. `Matanzas`, `Tocoi Creek`, `DeLand`).
3. **Game ID** *(Optional)*: Leave blank or enter a custom tag (e.g. `2026_WK1_FPC_MAT`).
   - ⚡ **Automatic Indexing**: If left blank, the system automatically detects dates or generates an indexable Game ID (e.g. `GAME_FLAGLER_PALM_COAST_VS_MATANZAS_20261015_A4B2`) and assigns structured play codes (e.g. `..._P001`, `..._P002`) to each snap!
4. **Select CSV File**: Click **Choose File** (or **Browse**) and select your `.csv` file from your computer.

---

### Step 4: Click the Big Blue Button!
Click **"Upload & Ingest Snaps"**.

- The system will process every play in 1–2 seconds.
- You will see a green **"Success!"** message with the **Game ID** and sample **Play Index Code**.
- A direct link will appear to review the uploaded plays in the dashboard or API.

---

## 📥 How to Export the CSV from Hudl (If You Have Hudl Access)

If your contact or coaching staff is exporting directly from Hudl:

1. Log into **[Hudl.com](https://www.hudl.com)**.
2. Go to **Video** and select the game you want to export.
3. In the breakdown data grid at the bottom, click the **three dots (...)** or **Export** button in the upper-right corner of the stat table.
4. Select **Export to CSV** (or Excel, then save as `.csv`).
5. Upload that file using the link in **Step 1** above!

---

## ❓ Frequently Asked Questions & Troubleshooting

### What if the page says "Cannot connect" or won't load?
The API server must be running on the host machine. If you are starting it on your computer, ensure the terminal window has this command running:
```bash
python3 -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

### Does our CSV need specific column names?
**No!** The system automatically recognizes variations of Hudl column names:
- Down: `DN`, `Down`, `DOWN`
- Distance: `DIST`, `Distance`, `Yards to Go`
- Yards Gained: `GN/LS`, `Gain`, `GAIN`, `Yards`
- Play Type: `PLAY TYPE`, `Type`, `Run/Pass`
- Quarter: `QTR`, `Quarter`
- Opponent & Scrimmage Filter: Automatically filters offensive snaps (`ODK == 'O'`).

### What if I make a mistake or upload the wrong file?
You can re-upload anytime, or ask the team administrator to reset specific game entries in `florida_6a.db`.
