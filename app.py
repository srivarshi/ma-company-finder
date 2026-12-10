import marimo as mo

app = mo.App(width="full")

# ── 1. Imports & helpers ─────────────────────────────────────────────────────
@app.cell
def __():
    import marimo as mo
    import duckdb
    import os
    import json
    import altair as alt
    import polars as pl
    from openai import OpenAI
    from dotenv import load_dotenv

    load_dotenv()

    DB_PATH = "db/database.duckdb"

    def get_con():
        return duckdb.connect(DB_PATH, read_only=True)

    return OpenAI, alt, duckdb, get_con, json, load_dotenv, mo, os, pl

# ── 2. Hero header ───────────────────────────────────────────────────────────
@app.cell
def __(get_con, mo):
    _con = get_con()
    _companies  = _con.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    _postings   = _con.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
    _funded     = _con.execute("SELECT COUNT(*) FROM crunchbase_companies").fetchone()[0]
    _yc         = _con.execute("SELECT COUNT(*) FROM yc_companies").fetchone()[0]
    _con.close()

    mo.md(f"""
    # 🏙️ MA Company Finder
    ### Find funded startups and companies in Massachusetts that match *you*

    Tell us who you are and what you're looking for — we'll search across
    **{_companies:,}** MA companies, **{_funded:,}** funded companies, and
    **{_yc:,}** YC-backed startups to find your best matches.

    ---
    """)

# ── 3. Find Your Match ───────────────────────────────────────────────────────
@app.cell
def __(mo):
    user_input = mo.ui.text_area(
        placeholder='Example: "I am a data analytics major at Babson interested in healthtech or fintech, graduating in May, looking for a small funded startup in Boston where I can grow fast"',
        label="### 🔍 Describe yourself and what you're looking for",
        rows=3,
        full_width=True
    )
    search_btn = mo.ui.run_button(label="Find My Matches")
    mo.vstack([user_input, search_btn])
    return user_input, search_btn

