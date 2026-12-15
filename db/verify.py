"""
Section 4 verification: count funded MA companies (Crunchbase) that also
have at least one live job posting (Adzuna), two ways — SQL and Python.
Both should return the same number.
"""
import duckdb

con = duckdb.connect("db/database.duckdb", read_only=True)

# ── Python approach: set intersection ────────────────────────────────────────
cb_names  = {r[0].lower() for r in con.execute("SELECT company_name FROM crunchbase_companies").fetchall()}
job_names = {r[0].lower() for r in con.execute("SELECT DISTINCT company_name FROM job_postings").fetchall()}

python_count = len(cb_names & job_names)

# ── SQL approach: INNER JOIN count ────────────────────────────────────────────
sql_count = con.execute("""
    SELECT COUNT(DISTINCT cb.company_name)
    FROM crunchbase_companies cb
    INNER JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
""").fetchone()[0]

print(f"Crunchbase MA companies:   {len(cb_names)}")
print(f"Adzuna companies:          {len(job_names)}")
print(f"Overlap — Python (set &):  {python_count}")
print(f"Overlap — SQL (INNER JOIN):{sql_count}")
print(f"Match:                     {python_count == sql_count}")

con.close()
