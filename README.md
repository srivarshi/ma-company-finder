# MA Company Finder

A personalized startup and company discovery tool for Massachusetts. Built for OIM7510 at Babson College.

**Live site:** [https://ma-company-finder.onrender.com](https://ma-company-finder.onrender.com)  
**Repository:** [https://github.com/srivarshi/ma-company-finder](https://github.com/srivarshi/ma-company-finder)

---

## What It Does

Finding great companies to work for is hard — especially the ones that are growing fast but not yet famous. This tool surfaces **funded Massachusetts companies** that match your background and interests, pulling from real job postings, Crunchbase funding data, and Y Combinator's startup list.

Type a description of yourself — your major, interests, the kind of company you want — and the app finds your best matches across nearly 2,000 funded MA companies.

---

## The Plan

The original plan was to build a job-matching tool using only the Adzuna API for live job postings. After exploring the data, I added two Kaggle datasets — Crunchbase and Y Combinator — to enrich each company with funding information and startup context. This changed the product from a job board into a **company intelligence tool**: instead of just showing open roles, it shows whether a company is VC-backed, how much they've raised, and whether they're a YC alumni — all joined together in one SQL query.

---

## Data Sources

| Source | What it provides | Size |
|---|---|---|
| **Adzuna API** | Live MA job postings pulled across 10 cities | 3,111 postings, 725 companies |
| **Crunchbase (Kaggle)** | Funded MA companies with round details | 1,969 companies |
| **Y Combinator (Kaggle)** | YC-backed startups worldwide with one-liners | 5,792 companies |

All three sources are loaded into a local DuckDB database by `db/build.py`. The Adzuna postings were fetched fresh using the Adzuna Jobs API (free tier). The Crunchbase and YC datasets were downloaded from Kaggle and are stored in `db/data/`.

> **Note on data limitations:** Adzuna does not expose a company's industry or size as structured fields. Industry is approximated using the job's `category` field (e.g., IT Jobs, Healthcare, Finance). The Massachusetts state company registry was not used — it requires a paid extract and does not include funding information.

---

## Section 1 — How the Search Works

### Step 1 — AI filter extraction
The app sends the user's description to the DeepSeek AI model (`deepseek/deepseek-v4.1-flash-1017`) via OpenRouter. The model returns a JSON object with four fields: `keywords` (relevant industry and job terms), `city` (extracted location, or null), `industry` (best-fit sector), and `summary` (a one-sentence description of what kind of company fits the user). These are used to augment the original query before scoring companies.

### Step 2 — Python keyword scoring across three company pools
The augmented query — original text plus the AI-extracted keywords, city, and industry — is scored against every company in the funded (Crunchbase), YC, and hidden-gems pools. Each company earns points when query tokens appear in its name, city, market, industry, or description. Synonym groups (e.g., "fintech" also matches "payments", "banking", "financial services") multiply the score. Companies with active job postings earn a bonus. Results are sorted by score, top 12 returned.

The AI summary is displayed above the results as a one-line description of what kind of company suits the user.

### Step 3 — Fallback
If the OpenRouter API is unavailable or returns malformed JSON, the app falls back to the same Python keyword scoring using the original query only, with no interruption to the user.

---

## Section 2 — Setup & Run

**Requirements:** Python 3.11+, `uv`

```bash
git clone https://github.com/srivarshi/ma-company-finder.git
cd ma-company-finder

# Install dependencies
uv sync

# Add API credentials
cp .env.example .env
# Fill in ADZUNA_APP_ID and ADZUNA_APP_KEY (free at adzuna.com/api)
# Fill in OPENROUTER_API_KEY

# Fetch job postings (takes ~2 min)
uv run python db/make_data.py

# Build the database
uv run python db/build.py

# Run the app
uv run python -m marimo run app.py
```

Open http://localhost:2718 in your browser.

---

## Section 3 — Outside Tester

**Tester:** Isabela (outside the course)  
**What they searched:** "looking for startups in tech that hire sales or marketing"  
**What happened:** The app returned a list of funded Massachusetts tech companies with open sales and marketing roles, ranked by number of active job postings. Each result showed the company's funding stage, city, and a "Why It Fits" line built from their data. Isabela was able to use it without any instructions.

---

## Section 4 — Verification

**Question:** How many unique funded MA companies (Crunchbase) also have at least one live job posting (Adzuna)?

**SQL answer:**
```sql
SELECT COUNT(DISTINCT cb.company_name)
FROM crunchbase_companies cb
INNER JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
```

**Python answer** — the same count computed without SQL, using set intersection:
```python
import duckdb

con = duckdb.connect("db/database.duckdb", read_only=True)

# Load both name lists into Python sets
cb_names  = {r[0].lower() for r in con.execute("SELECT company_name FROM crunchbase_companies").fetchall()}
job_names = {r[0].lower() for r in con.execute("SELECT DISTINCT company_name FROM job_postings").fetchall()}

# Count the overlap in pure Python
python_count = len(cb_names & job_names)

# Count the same overlap in SQL
sql_count = con.execute("""
    SELECT COUNT(DISTINCT cb.company_name)
    FROM crunchbase_companies cb
    INNER JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
""").fetchone()[0]

print("Python:", python_count)
print("SQL:   ", sql_count)
print("Match: ", python_count == sql_count)
con.close()
```

Run with:
```bash
uv run python db/verify.py
```

Both return the same number, confirming the JOIN is correct.

---

## Section 5 — The SQL Join

The core of this product is the three-way LEFT JOIN in cell 2 of `app.py`:

```python
_sql = f"""
    SELECT cb.company_name, cb.city, cb.market, cb.funding_total,
           cb.status, cb.round_c,
           COALESCE(COUNT(j.job_id), 0) as open_roles,
           STRING_AGG(DISTINCT j.job_title, ', ') as open_positions,
           COALESCE(yc.batch_year, '') as yc_batch,
           COALESCE(yc.one_liner, '') as one_liner
    FROM crunchbase_companies cb
    LEFT JOIN job_postings j  ON LOWER(cb.company_name) = LOWER(j.company_name)
    LEFT JOIN yc_companies yc ON LOWER(cb.company_name) = LOWER(yc.company_name)
    LEFT JOIN companies c     ON LOWER(cb.company_name) = LOWER(c.company_name)
    WHERE 1=1
    {_funding_condition}
    {_city_condition}
    {_kw_condition}
    GROUP BY cb.company_name, cb.city, cb.market, cb.funding_total,
             cb.status, cb.round_c, yc.batch_year, yc.one_liner
    ORDER BY open_roles DESC, cb.company_name
    LIMIT 20
"""
```

**Why LEFT JOIN:** I use LEFT JOIN (not INNER JOIN) so that funded companies with no Adzuna posting still appear — they show `open_roles = 0`. This matters because a great company might not be on Adzuna right now but is still worth knowing about.

**Why LOWER():** Company names are inconsistent across sources — "Hubspot" vs "HubSpot". Lowercasing both sides of the join catches these mismatches.

**Why STRING_AGG:** Each company can have multiple job postings. `STRING_AGG(DISTINCT j.job_title, ', ')` collapses all their open roles into one comma-separated string per company, so the result is one row per company, not one row per job.

---

## Section 6 — The AI Step

The AI step is in `run_match_ai` in cell 2 of `app.py`. Every time the user types a query in the "Find my match" tab (cell 4 reads the value and calls this function), it runs:

```python
resp = openrouter_client.chat.completions.create(
    model="deepseek/deepseek-v4.1-flash-1017",
    messages=[{"role": "user", "content": (
        "Extract search filters from this person's description "
        "and return ONLY valid JSON with no extra text:\n"
        "{\n"
        '  "keywords": ["relevant", "job", "or", "industry", "keywords"],\n'
        '  "city": "city name or null",\n'
        '  "industry": "industry category or null",\n'
        '  "summary": "one sentence: what kind of MA company fits them"\n'
        "}\n"
        f"Person's description: \"{query.strip()}\""
    )}],
    temperature=0,
)
filters = json.loads(resp.choices[0].message.content.strip())
```

The extracted `keywords`, `city`, and `industry` are appended to the original query before Python scoring runs. The `summary` string is displayed above the results in blue.

**Why the product needs this:** A user might type *"I'm a finance major interested in fintech graduating in May"*. Without AI, keyword scoring matches "finance" but misses that "fintech" should also score for "payments", "banking", and "financial services". The model reads the whole description and returns structured fields — the Python scorer then uses all of them together. It also writes a one-line summary of what kind of company fits the user.

**Why DeepSeek specifically:** The OpenRouter API key provided for this course only allows the `deepseek/deepseek-v4.1-flash-1017` model. All other models are blocked by the teaching workspace guardrail.

---

## Section 7 — Going Further

I tried adding a per-company **AI-powered "Why It Fits" explanation** — calling OpenRouter once per result to write a personalized sentence about each company. This ran into one problem: the latency of one API call per result made the page feel slow (12 results = 12 sequential calls). I kept the single AI call at the top (which explains what kind of company fits the user overall) and left per-company explanations as future work.

The match cards instead show structured signals directly — YC one-liner or Crunchbase market, funding amount, open role count, and the keyword tags that drove the match score. These render instantly from the data already loaded in memory.

---

## Built With

- [Marimo](https://marimo.io) — reactive Python notebook framework
- [DuckDB](https://duckdb.org) — embedded SQL database
- [Adzuna API](https://developer.adzuna.com) — live job postings
- [OpenRouter](https://openrouter.ai) — AI API gateway (DeepSeek model)
- [Crunchbase dataset via Kaggle](https://www.kaggle.com/datasets/arindam235/startup-investments-crunchbase)
- [YC Companies dataset via Kaggle](https://www.kaggle.com/datasets/miguelcorraljr/y-combinator-startups)