# ── 4. Match results ─────────────────────────────────────────────────────────
@app.cell
def __(OpenAI, get_con, json, mo, os, search_btn, user_input):
    mo.stop(
        not search_btn.value or not user_input.value.strip(),
        mo.md("👆 Describe yourself above and click **Find My Matches**.")
    )
    mo.md("⏳ _Searching..._")

    _text = user_input.value.strip()
    _api_key = os.getenv("OPENROUTER_API_KEY")

    # ── Create AI client once ──────────────────────────────────────────────────
    _filters = {"keywords": [], "city": None, "industry": None}
    _client = None
    if _api_key:
        try:
            _client = OpenAI(api_key=_api_key, base_url="https://openrouter.ai/api/v1")
        except Exception:
            _client = None

    # ── AI step: parse user description into filters ──────────────────────────
    if _client:
        try:
            _parse_response = _client.chat.completions.create(
                model="deepseek/deepseek-v4.1-flash-1017",
                messages=[{"role": "user", "content": f"""
Extract search filters from this person's description and return ONLY valid JSON:
{{
  "keywords": ["list", "of", "relevant", "job", "or", "industry", "keywords"],
  "city": "city name or null",
  "industry": "industry category or null",
  "summary": "one sentence describing what kind of company fits them"
}}

Person's description: "{_text}"
"""}]
            )
            _raw = _parse_response.choices[0].message.content.strip()
            if _raw.startswith("```"):
                _raw = _raw.split("```")[1]
                if _raw.startswith("json"):
                    _raw = _raw[4:]
            _filters = json.loads(_raw.strip())
        except Exception:
            pass  # keep empty filters, fallback kicks in

    # ── Parse filters from AI or fallback ──
    _keywords = _filters.get("keywords", [])
    _city     = _filters.get("city")
    _summary  = _filters.get("summary", "")
    _text_lower = _text.lower()

    # Detect funding stage from text
    _funding_stage = None
    if "series c" in _text_lower:   _funding_stage = "c"
    elif "series b" in _text_lower: _funding_stage = "b"
    elif "series a" in _text_lower: _funding_stage = "a"
    elif "seed" in _text_lower:     _funding_stage = "seed"

    # Detect city from text
    for _c in ["boston", "cambridge", "somerville", "waltham", "worcester", "lowell"]:
        if _c in _text_lower and not _city:
            _city = _c

    # Detect job role keywords
    _role_keywords = []
    for _role in ["product manager", "engineer", "analyst", "designer", "marketing",
                  "sales", "data scientist", "developer", "finance", "operations"]:
        if _role in _text_lower:
            _role_keywords.append(_role)

    # Detect industry keywords
    _industry_map = {
        "consumer":  ["consumer", "retail", "ecommerce"],
        "fintech":   ["fintech", "finance", "financial"],
        "healthtech":["health", "medical", "biotech", "pharma"],
        "tech":      ["software", "saas", "technology", "platform"],
        "edtech":    ["education", "edtech", "learning"],
    }
    _industry_keywords = []
    for _ind, _terms in _industry_map.items():
        if any(_t in _text_lower for _t in _terms):
            _industry_keywords.extend(_terms)

    # Fallback: extract words if nothing else found
    if not _keywords and not _role_keywords and not _industry_keywords:
        _skip = {"i", "am", "a", "an", "the", "and", "or", "in", "at", "for",
                 "looking", "want", "interested", "my", "me", "is", "to", "of",
                 "who", "are", "that", "with", "have", "been", "what", "this"}
        _keywords = [w.strip(".,") for w in _text_lower.split()
                     if len(w) > 3 and w.lower() not in _skip][:6]

    # ── Build query conditions ──
    _all_keywords = list(set(_keywords + _role_keywords + _industry_keywords))
    _con = get_con()

    # Funding stage filter on crunchbase
    _funding_condition = ""
    if _funding_stage == "c":
        _funding_condition = "AND (cb.round_c IS NOT NULL AND cb.round_c != '' AND cb.round_c != '0')"
    elif _funding_stage == "b":
        _funding_condition = "AND (cb.round_b IS NOT NULL AND cb.round_b != '' AND cb.round_b != '0')"
    elif _funding_stage == "a":
        _funding_condition = "AND (cb.round_a IS NOT NULL AND cb.round_a != '' AND cb.round_a != '0')"

    _city_condition = f"AND (LOWER(c.city) LIKE '%{_city}%')" if _city else ""

    # Keyword conditions — search jobs AND crunchbase market
    if _all_keywords:
        _kw_parts = []
        for _kw in _all_keywords[:6]:
            _kw_parts.append(f"LOWER(j.job_title) LIKE '%{_kw}%'")
            _kw_parts.append(f"LOWER(j.description) LIKE '%{_kw}%'")
            _kw_parts.append(f"LOWER(j.category) LIKE '%{_kw}%'")
            _kw_parts.append(f"LOWER(cb.market) LIKE '%{_kw}%'")
        _kw_condition = "AND (" + " OR ".join(_kw_parts) + ")"
    else:
        _kw_condition = ""

    # Main query: crunchbase-first so funded companies always show up
    _sql = f"""
        SELECT
            cb.company_name,
            cb.city,
            cb.market,
            cb.funding_total,
            cb.status,
            cb.round_c,
            COALESCE(COUNT(j.job_id), 0) as open_roles,
            STRING_AGG(DISTINCT j.job_title, ', ') as open_positions,
            COALESCE(yc.batch_year, '') as yc_batch,
            COALESCE(yc.one_liner, '') as one_liner
        FROM crunchbase_companies cb
        LEFT JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
        LEFT JOIN yc_companies yc ON LOWER(cb.company_name) = LOWER(yc.company_name)
        LEFT JOIN companies c ON LOWER(cb.company_name) = LOWER(c.company_name)
        WHERE 1=1
        {_funding_condition}
        {_city_condition}
        {_kw_condition}
        GROUP BY cb.company_name, cb.city, cb.market, cb.funding_total,
                 cb.status, cb.round_c, yc.batch_year, yc.one_liner
        ORDER BY open_roles DESC, cb.company_name
        LIMIT 20
    """

    _matches = _con.execute(_sql).fetchall()

    # Fallback: if no results, drop keyword condition and just use funding stage + city
    if not _matches and (_funding_condition or _city_condition):
        _fallback_sql = f"""
            SELECT cb.company_name, cb.city, cb.market, cb.funding_total,
                   cb.status, cb.round_c,
                   COALESCE(COUNT(j.job_id), 0) as open_roles,
                   STRING_AGG(DISTINCT j.job_title, ', ') as open_positions,
                   COALESCE(yc.batch_year, '') as yc_batch,
                   COALESCE(yc.one_liner, '') as one_liner
            FROM crunchbase_companies cb
            LEFT JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
            LEFT JOIN yc_companies yc ON LOWER(cb.company_name) = LOWER(yc.company_name)
            LEFT JOIN companies c ON LOWER(cb.company_name) = LOWER(c.company_name)
            WHERE 1=1
            {_funding_condition}
            {_city_condition}
            GROUP BY cb.company_name, cb.city, cb.market, cb.funding_total,
                     cb.status, cb.round_c, yc.batch_year, yc.one_liner
            ORDER BY open_roles DESC, cb.company_name
            LIMIT 20
        """
        _matches = _con.execute(_fallback_sql).fetchall()
        _summary = f"Showing all {'Series C ' if _funding_stage == 'c' else ''}funded MA companies — keyword filter returned no results"

    _con.close()

    # ── Generate "Why It Fits" explanations from data (no API needed) ───────────
    def _make_explanation(r, user_text):
        parts = []
        name, city, market, funding, status, round_c, open_roles, positions, yc_batch, one_liner = r
        _ut = user_text.lower()

        # Opening: what they do
        if one_liner:
            parts.append(one_liner.rstrip("."))
        elif market:
            parts.append(f"A {market.lower()} company based in {city or 'Massachusetts'}")

        # Funding signal
        if round_c and round_c not in ("", "0"):
            parts.append("at Series C with proven scale")
        elif funding:
            try:
                _f = float(str(funding).replace(",", ""))
                if _f >= 100_000_000:
                    parts.append(f"with ${int(_f/1_000_000)}M in funding")
                elif _f >= 10_000_000:
                    parts.append(f"with ${int(_f/1_000_000)}M raised")
            except Exception:
                pass

        # YC signal
        if yc_batch:
            parts.append(f"YC {yc_batch}-backed")

        # Hiring signal
        if open_roles and open_roles > 0:
            if positions:
                _first_role = positions.split(",")[0].strip()
                parts.append(f"actively hiring for {_first_role} and {open_roles - 1} other role{'s' if open_roles > 2 else ''}" if open_roles > 1 else f"actively hiring for {_first_role}")
            else:
                parts.append(f"with {open_roles} open role{'s' if open_roles > 1 else ''} right now")
        else:
            parts.append("not currently posting on Adzuna but worth reaching out directly")

        # Relevance to user keywords
        _match_terms = []
        for _kw in ["fintech", "healthtech", "biotech", "saas", "data", "product", "marketing", "engineering", "boston", "cambridge"]:
            if _kw in _ut and market and _kw in market.lower():
                _match_terms.append(_kw)
        if _match_terms:
            parts.append(f"aligning with your interest in {_match_terms[0]}")

        return " — ".join(parts[:3]) + "."

    _explanations = {r[0]: _make_explanation(r, _text) for r in _matches[:10]}
    _exp_error = None

    # Debug info
    _debug = mo.md(f"_Filters detected: funding={_funding_stage}, city={_city}, keywords={_all_keywords[:4]}_")

    if not _matches:
        _result = mo.vstack([
            _debug,
            mo.callout(mo.md("**No matches found.** Try just 'fintech Boston' or 'series b' or 'product manager'."), kind="warn")
        ])
    else:
        _table_data = [{
            "Company":        r[0],
            "City":           r[1],
            "Market":         r[2] or "—",
            "Total Funding":  r[3] or "—",
            "Status":         r[4] or "—",
            "Series C":       "✅" if r[5] and r[5] not in ("", "0") else "—",
            "Hiring Now":     f"✅ {r[6]} roles" if r[6] > 0 else "—",
            "Open Positions": r[7][:80] + "..." if r[7] and len(r[7]) > 80 else r[7] or "—",
            "YC Backed":      f"✅ {r[8]}" if r[8] else "—",
            "What They Do":   r[9][:70] + "..." if r[9] and len(r[9]) > 70 else r[9] or "—",
            "Why It Fits":    _explanations.get(r[0], "—"),
        } for r in _matches]

        _header = f"### Your Matches\n_{_summary}_" if _summary else "### Your Matches"
        _result = mo.vstack([
            _debug,
            mo.md(_header),
            mo.md(f"**{len(_matches)} companies found** — sorted by number of open roles"),
            mo.ui.table(_table_data)
        ])

    _result

