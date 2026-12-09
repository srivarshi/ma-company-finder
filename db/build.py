import duckdb
import json
import csv
import os

# ── Load Adzuna job postings ─────────────────────────────────────────────────
with open("db/data/ma_job_postings.json", "r") as f:
    postings = json.load(f)
print(f"Loaded {len(postings)} Adzuna postings")

# ── Connect ──────────────────────────────────────────────────────────────────
con = duckdb.connect("db/database.duckdb")

# Drop all tables for clean rebuild
for t in ["job_postings", "companies", "crunchbase_companies", "yc_companies"]:
    con.execute(f"DROP TABLE IF EXISTS {t}")

# ── Table: companies (from Adzuna) ───────────────────────────────────────────
con.execute("""
    CREATE TABLE companies (
        company_name VARCHAR PRIMARY KEY,
        city         VARCHAR,
        state        VARCHAR DEFAULT 'MA'
    )
""")

# ── Table: job_postings (from Adzuna) ────────────────────────────────────────
con.execute("""
    CREATE TABLE job_postings (
        job_id           VARCHAR PRIMARY KEY,
        company_name     VARCHAR,
        job_title        VARCHAR,
        city             VARCHAR,
        location         VARCHAR,
        date_posted      VARCHAR,
        description      VARCHAR,
        category         VARCHAR,
        contract_time    VARCHAR,
        salary_min       DOUBLE,
        salary_max       DOUBLE,
        salary_predicted BOOLEAN,
        latitude         DOUBLE,
        longitude        DOUBLE
    )
""")

# ── Table: crunchbase_companies (funded MA companies) ────────────────────────
con.execute("""
    CREATE TABLE crunchbase_companies (
        company_name    VARCHAR PRIMARY KEY,
        city            VARCHAR,
        market          VARCHAR,
        funding_total   VARCHAR,
        status          VARCHAR,
        funding_rounds  VARCHAR,
        founded_year    VARCHAR,
        round_a         VARCHAR,
        round_b         VARCHAR,
        round_c         VARCHAR
    )
""")

# ── Table: yc_companies (YC-backed startups) ─────────────────────────────────
con.execute("""
    CREATE TABLE yc_companies (
        company_name  VARCHAR PRIMARY KEY,
        batch         VARCHAR,
        batch_year    VARCHAR,
        status        VARCHAR,
        industry      VARCHAR,
        subindustry   VARCHAR,
        city          VARCHAR,
        country       VARCHAR,
        team_size     VARCHAR,
        is_hiring     VARCHAR,
        one_liner     VARCHAR,
        website       VARCHAR
    )
""")

# ── Insert Adzuna data ───────────────────────────────────────────────────────
companies_seen = set()
for p in postings:
    company     = p.get("company", {}).get("display_name", "Unknown")
    location    = p.get("location", {}).get("display_name", "")
    area        = p.get("location", {}).get("area", [])
    city        = area[-1] if area else location.split(",")[0].strip()
    job_id      = p.get("id", "")
    title       = p.get("title", "")
    date_posted = p.get("created", "")
    description = p.get("description", "")[:500]
    category    = p.get("category", {}).get("label", "Other")
    contract    = p.get("contract_time", "")
    sal_min     = p.get("salary_min")
    sal_max     = p.get("salary_max")
    sal_pred    = p.get("salary_is_predicted", "0") == "1"
    lat         = p.get("latitude")
    lon         = p.get("longitude")

    if company not in companies_seen:
        companies_seen.add(company)
        con.execute("INSERT INTO companies (company_name, city) VALUES (?, ?)", [company, city])

    con.execute("""
        INSERT OR IGNORE INTO job_postings
        (job_id, company_name, job_title, city, location, date_posted,
         description, category, contract_time, salary_min, salary_max,
         salary_predicted, latitude, longitude)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [job_id, company, title, city, location, date_posted,
          description, category, contract, sal_min, sal_max, sal_pred, lat, lon])

# ── Insert Crunchbase MA companies ───────────────────────────────────────────
cb_count = 0
cb_seen = set()
with open("db/data/archive1/investments_VC.csv", encoding="utf-8", errors="ignore") as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row.get("state_code", "").strip() != "MA":
            continue
        name = row.get("name", "").strip()
        if not name or name in cb_seen:
            continue
        cb_seen.add(name)
        con.execute("""
            INSERT OR IGNORE INTO crunchbase_companies
            (company_name, city, market, funding_total, status,
             funding_rounds, founded_year, round_a, round_b, round_c)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            name,
            row.get("city", "").strip(),
            row.get("market", "").strip().strip("|"),
            row.get(" funding_total_usd ", "").strip(),
            row.get("status", "").strip(),
            row.get("funding_rounds", "").strip(),
            row.get("founded_year", "").strip(),
            row.get("round_A", "").strip(),
            row.get("round_B", "").strip(),
            row.get("round_C", "").strip(),
        ])
        cb_count += 1

# ── Insert YC companies ──────────────────────────────────────────────────────
yc_count = 0
yc_seen = set()
with open("db/data/archive2/yc_companies_2026-05-07.csv", encoding="utf-8", errors="ignore") as f:
    reader = csv.DictReader(f)
    for row in reader:
        name = row.get("name", "").strip()
        if not name or name in yc_seen:
            continue
        yc_seen.add(name)
        con.execute("""
            INSERT OR IGNORE INTO yc_companies
            (company_name, batch, batch_year, status, industry, subindustry,
             city, country, team_size, is_hiring, one_liner, website)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            name,
            row.get("batch", "").strip(),
            row.get("batch_year", "").strip(),
            row.get("status", "").strip(),
            row.get("industry", "").strip(),
            row.get("subindustry", "").strip(),
            row.get("city", "").strip(),
            row.get("country", "").strip(),
            row.get("team_size", "").strip(),
            row.get("is_hiring", "").strip(),
            row.get("one_liner", "").strip(),
            row.get("website", "").strip(),
        ])
        yc_count += 1

# ── Summary ──────────────────────────────────────────────────────────────────
print(f"Companies (Adzuna):      {con.execute('SELECT COUNT(*) FROM companies').fetchone()[0]}")
print(f"Job postings (Adzuna):   {con.execute('SELECT COUNT(*) FROM job_postings').fetchone()[0]}")
print(f"Crunchbase MA companies: {con.execute('SELECT COUNT(*) FROM crunchbase_companies').fetchone()[0]}")
print(f"YC companies:            {con.execute('SELECT COUNT(*) FROM yc_companies').fetchone()[0]}")

print("\nSample Crunchbase MA companies:")
for row in con.execute("SELECT company_name, city, market, funding_total FROM crunchbase_companies LIMIT 5").fetchall():
    print(f"  {row}")

print("\nSample YC companies:")
for row in con.execute("SELECT company_name, batch_year, industry, city, country FROM yc_companies LIMIT 5").fetchall():
    print(f"  {row}")

con.close()
print("\nDatabase built at db/database.duckdb")
