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
The app sends the user's description to the DeepSeek AI model via OpenRouter. The model returns a JSON object with extracted fields: keywords, city, industry, and a one-sentence summary of what kind of company fits them. This is used to build the SQL WHERE clause dynamically.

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

The JOIN links funded companies (Crunchbase) to their live job postings (Adzuna) and their YC profile (if any), using case-insensitive company name matching. If the keyword filter returns no results, it falls back to funding stage + city only.

### Step 3 — "Why It Fits" explanation
For each matched company, the app builds a one-sentence explanation from structured data: what they do (from YC one-liner or Crunchbase market), funding signal, hiring signal, and relevance to your keywords. This runs entirely from the database — no additional API call.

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

The core of this product is the three-way LEFT JOIN in cell 4 of `app.py` (commit `54e42e7`):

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

The AI step is in cell 4 of `app.py` (commit `7bc3966`):

```python
_parse_response = _client.chat.completions.create(
    model="deepseek/deepseek-v4.1-flash-1017",
    messages=[{"role": "user", "content": f"""
Extract search filters from this person's description and return ONLY valid JSON:
{{
  "keywords": ["list", "of", "relevant", "keywords"],
  "city": "city name or null",
  "industry": "industry category or null",
  "summary": "one sentence describing what kind of company fits them"
}}
Person's description: "{_text}"
"""}]
)
_filters = json.loads(_parse_response.choices[0].message.content.strip())
```

**Why the product needs this:** A user might type *"I'm a finance major interested in fintech graduating in May"*. Without AI, a keyword search would match the word "finance" but miss that "fintech" should also search for "financial services" and "payments". The AI reads the whole description and returns structured fields — city, industry category, relevant job keywords — that the SQL can use directly. It also writes a one-line summary of what kind of company fits the user, which is displayed above the results.

**Why DeepSeek specifically:** The OpenRouter API key provided for this course only allows the `deepseek/deepseek-v4.1-flash-1017` model. All other models are blocked by the teaching workspace guardrail.

---

## Section 7 — Going Further

I tried adding an **AI-powered "Why It Fits" explanation** for each matched company. The original idea was to call the OpenRouter API for each result and have the model write a personalized sentence explaining why that company fits the user's description.

This ran into two problems: (1) the teaching workspace guardrail blocked every model I tried except DeepSeek, and (2) calling the API once per result made the page slow. I replaced the API call with a **template-based explanation** that builds a sentence from structured data — the YC one-liner, funding amount, number of open roles, and the first job title. For example:

> *"A fintech company based in Boston — with $45M raised — actively hiring for Software Engineer and 3 more roles."*

This runs instantly from the database with no API call, and it covers every result rather than just the first few. The tradeoff is that it doesn't personalize to the user's description the way a language model would.

---

## Built With

- [Marimo](https://marimo.io) — reactive Python notebook framework
- [DuckDB](https://duckdb.org) — embedded SQL database
- [Adzuna API](https://developer.adzuna.com) — job postings
- [Altair](https://altair-viz.github.io) — charts
- [Polars](https://pola.rs) — dataframes
- [OpenRouter](https://openrouter.ai) — AI API (DeepSeek model)
- [Crunchbase dataset via Kaggle](https://www.kaggle.com/datasets/arindam235/startup-investments-crunchbase)
- [YC Companies dataset via Kaggle](https://www.kaggle.com/datasets/miguelcorraljr/y-combinator-startups)