# ── 5. Divider ───────────────────────────────────────────────────────────────
@app.cell
def __(mo):
    mo.md("---\n## 📊 Explore the MA Landscape\n_Browse all industries, cities, and companies below._")

# ── 6. Industry chart ────────────────────────────────────────────────────────
@app.cell
def __(alt, get_con, mo, pl):
    _con = get_con()
    _rows = _con.execute("""
        SELECT category, COUNT(*) as postings, COUNT(DISTINCT company_name) as companies
        FROM job_postings GROUP BY category ORDER BY postings DESC LIMIT 12
    """).fetchall()
    _con.close()

    _df = pl.DataFrame({
        "Industry": [r[0] for r in _rows],
        "Postings":  [r[1] for r in _rows],
        "Companies": [r[2] for r in _rows],
    })
    _chart = alt.Chart(_df).mark_bar(color="#2563eb").encode(
        x=alt.X("Postings:Q", title="Job Postings"),
        y=alt.Y("Industry:N", sort="-x", title=""),
        tooltip=["Industry", "Postings", "Companies"]
    ).properties(title="🏭 Top Industries Hiring in MA", height=320)

    mo.vstack([mo.md("## What Industries Are Active?"), mo.ui.altair_chart(_chart)])

# ── 7. City chart ────────────────────────────────────────────────────────────
@app.cell
def __(alt, get_con, mo, pl):
    _con = get_con()
    _rows = _con.execute("""
        SELECT c.city, COUNT(DISTINCT c.company_name) as companies, COUNT(j.job_id) as postings
        FROM companies c JOIN job_postings j ON c.company_name = j.company_name
        GROUP BY c.city ORDER BY companies DESC LIMIT 12
    """).fetchall()
    _con.close()

    _df = pl.DataFrame({
        "City":      [r[0] for r in _rows],
        "Companies": [r[1] for r in _rows],
        "Postings":  [r[2] for r in _rows],
    })
    _chart = alt.Chart(_df).mark_bar(color="#16a34a").encode(
        x=alt.X("Companies:Q", title="Companies"),
        y=alt.Y("City:N", sort="-x", title=""),
        tooltip=["City", "Companies", "Postings"]
    ).properties(title="📍 Top Cities by Company Activity", height=320)

    mo.vstack([mo.md("## Where Are Companies Hiring?"), mo.ui.altair_chart(_chart)])

