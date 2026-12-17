import marimo as mo

app = mo.App(width="full")

# ── Cell 1: imports ──────────────────────────────────────────────────────────
@app.cell
def __():
    import marimo as mo
    import duckdb
    import json
    import os
    import html as html_mod
    from collections import Counter
    from dotenv import load_dotenv
    load_dotenv()
    DB_PATH = "db/database.duckdb"

    def get_con():
        return duckdb.connect(DB_PATH, read_only=True)

    try:
        from openai import OpenAI
        openrouter_client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY", ""),
        )
    except Exception:
        openrouter_client = None

    return Counter, html_mod, get_con, json, mo, openrouter_client

# ── Cell 2: data queries — runs ONCE, never re-executes on user input ────────
@app.cell
def __(Counter, html_mod, get_con, json, mo, openrouter_client):
    _con = get_con()

    # ── KPIs ────────────────────────────────────────────────────────────────
    _kpi = {
        "companies": _con.execute("SELECT COUNT(DISTINCT company_name) FROM companies").fetchone()[0],
        "postings":  _con.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0],
        "funded":    _con.execute("SELECT COUNT(*) FROM crunchbase_companies").fetchone()[0],
        "yc":        _con.execute("SELECT COUNT(*) FROM yc_companies").fetchone()[0],
    }

    # ── Industry breakdown ───────────────────────────────────────────────────
    _ind = [
        {"name": r[0], "postings": r[1], "companies": r[2]}
        for r in _con.execute("""
            SELECT category, COUNT(*) as p, COUNT(DISTINCT company_name) as c
            FROM job_postings GROUP BY category ORDER BY p DESC LIMIT 12
        """).fetchall()
    ]

    # ── City breakdown ───────────────────────────────────────────────────────
    _city = [
        {"name": r[0], "companies": r[1], "postings": r[2]}
        for r in _con.execute("""
            SELECT c.city, COUNT(DISTINCT c.company_name) as co, COUNT(j.job_id) as p
            FROM companies c JOIN job_postings j ON c.company_name = j.company_name
            GROUP BY c.city ORDER BY co DESC LIMIT 12
        """).fetchall()
    ]

    # ── Healthcare salary by city ────────────────────────────────────────────
    _sal = [
        {"city": r[0], "avg": int(r[1]) if r[1] else 0}
        for r in _con.execute("""
            SELECT city, ROUND(AVG(salary_min),0) FROM job_postings
            WHERE category='Healthcare & Nursing Jobs' AND salary_min > 0
            GROUP BY city ORDER BY 2 DESC LIMIT 10
        """).fetchall()
    ]

    # ── Healthcare companies ─────────────────────────────────────────────────
    _hc_rows = _con.execute("""
        SELECT c.company_name, c.city, COUNT(j.job_id) as r,
               ROUND(AVG(j.salary_min),0) as smin, ROUND(AVG(j.salary_max),0) as smax
        FROM companies c JOIN job_postings j ON c.company_name = j.company_name
        WHERE j.category = 'Healthcare & Nursing Jobs'
        GROUP BY c.company_name, c.city ORDER BY r DESC LIMIT 20
    """).fetchall()

    # ── Funding formatter ────────────────────────────────────────────────────
    def _fmtf(v):
        if not v or v in ('', '0'): return ""
        try:
            n = float(str(v).replace(",", ""))
            if n <= 0: return ""
            if n >= 1e9: return f"{n/1e9:.1f}B"
            if n >= 1e6: return f"{n/1e6:.1f}M"
            return f"{n/1e3:.0f}K"
        except: return ""

    def _rawf(v):
        if not v or v in ('', '0'): return 0
        try: return max(0.0, float(str(v).replace(",", "")))
        except: return 0

    # ── Funded companies ─────────────────────────────────────────────────────
    _funded_rows = _con.execute("""
        SELECT cb.company_name, cb.city, cb.market, cb.funding_total,
               cb.founded_year, cb.status,
               COALESCE(COUNT(j.job_id), 0) as roles
        FROM crunchbase_companies cb
        LEFT JOIN job_postings j ON LOWER(cb.company_name) = LOWER(j.company_name)
        GROUP BY cb.company_name, cb.city, cb.market, cb.funding_total,
                 cb.founded_year, cb.status
        ORDER BY roles DESC, cb.company_name LIMIT 100
    """).fetchall()

    _funded = [{
        "name":        r[0],
        "city":        r[1] or "",
        "market":      r[2] or "",
        "funding":     _fmtf(r[3]),
        "funding_raw": _rawf(r[3]),
        "founded":     r[4] or "",
        "status":      r[5] or "",
        "roles":       r[6],
    } for r in _funded_rows]

    _top_funded = sorted(
        [f for f in _funded if f["funding_raw"] > 0],
        key=lambda x: x["funding_raw"], reverse=True
    )[:10]

    # ── YC companies ────────────────────────────────────────────────────────
    _yc_rows = _con.execute("""
        SELECT yc.company_name, yc.city, yc.country, yc.industry, yc.batch_year,
               yc.team_size, yc.one_liner,
               COALESCE(COUNT(j.job_id), 0) as roles
        FROM yc_companies yc
        LEFT JOIN job_postings j ON LOWER(yc.company_name) = LOWER(j.company_name)
        GROUP BY yc.company_name, yc.city, yc.country, yc.industry,
                 yc.batch_year, yc.team_size, yc.one_liner
        ORDER BY roles DESC, yc.batch_year DESC LIMIT 100
    """).fetchall()

    _yc_ind_cnt  = Counter(r[3] for r in _yc_rows if r[3])
    _yc_ind_hire = Counter(r[3] for r in _yc_rows if r[3] and r[7] > 0)
    _yc_chart = [
        {"ind": k, "total": v, "hiring": _yc_ind_hire.get(k, 0)}
        for k, v in _yc_ind_cnt.most_common(8)
    ]

    _yc = [{
        "name":     r[0],
        "city":     r[1] or "",
        "country":  r[2] or "",
        "industry": r[3] or "",
        "batch":    r[4] or "",
        "team":     str(r[5]) if r[5] else "",
        "liner":    (r[6] or "")[:80],
        "roles":    r[7],
    } for r in _yc_rows]

    # ── Hidden gems ──────────────────────────────────────────────────────────
    _gems_rows = _con.execute("""
        SELECT c.company_name, c.city, COUNT(j.job_id) as roles,
               STRING_AGG(DISTINCT j.category, ', ') as industries,
               ROUND(AVG(j.salary_min), 0) as avg_salary
        FROM companies c JOIN job_postings j ON c.company_name = j.company_name
        WHERE LOWER(c.city) LIKE '%boston%' OR LOWER(c.city) LIKE '%cambridge%'
           OR LOWER(c.city) LIKE '%somerville%' OR LOWER(c.city) LIKE '%brookline%'
           OR LOWER(c.city) LIKE '%watertown%'
        GROUP BY c.company_name, c.city
        HAVING COUNT(j.job_id) BETWEEN 1 AND 8
        ORDER BY avg_salary DESC NULLS LAST LIMIT 20
    """).fetchall()

    _gems = [{
        "name":       r[0],
        "city":       r[1],
        "roles":      r[2],
        "industries": (r[3] or "")[:60],
        "salary":     int(r[4]) if r[4] else 0,
    } for r in _gems_rows]

    _con.close()

    # ── JSON payload for JS enhancement ─────────────────────────────────────
    _D = {
        "kpi":        _kpi,
        "ind":        _ind,
        "city":       _city,
        "sal":        _sal,
        "hc_chart":   [{"name": r[0][:30], "roles": r[2]} for r in _hc_rows[:15]],
        "top_funded": [{"name": f["name"][:22], "v": round(f["funding_raw"]/1e6, 1)} for f in _top_funded],
        "yc_chart":   _yc_chart,
        "funded":     _funded,
        "hc":         [{"name": r[0], "city": r[1], "roles": r[2],
                        "sal_min": int(r[3]) if r[3] else 0,
                        "sal_max": int(r[4]) if r[4] else 0} for r in _hc_rows],
        "yc":         _yc,
        "gems":       _gems,
    }

    # ── HTML helpers ─────────────────────────────────────────────────────────
    def _esc(s):
        return html_mod.escape(str(s)) if s is not None else ""

    def _bar(data, lk, vk, col="var(--blue)", fmtv=None):
        if not data:
            return "<p style='color:var(--mut);padding:16px'>No data</p>"
        mx = max((d.get(vk) or 0) for d in data) or 1
        fmt = fmtv or (lambda v: f"{v:,}")
        rows = []
        for d in data:
            label = _esc(str(d.get(lk, ""))[:32])
            val   = d.get(vk) or 0
            pct   = max(1, min(90, val / mx * 90))
            rows.append(
                f'<div style="display:flex;align-items:center;gap:8px;margin:4px 0">'
                f'<div style="width:138px;font-size:12px;color:var(--mut);text-align:right;'
                f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex-shrink:0">{label}</div>'
                f'<div style="flex:1;height:18px;background:var(--line);border-radius:3px;overflow:hidden">'
                f'<div style="width:{pct:.0f}%;height:100%;background:{col};min-width:3px"></div>'
                f'</div>'
                f'<div style="width:70px;font-size:12px;font-weight:600;color:var(--ink)">'
                f'{_esc(fmt(val))}</div>'
                f'</div>'
            )
        return "\n".join(rows)

    def _status_tag(v, r=None):
        v = (v or "operating").lower()
        cfg = {"operating": ("tag-g","operating"), "acquired": ("tag-v","acquired"), "closed": ("tag-r","closed")}
        cls, label = cfg.get(v, ("tag", v))
        return f'<span class="tag {cls}">{_esc(label)}</span>'

    def _hire_tag(v, r=None):
        n = v or 0
        if n > 0:
            return f'<span class="tag tag-g">✓ {n} role{"s" if n != 1 else ""}</span>'
        return '<span style="color:var(--mut)">—</span>'

    def _tbl(rows, cols, limit=75):
        if not rows:
            return "<p style='color:var(--mut);padding:20px'>No data</p>"
        hd_parts = []
        for c in cols:
            _cls = ' class="r"' if c.get("r") else ""
            hd_parts.append(f'<th{_cls}>{_esc(c["h"])}</th>')
        hd = "".join(hd_parts)
        bd = ""
        for row in rows[:limit]:
            bd += "<tr>"
            for c in cols:
                _cls = ' class="r"' if c.get("r") else ""
                v = row.get(c["k"])
                cell = c["fmt"](v, row) if "fmt" in c else _esc(str(v) if v is not None else "—")
                bd += f"<td{_cls}>{cell}</td>"
            bd += "</tr>"
        return f'<div class="tbl-wrap"><table><thead><tr>{hd}</tr></thead><tbody>{bd}</tbody></table></div>'

    # ── Charts ───────────────────────────────────────────────────────────────
    _chart_ind       = _bar(_ind,           "name", "postings",    "var(--blue)",   lambda v: f"{v:,} jobs")
    _chart_ind_co    = _bar(_ind,           "name", "companies",   "var(--teal)",   lambda v: f"{v:,} cos")
    _chart_city_co   = _bar(_city,          "name", "companies",   "var(--teal)",   lambda v: f"{v:,} cos")
    _chart_city_post = _bar(_city,          "name", "postings",    "var(--violet)", lambda v: f"{v:,} jobs")
    _chart_sal       = _bar(_sal,           "city", "avg",         "var(--amber)",  lambda v: f"${v//1000}k")
    _chart_fund      = _bar(_top_funded,    "name", "funding_raw", "var(--violet)", lambda v: f"${v/1e6:.1f}M")
    _chart_hc        = _bar(_D["hc_chart"], "name", "roles",       "var(--teal)",   lambda v: f"{v:,} roles")
    _chart_yc        = _bar(_yc_chart,      "ind",  "total",       "var(--blue)",   lambda v: f"{v:,}")
    _chart_gem       = _bar(_gems,          "name", "salary",      "var(--blue)",   lambda v: f"${v//1000}k" if v else "—")

    # ── Tables ───────────────────────────────────────────────────────────────
    _tbl_funded = _tbl(_funded, [
        {"h": "Company",  "k": "name"},
        {"h": "City",     "k": "city"},
        {"h": "Market",   "k": "market"},
        {"h": "Funding",  "k": "funding",  "r": True},
        {"h": "Founded",  "k": "founded",  "r": True},
        {"h": "Status",   "k": "status",   "fmt": _status_tag},
        {"h": "Hiring",   "k": "roles",    "r": True, "fmt": _hire_tag},
    ])
    _tbl_yc = _tbl(_yc, [
        {"h": "Company",      "k": "name"},
        {"h": "City",         "k": "city"},
        {"h": "Industry",     "k": "industry"},
        {"h": "Batch",        "k": "batch",   "r": True},
        {"h": "Team",         "k": "team",    "r": True},
        {"h": "What they do", "k": "liner"},
        {"h": "Hiring",       "k": "roles",   "r": True, "fmt": _hire_tag},
    ])
    _tbl_gems = _tbl(_gems, [
        {"h": "Company",    "k": "name"},
        {"h": "City",       "k": "city"},
        {"h": "Roles",      "k": "roles",    "r": True},
        {"h": "Industries", "k": "industries"},
        {"h": "Avg salary", "k": "salary",   "r": True,
         "fmt": lambda v, r: f"${int(v):,}" if v else "—"},
    ])
    _tbl_hc = _tbl(
        [{"name": r[0], "city": r[1], "roles": r[2],
          "sal_min": int(r[3]) if r[3] else 0,
          "sal_max": int(r[4]) if r[4] else 0} for r in _hc_rows],
        [
            {"h": "Company",  "k": "name"},
            {"h": "City",     "k": "city"},
            {"h": "Roles",    "k": "roles",   "r": True},
            {"h": "Sal min",  "k": "sal_min", "r": True,
             "fmt": lambda v, r: f"${int(v):,}" if v else "—"},
            {"h": "Sal max",  "k": "sal_max", "r": True,
             "fmt": lambda v, r: f"${int(v):,}" if v else "—"},
        ]
    )

    # ── Match categories (precomputed, CSS-driven) ───────────────────────────
    _mpool = []
    for _r in _funded[:100]:
        _mpool.append({"src": "Funded", **_r, "liner": "", "industries": ""})
    for _r in _yc[:80]:
        _mpool.append({"src": "YC", **_r, "market": "", "industries": ""})
    for _r in _gems:
        _mpool.append({"src": "Gem", **_r, "market": "", "liner": ""})

    _mcat_def = [
        ("Healthtech",   ["health","medical","biotech","pharma","clinical","therapeutics","wellness"]),
        ("Fintech",      ["finance","financial","fintech","payments","banking","insurance","credit"]),
        ("AI & Data",    ["ai","machine","data","analytics","automation","intelligence","ml"]),
        ("Software",     ["software","saas","cloud","security","platform","devops","infrastructure"]),
        ("Sales & Mktg", ["sales","marketing","growth","revenue","advertising","media"]),
    ]
    _mcats = {}
    for _cname, _kws in _mcat_def:
        _hits = []
        for _r in _mpool:
            _text = " ".join([_r.get("market","") or "", _r.get("industry","") or "",
                              _r.get("liner","") or "", _r.get("industries","") or "",
                              _r.get("name","") or ""]).lower()
            if any(_kw in _text for _kw in _kws):
                _hits.append(_r)
        _hits.sort(key=lambda x: (-x.get("roles",0), x["name"]))
        _mcats[_cname] = _hits[:8]

    def _city_key(city):
        c = (city or "").lower()
        for k in ["boston","cambridge","waltham","somerville"]:
            if k in c: return k
        return "other"

    def _match_cards(companies):
        if not companies:
            return "<p style='color:var(--mut);padding:16px'>No matches found</p>"
        cards = []
        for c in companies:
            src = c.get("src","")
            src_cls = {"Funded":"tag-v","YC":"tag-a","Gem":"tag-g"}.get(src,"tag")
            city = c.get("city","") or ""
            roles = c.get("roles",0) or 0
            desc = c.get("liner","") or c.get("market","") or c.get("industries","") or ""
            funding = c.get("funding","")
            ck      = _city_key(city)
            _loc    = _esc(city) if city else "Massachusetts"
            _desc_h = f'<div class="rc-meta">{_esc(desc[:60])}</div>' if desc else ""
            _fund_h = f'<div class="rc-meta">💰 ${_esc(funding)} raised</div>' if funding else ""
            _hire_h = f'<span class="tag tag-g">✓ {roles} role{"s" if roles!=1 else ""}</span>' if roles > 0 else ""
            cards.append(
                f'<div class="ma-rc" data-city="{ck}">'
                f'<div class="rc-name">{_esc(c["name"])}</div>'
                f'<div class="rc-loc">📍 {_loc}</div>'
                f'{_desc_h}{_fund_h}'
                f'<div style="margin-top:8px">'
                f'<span class="tag {src_cls}">{_esc(src)}</span>'
                f'{_hire_h}'
                f'</div>'
                f'</div>'
            )
        return "\n".join(cards)

    _cat_ids   = ["c-he","c-fi","c-ai","c-sw","c-sm"]
    _cat_names = [n for n, _ in _mcat_def]
    _cat_inputs = "".join(
        f'<input type="radio" name="ma-cat" id="{cid}"{" checked" if i==0 else ""}>\n'
        for i, cid in enumerate(_cat_ids)
    )
    _cat_labels = "".join(
        f'<label for="{cid}" class="ma-catl">{_esc(cname)}</label>\n'
        for cname, cid in zip(_cat_names, _cat_ids)
    )
    _cat_panes = "".join(
        f'<div id="cp-{cid}" class="ma-catpane"><div class="ma-res">{_match_cards(_mcats[cname])}</div></div>\n'
        for cname, cid in zip(_cat_names, _cat_ids)
    )
    _cat_css = "".join(
        f"#{cid}:checked~#cp-{cid}{{display:block;}}"
        f"#{cid}:checked~.ma-catbar label[for='{cid}']{{background:var(--blue);color:#fff;}}"
        for cid in _cat_ids
    )

    # ── City filter (CSS-driven, siblings of cat panes) ───────────────────────
    _city_defs = [("city-all","All MA"), ("city-bo","Boston"),
                  ("city-ca","Cambridge"), ("city-wa","Waltham")]
    _city_inputs = "".join(
        f'<input type="radio" name="ma-city" id="{cid}"{" checked" if i==0 else ""}>\n'
        for i, (cid, _) in enumerate(_city_defs)
    )
    _city_labels = "".join(
        f'<label for="{cid}" class="ma-catl">{_esc(cname)}</label>\n'
        for cid, cname in _city_defs
    )
    _city_css = (
        "#city-all:checked~.ma-citybar label[for='city-all'],"
        "#city-bo:checked~.ma-citybar label[for='city-bo'],"
        "#city-ca:checked~.ma-citybar label[for='city-ca'],"
        "#city-wa:checked~.ma-citybar label[for='city-wa']"
        "{background:var(--teal);color:#fff;}"
        "#city-bo:checked~.ma-catpane .ma-rc:not([data-city='boston']){display:none!important;}"
        "#city-ca:checked~.ma-catpane .ma-rc:not([data-city='cambridge']){display:none!important;}"
        "#city-wa:checked~.ma-catpane .ma-rc:not([data-city='waltham']){display:none!important;}"
    )

    # ── KPI HTML (static, always visible) ────────────────────────────────────
    _kpi_html = "".join(
        f'<div class="ma-kpi" style="--kc:{c}">'
        f'<div class="kpi-l">{label}</div>'
        f'<div class="kpi-n">{_D["kpi"][key]:,}</div>'
        f'<div class="kpi-d">{desc}</div>'
        f'</div>'
        for label, key, c, desc in [
            ("MA companies hiring","companies","var(--blue)",   "Active on Adzuna"),
            ("Funded companies",   "funded",   "var(--violet)", "VC-backed startups"),
            ("Live job postings",  "postings", "var(--teal)",   "Via Adzuna API"),
            ("YC startups",        "yc",       "var(--amber)",  "Y Combinator alumni"),
        ]
    )

    # ── Python-side match function (used by cell 3) ──────────────────────────
    def run_match_py(query, funded_data, yc_data, gems_data):
        """Keyword match across all company pools. Returns top 12 results."""
        if not query or not query.strip():
            return []
        SYN = {
            "health":   ["health","healthcare","healthtech","medical","clinical","patient","nursing","biotech","pharma"],
            "fintech":  ["fintech","finance","financial","payments","banking","insurance","crypto","mortgage","credit"],
            "ai":       ["ai","agents","ml","machine learning","automation","llm","automate","data","analytics"],
            "software": ["software","saas","b2b","cloud","security","devops","platform","api","infrastructure"],
            "robotics": ["robot","robotics","hardware","manufacturing","industrial","energy","sensors"],
            "consumer": ["consumer","retail","media","games","social","video","content","edtech","education"],
            "sales":    ["sales","marketing","gtm","revenue","growth"],
        }
        STOP = set("i am a an the and or in at to for of on with my me looking interested graduating major startup company companies funded small boston ma massachusetts want work job jobs role roles".split())
        MCITIES = ["boston","cambridge","waltham","somerville","lowell","worcester","lexington","bedford"]
        q_lower = query.lower()
        toks = [t for t in q_lower.split() if t and t not in STOP and len(t) > 2]
        groups = [g for g, syns in SYN.items() if any(t == g or t in syns for t in toks)]
        want_cities = [c for c in MCITIES if c in q_lower]

        pool = []
        for r in funded_data:
            pool.append({"src":"Funded","name":r["name"],"city":r["city"],"roles":r["roles"],
                         "market":r.get("market",""),"funding":r.get("funding",""),
                         "text":f"{r['name']} {r['city']} {r['market']}".lower()})
        for r in yc_data:
            pool.append({"src":"YC","name":r["name"],"city":r["city"],"roles":r["roles"],
                         "industry":r.get("industry",""),"liner":r.get("liner",""),
                         "text":f"{r['name']} {r['city']} {r['industry']} {r['liner']}".lower()})
        for r in gems_data:
            pool.append({"src":"Gem","name":r["name"],"city":r["city"],"roles":r["roles"],
                         "industries":r.get("industries",""),"salary":r.get("salary",0),
                         "text":f"{r['name']} {r['city']} {r['industries']}".lower()})

        results = []
        for c in pool:
            score = 0; why = []
            for t in toks:
                if t in c["text"]:
                    score += 2; why.append(t)
            for g in groups:
                if any(w in c["text"] for w in SYN[g]):
                    score += 3; why.append(g)
            for city in want_cities:
                if city in (c.get("city","") or "").lower():
                    score += 2; why.append(city)
            if score > 0:
                r_count = c.get("roles",0) or 0
                if r_count:
                    score += 1 + min(r_count,10)/10; why.append("hiring now")
                results.append({**c,"score":score,"why":list(set(why))})
        results.sort(key=lambda x: -x["score"])
        return results[:12]

    # ── AI-enhanced match — DeepSeek extracts filters, Python scores ─────────
    def run_match_ai(query, funded_data, yc_data, gems_data):
        """Call DeepSeek to extract keywords/city/industry/summary, then score."""
        if not query or not query.strip():
            return [], ""
        if openrouter_client is None:
            return run_match_py(query, funded_data, yc_data, gems_data), ""
        import json as _jl
        ai_summary = ""
        try:
            resp = openrouter_client.chat.completions.create(
                model="deepseek/deepseek-v4.1-flash-1017",
                messages=[{"role": "user", "content": (
                    "Extract search filters from this person's description "
                    "and return ONLY valid JSON with no extra text:\n"
                    "{\n"
                    '  "keywords": ["relevant", "industry", "keywords"],\n'
                    '  "city": "city name or null",\n'
                    '  "industry": "industry category or null",\n'
                    '  "funding_stage": "seed/series_a/series_b/series_c or null",\n'
                    '  "job_role": "job title or function or null",\n'
                    '  "summary": "one sentence: what kind of MA company fits them"\n'
                    "}\n"
                    f"Person's description: \"{query.strip()}\""
                )}],
                temperature=0,
            )
            raw = resp.choices[0].message.content.strip()
            # Strip markdown code fences if the model wrapped the JSON
            if raw.startswith("```"):
                parts = raw.split("```")
                raw = parts[1] if len(parts) > 1 else raw
                if raw.startswith("json"):
                    raw = raw[4:].strip()
            filters = _jl.loads(raw)
            ai_summary     = filters.get("summary", "") or ""
            extra_kws      = [k.lower() for k in (filters.get("keywords") or [])]
            city_hint      = (filters.get("city")          or "").lower()
            ind_hint       = (filters.get("industry")      or "").lower()
            funding_stage  = (filters.get("funding_stage") or "").lower().replace(" ", "_")
            job_role       = (filters.get("job_role")      or "").lower()
        except Exception:
            # API unavailable or parse error — fall back to plain keyword match
            return run_match_py(query, funded_data, yc_data, gems_data), ""
        # Augment the original query with AI-extracted terms before scoring
        aug = query + " " + " ".join(extra_kws)
        if city_hint:    aug += " " + city_hint
        if ind_hint:     aug += " " + ind_hint
        if job_role:     aug += " " + job_role
        results = run_match_py(aug, funded_data, yc_data, gems_data)
        # Boost companies matching the requested funding stage
        stage_ranges = {
            "seed":     (0,    2e6),
            "series_a": (2e6,  15e6),
            "series_b": (15e6, 50e6),
            "series_c": (50e6, float("inf")),
        }
        if funding_stage in stage_ranges:
            lo, hi = stage_ranges[funding_stage]
            for r in results:
                fr = r.get("funding_raw", 0) or 0
                if lo <= fr < hi:
                    r["score"] += 3
        # Boost companies where job role keywords appear in their text
        if job_role:
            role_toks = [t for t in job_role.split() if len(t) > 2]
            for r in results:
                if any(t in r.get("text", "") for t in role_toks):
                    r["score"] += 2
        results.sort(key=lambda x: -x["score"])
        return results[:12], ai_summary

    # Marimo won't export underscore-prefixed names across cells — alias everything
    kpi_html       = _kpi_html
    chart_ind      = _chart_ind
    chart_ind_co   = _chart_ind_co
    chart_city_co  = _chart_city_co
    chart_city_post= _chart_city_post
    chart_sal      = _chart_sal
    chart_fund     = _chart_fund
    chart_hc       = _chart_hc
    chart_yc       = _chart_yc
    chart_gem      = _chart_gem
    tbl_funded     = _tbl_funded
    tbl_yc         = _tbl_yc
    tbl_gems       = _tbl_gems
    tbl_hc         = _tbl_hc
    cat_css        = _cat_css
    cat_inputs     = _cat_inputs
    cat_labels     = _cat_labels
    cat_panes      = _cat_panes
    city_inputs    = _city_inputs
    city_labels    = _city_labels
    city_css       = _city_css
    dj             = json.dumps(_D)
    funded         = _funded
    yc             = _yc
    gems           = _gems

    return (mo, kpi_html, chart_ind, chart_ind_co, chart_city_co, chart_city_post,
            chart_sal, chart_fund, chart_hc, chart_yc, chart_gem,
            tbl_funded, tbl_yc, tbl_gems, tbl_hc,
            cat_css, cat_inputs, cat_labels, cat_panes,
            city_inputs, city_labels, city_css,
            dj, funded, yc, gems, run_match_py, run_match_ai)

