# MA Company Finder

A personalized startup and company discovery tool for Massachusetts. Built for OIM7510 at Babson College.

---

## What It Does

Finding great companies to work for is hard — especially the ones that are growing fast but not yet famous. This tool surfaces **funded Massachusetts companies** that match your background and interests, pulling from real job postings, Crunchbase funding data, and Y Combinator's startup list.

Type a description of yourself — your major, interests, the kind of company you want — and the app finds your best matches across nearly 2,000 funded MA companies.

---

## How to Use It

1. **Describe yourself** in the text box at the top. Be specific:
   > *"I'm a finance and analytics student at Babson interested in fintech or healthtech, graduating in May, looking for a Series A or B startup in Boston"*

2. Click **Find My Matches**

3. The results table shows:
   - Company, city, and market
   - Total funding raised and funding stage
   - Whether they're **actively hiring right now** and which roles
   - Whether they're **YC-backed**
   - A **"Why It Fits"** explanation built from their data

4. Scroll down to explore the full landscape: top industries, top cities, funded company list, and YC startups worldwide.

---

## Data Sources

| Source | What it provides | Size |
|---|---|---|
| **Adzuna API** | Live MA job postings pulled across 10 cities + startup keywords | 3,111 postings, 725 companies |
| **Crunchbase (Kaggle CSV)** | Funded MA companies with round details | 1,969 companies |
| **Y Combinator (Kaggle CSV)** | YC-backed startups worldwide with one-liners | 5,792 companies |

All data is loaded into a local **DuckDB** database at startup. The Adzuna postings were fetched fresh using the Adzuna Jobs API (free tier).

> **Note on data limitations:** Adzuna does not expose a company's industry or size as structured fields. Industry is approximated using the job's `category` field (e.g., IT Jobs, Healthcare, Finance). The Massachusetts state company registry was not used — it requires a paid extract and does not include funding information.

---

## How the Search Works

### Step 1 — Filter extraction
The app reads your description and detects:
- **Funding stage** (seed / Series A / B / C) from keywords in your text
- **City** (Boston, Cambridge, Waltham, etc.)
- **Industry keywords** (fintech → finance/financial, healthtech → medical/biotech, etc.)
- **Role keywords** (product manager, engineer, analyst, etc.)

### Step 2 — SQL JOIN across three tables
```sql
SELECT
    cb.company_name, cb.city, cb.market, cb.funding_total,
    COUNT(j.job_id) as open_roles,
    STRING_AGG(j.job_title) as open_positions,
    yc.batch_year, yc.one_liner
FROM crunchbase_companies cb
LEFT JOIN job_postings j      ON LOWER(cb.company_name) = LOWER(j.company_name)
LEFT JOIN yc_companies yc     ON LOWER(cb.company_name) = LOWER(yc.company_name)
WHERE <funding_stage_condition>
  AND <city_condition>
  AND <keyword_condition on job title, description, category, market>
GROUP BY cb.company_name, ...
ORDER BY open_roles DESC
```

The JOIN links funded companies (Crunchbase) to their live job postings (Adzuna) and YC profile (if any), using case-insensitive company name matching. If the keyword filter returns no results, it falls back to funding stage + city only.

### Step 3 — "Why It Fits" explanation
For each matched company, the app builds a one-sentence explanation from the structured data:
- What they do (from YC one-liner or Crunchbase market)
- Funding signal (Series C, total raised)
- Hiring signal (number of open roles and top role title)
- Relevance to your keywords

This runs entirely from the database — no external API call required.

---

## Verification

**Question:** How many unique companies in the Crunchbase dataset are also actively posting jobs on Adzuna right now?

**Answer:**
```sql
SELECT COUNT(DISTINCT cb.company_name)
FROM crunchbase_companies cb
INNER JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
```

Run `uv run python -c "import duckdb; con = duckdb.connect('db/database.duckdb', read_only=True); print(con.execute(\"SELECT COUNT(DISTINCT cb.company_name) FROM crunchbase_companies cb INNER JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)\").fetchone()[0])"` from the `ma-company-finder` directory to verify.

---

## Setup & Run

**Requirements:** Python 3.11+, `uv`

```bash
git clone https://github.com/YOUR_USERNAME/OIM7510.git
cd OIM7510/ma-company-finder

# Install dependencies
uv sync

# Add API credentials
cp .env.example .env
# Fill in ADZUNA_APP_ID and ADZUNA_APP_KEY (free at adzuna.com/api)

# Fetch job postings (takes ~2 min)
uv run python db/make_data.py

# Build the database
uv run python db/build.py

# Run the app
uv run marimo run app.py
```

Open http://localhost:2718 in your browser.

---

## Going Further

- **Real-time data:** Schedule `make_data.py` to run nightly so job postings stay fresh
- **More regions:** Adzuna covers 16 countries — swap `us` for `gb` in the API URL to expand to UK startups
- **Better matching:** Replace keyword detection with an embedding model (e.g. `sentence-transformers`) to match descriptions semantically instead of exact keywords
- **Company news:** Add a Crunchbase or PitchBook API call to surface recent funding rounds or acquisitions
- **User accounts:** Let users save their search profile and get email alerts when new companies match

---

## Built With

- [Marimo](https://marimo.io) — reactive Python notebook framework
- [DuckDB](https://duckdb.org) — embedded SQL database
- [Adzuna API](https://developer.adzuna.com) — job postings
- [Altair](https://altair-viz.github.io) — charts
- [Polars](https://pola.rs) — dataframes
- [Crunchbase dataset via Kaggle](https://www.kaggle.com/datasets/arindam235/startup-investments-crunchbase)
- [YC Companies dataset via Kaggle](https://www.kaggle.com/datasets/miguelcorraljr/y-combinator-startups)