# ── 8. Industry selector + detail ────────────────────────────────────────────
@app.cell
def __(get_con, mo):
    _con = get_con()
    _industries = [r[0] for r in _con.execute("""
        SELECT category, COUNT(*) as c FROM job_postings GROUP BY category ORDER BY c DESC
    """).fetchall()]
    _con.close()

    dropdown = mo.ui.dropdown(options=_industries, label="Explore an industry", value=_industries[0])
    dropdown

@app.cell
def __(alt, dropdown, get_con, mo, pl):
    mo.stop(dropdown.value is None)
    _selected = dropdown.value
    _con = get_con()

    _companies = _con.execute("""
        SELECT c.company_name, c.city, COUNT(j.job_id) as open_roles,
               ROUND(AVG(j.salary_min), 0) as avg_sal_min,
               ROUND(AVG(j.salary_max), 0) as avg_sal_max
        FROM companies c JOIN job_postings j ON c.company_name = j.company_name
        WHERE j.category = ?
        GROUP BY c.company_name, c.city ORDER BY open_roles DESC LIMIT 20
    """, [_selected]).fetchall()

    _sal_rows = _con.execute("""
        SELECT city, ROUND(AVG(salary_min),0) as avg_sal FROM job_postings
        WHERE category = ? AND salary_min IS NOT NULL AND salary_min > 0
        GROUP BY city ORDER BY avg_sal DESC LIMIT 10
    """, [_selected]).fetchall()
    _con.close()

    _items = [
        mo.md(f"### {_selected} — {len(_companies)} companies hiring"),
        mo.ui.table([{
            "Company": r[0], "City": r[1], "Open Roles": r[2],
            "Avg Salary Min": f"${int(r[3]):,}" if r[3] else "N/A",
            "Avg Salary Max": f"${int(r[4]):,}" if r[4] else "N/A",
        } for r in _companies])
    ]
    if _sal_rows:
        _df = pl.DataFrame({"City": [r[0] for r in _sal_rows], "Avg Salary": [r[1] for r in _sal_rows]})
        _items.append(mo.ui.altair_chart(
            alt.Chart(_df).mark_bar(color="#9333ea").encode(
                x=alt.X("Avg Salary:Q"), y=alt.Y("City:N", sort="-x"),
                tooltip=["City", "Avg Salary"]
            ).properties(title=f"💰 Avg Salary by City — {_selected}", height=250)
        ))
    mo.vstack(_items)