# ── Cell 3: match text area (value read in cell 4) ───────────────────────────
@app.cell
def __(mo):
    match_input = mo.ui.text_area(
        placeholder="e.g. Looking for a healthtech startup with Series A funding hiring for a sales executive in Boston",
        rows=3,
    )
    return (match_input,)

# ── Cell 4: read text area value + render full SPA ───────────────────────────
@app.cell
def __(kpi_html, chart_ind, chart_ind_co, chart_city_co, chart_city_post,
       chart_sal, chart_fund, chart_hc, chart_yc, chart_gem,
       tbl_funded, tbl_yc, tbl_gems, tbl_hc,
       cat_css, cat_inputs, cat_labels, cat_panes,
       city_inputs, city_labels, city_css,
       funded, yc, gems, run_match_ai, run_match_py,
       match_input, mo):

    import html as _hm

    def _e(s): return _hm.escape(str(s)) if s else ""

    # Run match whenever there is a query (Marimo re-runs this cell on input change)
    _match_res_html = ""
    _q = match_input.value.strip()
    _searched = len(_q) >= 3
    if _searched:
        try:
            # Use AI only when query is a real sentence; keyword match for short queries
            if len(_q) >= 15:
                _results, _ai_summary = run_match_ai(_q, funded, yc, gems)
            else:
                _results, _ai_summary = run_match_py(_q, funded, yc, gems), ""
        except Exception as _search_err:
            _results = []
            _ai_summary = ""
            _match_res_html = f"<p style='color:red;margin-top:14px'>Search error: {str(_search_err)[:200]}</p>"
        if _results and not _match_res_html:
            def _rc(c):
                src = c.get("src","")
                sc = {"Funded":"tag-v","YC":"tag-a","Gem":"tag-g"}.get(src,"tag")
                city = c.get("city","") or ""
                roles = c.get("roles",0) or 0
                desc = c.get("liner","") or c.get("market","") or c.get("industries","") or ""
                funding = c.get("funding","")
                _dh = f'<div class="rc-meta">{_e(desc[:60])}</div>' if desc else ""
                _fh = f'<div class="rc-meta">💰 ${_e(funding)} raised</div>' if funding else ""
                _hh = f'<span class="tag tag-g">✓ {roles} role{"s" if roles!=1 else ""}</span>' if roles>0 else ""
                why_tags = "".join(f'<span class="tag">{_e(w)}</span>' for w in c.get("why",[])[:3])
                return (f'<div class="ma-rc"><div class="rc-name">{_e(c["name"])}</div>'
                        f'<div class="rc-loc">📍 {_e(city) if city else "Massachusetts"}</div>'
                        f'{_dh}{_fh}<div style="margin-top:8px">'
                        f'<span class="tag {sc}">{_e(src)}</span>{_hh}{why_tags}</div></div>')
            _summary_html = (
                f'<p style="color:var(--blue);font-size:14px;font-weight:600;margin:14px 0 4px">'
                f'✦ {_e(_ai_summary)}</p>'
            ) if _ai_summary else ""
            _count_html = (
                f'<p style="color:var(--mut);font-size:13px;margin:0 0 10px">'
                f'{len(_results)} best matches for &ldquo;{_e(_q)}&rdquo;</p>'
            )
            _match_res_html = (
                _summary_html + _count_html +
                f'<div class="ma-res">{"".join(_rc(r) for r in _results)}</div>'
            )
        elif not _match_res_html:
            _match_res_html = (
                f"<p style='color:var(--mut);margin-top:14px'>No matches for "
                f"&ldquo;{_e(_q)}&rdquo;. Try: healthtech, fintech, AI, software, sales, Boston.</p>"
            )

    # Find My Match is the default landing tab (per class feedback)
    _t_ov = ""
    _t_ma = "checked"

    # ── Full SPA render ──────────────────────────────────────────────────────
    mo.Html(f"""
<style>
.ma{{
  --bg:#f6f7fb;--card:#fff;--ink:#0f172a;--mut:#64748b;--line:#e2e8f0;
  --blue:#2563eb;--teal:#0d9488;--violet:#7c3aed;--amber:#d97706;
  --green:#16a34a;--soft:#eef2ff;
  --sh:0 1px 2px rgba(15,23,42,.06),0 4px 16px rgba(15,23,42,.04);
  font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
  background:var(--bg);color:var(--ink);min-height:60vh;
}}
.ma,.ma *{{box-sizing:border-box;margin:0;}}
.ma.dark{{
  --bg:#0b1020;--card:#131a2e;--ink:#e8ecf8;--mut:#93a0bd;
  --line:#24304d;--soft:#1b2547;--sh:none;
}}
@media(prefers-color-scheme:dark){{
  .ma:not(.light){{
    --bg:#0b1020;--card:#131a2e;--ink:#e8ecf8;--mut:#93a0bd;
    --line:#24304d;--soft:#1b2547;--sh:none;
  }}
}}
.ma>input[type=radio]{{position:absolute;opacity:0;pointer-events:none;width:0;height:0;}}
.ma-view{{display:none;padding:20px 0 60px;}}
#v-overview{{display:block;}}
#t-ov:checked~main #v-overview{{display:block;}}
#t-ma:checked~main #v-match{{display:block;}}
#t-fu:checked~main #v-funded{{display:block;}}
#t-yc:checked~main #v-yc{{display:block;}}
#t-ge:checked~main #v-gems{{display:block;}}
#t-ma:checked~main #v-overview,
#t-fu:checked~main #v-overview,
#t-yc:checked~main #v-overview,
#t-ge:checked~main #v-overview{{display:none;}}
#t-ov:checked~header label[for="t-ov"],
#t-ma:checked~header label[for="t-ma"],
#t-fu:checked~header label[for="t-fu"],
#t-yc:checked~header label[for="t-yc"],
#t-ge:checked~header label[for="t-ge"]{{background:var(--blue);color:#fff;}}
.ma header{{
  position:sticky;top:0;z-index:50;
  background:color-mix(in srgb,var(--bg) 88%,transparent);
  backdrop-filter:blur(10px);border-bottom:1px solid var(--line);
  margin:-8px -16px 0 -16px;
}}
.ma-bar{{padding:10px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap;}}
.ma-brand{{display:flex;gap:9px;align-items:center;font-weight:700;font-size:15px;}}
.ma-logo{{width:34px;height:34px;border-radius:9px;flex-shrink:0;
  background:linear-gradient(135deg,var(--blue),var(--violet));
  display:grid;place-items:center;color:#fff;font-size:13px;font-weight:800;}}
.ma-brand small{{display:block;font-weight:400;color:var(--mut);font-size:12px;}}
.ma-nav{{display:flex;gap:3px;flex-wrap:wrap;margin-left:auto;}}
.ma-nav label{{padding:7px 13px;border-radius:8px;color:var(--mut);
  font-weight:600;font-size:14px;cursor:pointer;transition:background .12s,color .12s;}}
.ma-nav label:hover{{color:var(--ink);background:var(--soft)}}
.ma-h1{{font-size:28px;font-weight:750;letter-spacing:-.02em;margin:28px 0 4px;}}
.ma-sub{{color:var(--mut);font-size:14px;margin:0 0 20px;}}
.ma-kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:20px;}}
.ma-kpi{{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:18px 20px;box-shadow:var(--sh);position:relative;overflow:hidden;}}
.ma-kpi::before{{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:var(--kc,var(--blue));}}
.kpi-l{{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--mut);font-weight:600;}}
.kpi-n{{font-size:34px;font-weight:750;letter-spacing:-.02em;margin:4px 0 2px;line-height:1;}}
.kpi-d{{font-size:13px;color:var(--mut);}}
.ma-charts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px;margin-top:14px;}}
.ma-cc{{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:18px 18px 14px;box-shadow:var(--sh);}}
.ma-cchd{{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:12px;flex-wrap:wrap;}}
.ma-cchd b{{font-size:15px;}}
.ma-cchd span{{color:var(--mut);font-size:13px;display:block;}}
.tbl-wrap{{overflow:auto;max-height:580px;border:1px solid var(--line);border-radius:12px;}}
.ma table{{border-collapse:collapse;width:100%;font-size:14px;background:var(--card);}}
.ma thead th{{position:sticky;top:0;background:var(--card);text-align:left;
  padding:10px 12px;border-bottom:1px solid var(--line);
  color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em;white-space:nowrap;}}
.ma tbody td{{padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top;color:var(--ink);}}
.ma tbody tr:last-child td{{border-bottom:none;}}
.ma tbody tr:hover td{{background:var(--soft);}}
.ma td.r,.ma th.r{{text-align:right;}}
.tag{{display:inline-block;font-size:11px;font-weight:650;padding:2px 8px;border-radius:99px;
  background:var(--soft);color:var(--blue);margin:2px 2px 0 0;}}
.tag-g{{background:#dcfce7;color:#166534;}}
.tag-v{{background:#ede9fe;color:#6d28d9;}}
.tag-a{{background:#fef3c7;color:#92400e;}}
.tag-r{{background:#fee2e2;color:#991b1b;}}
.ma.dark .tag-g{{background:#14532d;color:#bbf7d0;}}
.ma.dark .tag-v{{background:#3b1a73;color:#ddd6fe;}}
.ma.dark .tag-a{{background:#5b3a07;color:#fde68a;}}
#v-match input[type=radio]{{position:absolute;opacity:0;pointer-events:none;width:0;height:0;}}
.ma-catbar{{display:flex;gap:6px;flex-wrap:wrap;margin:16px 0 10px;}}
.ma-catl{{padding:7px 14px;border-radius:8px;border:1px solid var(--line);
  color:var(--mut);font-size:13px;font-weight:600;cursor:pointer;
  transition:background .12s,color .12s;background:var(--card);}}
.ma-catl:hover{{border-color:var(--blue);color:var(--blue);}}
.ma-catpane{{display:none;}}
.ma-citybar{{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 10px;}}
{cat_css}
{city_css}
.ma-res{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin-top:4px;}}
.ma-rc{{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:var(--card);box-shadow:var(--sh);}}
.ma-rc:hover{{box-shadow:0 4px 20px rgba(15,23,42,.12);}}
.rc-name{{font-size:15px;font-weight:700;margin:0 0 2px;}}
.rc-loc{{color:var(--mut);font-size:13px;margin-bottom:6px;}}
.rc-meta{{color:var(--mut);font-size:13px;margin-top:2px;}}
.ma-search-card{{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:20px;box-shadow:var(--sh);margin-top:28px;}}
.ma-search-card p{{font-weight:600;margin-bottom:10px;font-size:15px;}}
@media(max-width:640px){{
  .ma-charts{{grid-template-columns:1fr;}}
  .ma-kpis{{grid-template-columns:repeat(2,1fr);}}
  .ma-nav label{{padding:6px 9px;font-size:13px;}}
  .ma-h1{{font-size:22px;}}
}}
</style>

<div class="ma" id="maRoot">

<input type="radio" name="ma-tab" id="t-ov" {_t_ov}>
<input type="radio" name="ma-tab" id="t-ma" {_t_ma}>
<input type="radio" name="ma-tab" id="t-fu">
<input type="radio" name="ma-tab" id="t-yc">
<input type="radio" name="ma-tab" id="t-ge">

<header>
  <div class="ma-bar">
    <div class="ma-brand">
      <div class="ma-logo">MA</div>
      <div>MA Company Finder<small>Massachusetts startup intelligence</small></div>
    </div>
    <nav class="ma-nav">
      <label for="t-ov">Overview</label>
      <label for="t-ma">Find my match</label>
      <label for="t-fu">Funded</label>
      <label for="t-yc">YC startups</label>
      <label for="t-ge">Hidden gems</label>
    </nav>
  </div>
</header>

<main class="ma-main">

<div id="v-overview" class="ma-view">
  <h1 class="ma-h1">The Massachusetts hiring landscape</h1>
  <p class="ma-sub">Who is hiring, where, and how much they pay.</p>
  <div class="ma-kpis">{kpi_html}</div>
  <div class="ma-charts">
    <div class="ma-cc"><div class="ma-cchd"><div><b>Industries hiring</b><span>Top 12 · job postings</span></div></div><div>{chart_ind}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>Industries by companies</b><span>Unique employers per sector</span></div></div><div>{chart_ind_co}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>Top cities — companies</b><span>Unique employers</span></div></div><div>{chart_city_co}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>Top cities — job postings</b><span>Total live listings</span></div></div><div>{chart_city_post}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>Healthcare salaries by city</b><span>Average minimum salary</span></div></div><div>{chart_sal}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>Largest funding rounds</b><span>Top 10 VC-backed · $M</span></div></div><div>{chart_fund}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>Healthcare hiring leaders</b><span>Open roles per company</span></div></div><div>{chart_hc}</div></div>
    <div class="ma-cc"><div class="ma-cchd"><div><b>YC startups by industry</b><span>All in dataset</span></div></div><div>{chart_yc}</div></div>
  </div>
</div>

<div id="v-match" class="ma-view">
  <h1 class="ma-h1">Find the startup that fits you</h1>
  <p class="ma-sub">Describe what you're looking for — industry, funding stage, role, city — and see your best matches.</p>
  <div class="ma-search-card">
    {match_input}
    {_match_res_html}
  </div>
  <h2 style="font-size:17px;font-weight:600;margin:28px 0 6px">Or browse by category</h2>
  {cat_inputs}
  {city_inputs}
  <div class="ma-citybar">{city_labels}</div>
  <div class="ma-catbar">{cat_labels}</div>
  {cat_panes}
</div>

<div id="v-funded" class="ma-view">
  <h1 class="ma-h1">Funded MA companies</h1>
  <p class="ma-sub">1,969 VC-backed companies · 75 shown · hiring ones listed first.</p>
  {tbl_funded}
</div>

<div id="v-yc" class="ma-view">
  <h1 class="ma-h1">Y Combinator startups</h1>
  <p class="ma-sub">5,792 YC alumni · 75 shown · hiring ones listed first.</p>
  {tbl_yc}
</div>

<div id="v-gems" class="ma-view">
  <h1 class="ma-h1">Boston hidden gems</h1>
  <p class="ma-sub">Small companies with 1–8 open roles and above-average pay.</p>
  <div class="ma-charts" style="margin-bottom:16px">
    <div class="ma-cc" style="grid-column:1/-1">
      <div class="ma-cchd"><div><b>Avg salary at each gem company</b><span>Dollars per year</span></div></div>
      <div>{chart_gem}</div>
    </div>
  </div>
  {tbl_gems}
  <h2 style="font-size:18px;font-weight:700;margin:28px 0 8px">Healthcare &amp; nursing employers</h2>
  <p style="color:var(--mut);font-size:14px;margin:0 0 12px">Top 20 healthcare companies hiring in MA</p>
  {tbl_hc}
</div>

</main>
</div>
""")

if __name__ == "__main__":
    app.run()