# ── 9. Funded MA Companies ────────────────────────────────────────────────────
@app.cell
def __(get_con, mo):
    _con = get_con()
    _funded = _con.execute("""
        SELECT cb.company_name, cb.city, cb.market, cb.funding_total,
               cb.founded_year, cb.status,
               COALESCE(COUNT(j.job_id), 0) as open_roles
        FROM crunchbase_companies cb
        LEFT JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
        GROUP BY cb.company_name, cb.city, cb.market, cb.funding_total, cb.founded_year, cb.status
        ORDER BY open_roles DESC, cb.company_name
        LIMIT 100
    """).fetchall()
    _con.close()

    mo.vstack([
        mo.md("## 💰 Funded MA Companies"),
        mo.md("_1,969 Massachusetts companies with venture funding. ✅ = actively posting jobs right now._"),
        mo.ui.table([{
            "Company": r[0], "City": r[1], "Market": r[2],
            "Total Funding": r[3] if r[3] else "N/A",
            "Founded": r[4] if r[4] else "N/A", "Status": r[5],
            "Hiring Now": f"✅ {r[6]} roles" if r[6] > 0 else "—",
        } for r in _funded])
    ])

# ── 10. YC Startups ───────────────────────────────────────────────────────────
@app.cell
def __(get_con, mo):
    _con = get_con()
    _yc = _con.execute("""
        SELECT yc.company_name, yc.city, yc.country, yc.industry, yc.batch_year,
               yc.status, yc.team_size, yc.one_liner,
               COALESCE(COUNT(j.job_id), 0) as open_roles
        FROM yc_companies yc
        LEFT JOIN job_postings j ON LOWER(yc.company_name) = LOWER(j.company_name)
        GROUP BY yc.company_name, yc.city, yc.country, yc.industry,
                 yc.batch_year, yc.status, yc.team_size, yc.one_liner
        ORDER BY open_roles DESC, yc.batch_year DESC
        LIMIT 100
    """).fetchall()
    _con.close()

    mo.vstack([
        mo.md("## 🚀 Y Combinator Startups"),
        mo.md("_5,792 YC-backed startups worldwide. ✅ = actively hiring on Adzuna right now._"),
        mo.ui.table([{
            "Company": r[0], "City": r[1], "Country": r[2],
            "Industry": r[3], "YC Batch": r[4], "Team Size": r[6],
            "What They Do": r[7][:80] + "..." if r[7] and len(r[7]) > 80 else r[7] or "—",
            "Hiring Now": f"✅ {r[8]} roles" if r[8] > 0 else "—",
        } for r in _yc])
    ])

# ── 11. Boston Hidden Gems ────────────────────────────────────────────────────
@app.cell
def __(get_con, mo):
    _con = get_con()
    _avg_by_industry = {r[0]: r[1] for r in _con.execute("""
        SELECT category, AVG(salary_min) FROM job_postings
        WHERE salary_min IS NOT NULL AND salary_min > 0 GROUP BY category
    """).fetchall()}

    _hidden = _con.execute("""
        SELECT c.company_name, c.city, COUNT(j.job_id) as open_roles,
               STRING_AGG(DISTINCT j.category, ', ') as industries,
               ROUND(AVG(j.salary_min), 0) as avg_salary,
               ROUND(AVG(j.salary_max), 0) as avg_salary_max
        FROM companies c JOIN job_postings j ON c.company_name = j.company_name
        WHERE LOWER(c.city) LIKE '%boston%' OR LOWER(c.city) LIKE '%cambridge%'
           OR LOWER(c.city) LIKE '%somerville%' OR LOWER(c.city) LIKE '%brookline%'
           OR LOWER(c.city) LIKE '%watertown%'
        GROUP BY c.company_name, c.city
        HAVING COUNT(j.job_id) BETWEEN 1 AND 8
        ORDER BY avg_salary DESC NULLS LAST LIMIT 20
    """).fetchall()
    _con.close()

    _table_data = []
    for _r in _hidden:
        _first_ind = _r[3].split(",")[0].strip() if _r[3] else ""
        _benchmark = _avg_by_industry.get(_first_ind, 0)
        _table_data.append({
            "Company": _r[0], "City": _r[1], "Open Roles": _r[2],
            "Industry": _r[3],
            "Avg Salary": f"${int(_r[4]):,}" if _r[4] else "N/A",
            "vs Industry Avg": "✅ Above avg" if (_r[4] and _r[4] > _benchmark) else "—",
        })

    mo.vstack([
        mo.md("## 🔍 Boston Area Hidden Gems"),
        mo.md("_Small companies (1–8 open roles) in Boston & Cambridge paying above industry average — active but under the radar._"),
        mo.ui.table(_table_data)
    ])


if __name__ == "__main__":
    app.run()
