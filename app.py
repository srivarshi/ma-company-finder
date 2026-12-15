import marimo as mo

app = mo.App(width="full")

# ── Cell 1: imports ──────────────────────────────────────────────────────────
@app.cell
def __():
    import marimo as mo
    import duckdb
    import json
    import html as _html_mod
    from collections import Counter
    from dotenv import load_dotenv

    load_dotenv()
    DB_PATH = "db/database.duckdb"

    def get_con():
        return duckdb.connect(DB_PATH, read_only=True)

    return Counter, _html_mod, get_con, json, mo

# ── Cell 2: data + full SPA render ──────────────────────────────────────────
@app.cell
def __(_html_mod, Counter, get_con, json, mo):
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
        if not v or v in ('', '0'):
            return ""
        try:
            n = float(str(v).replace(",", ""))
            if n <= 0: return ""
            if n >= 1e9: return f"{n/1e9:.1f}B"
            if n >= 1e6: return f"{n/1e6:.1f}M"
            return f"{n/1e3:.0f}K"
        except:
            return ""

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

    # ── Assemble JSON payload ────────────────────────────────────────────────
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
    _dj = json.dumps(_D)

    # ════════════════════════════════════════════════════════════════════════
    # HELPER FUNCTIONS — pure Python → HTML strings (no JS needed)
    # ════════════════════════════════════════════════════════════════════════

    def _esc(s):
        return _html_mod.escape(str(s)) if s is not None else ""

    def _bar(data, lk, vk, col="var(--blue)", fmtv=None):
        """CSS horizontal bar chart — works without any JavaScript."""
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
        cfg = {
            "operating": ("tag-g", "operating"),
            "acquired":  ("tag-v", "acquired"),
            "closed":    ("tag-r", "closed"),
        }
        cls, label = cfg.get(v, ("tag", v))
        return f'<span class="tag {cls}">{_esc(label)}</span>'

    def _hire_tag(v, r=None):
        n = v or 0
        if n > 0:
            return f'<span class="tag tag-g">✓ {n} role{"s" if n != 1 else ""}</span>'
        return '<span style="color:var(--mut)">—</span>'

    def _money(v):
        return f"${int(v):,}" if v else "—"

    def _tbl(rows, cols, limit=75):
        """Static sortable HTML table — works without JavaScript."""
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
                if "fmt" in c:
                    cell = c["fmt"](v, row)
                else:
                    cell = _esc(str(v) if v is not None else "—")
                bd += f"<td{_cls}>{cell}</td>"
            bd += "</tr>"
        return (
            f'<div class="tbl-wrap">'
            f'<table><thead><tr>{hd}</tr></thead>'
            f'<tbody>{bd}</tbody></table></div>'
        )

    # ── Pre-generate chart HTML ──────────────────────────────────────────────
    _chart_ind       = _bar(_ind,                    "name",   "postings",    "var(--blue)",   lambda v: f"{v:,} jobs")
    _chart_ind_co    = _bar(_ind,                    "name",   "companies",   "var(--teal)",   lambda v: f"{v:,} cos")
    _chart_city_co   = _bar(_city,                   "name",   "companies",   "var(--teal)",   lambda v: f"{v:,} cos")
    _chart_city_post = _bar(_city,                   "name",   "postings",    "var(--violet)", lambda v: f"{v:,} jobs")
    _chart_sal       = _bar(_sal,                    "city",   "avg",         "var(--amber)",  lambda v: f"${v//1000}k")
    _chart_fund      = _bar(_top_funded,             "name",   "funding_raw", "var(--violet)", lambda v: f"${v/1e6:.1f}M")
    _chart_hc        = _bar(_D["hc_chart"],          "name",   "roles",       "var(--teal)",   lambda v: f"{v:,} roles")
    _chart_yc        = _bar(_yc_chart,               "ind",    "total",       "var(--blue)",   lambda v: f"{v:,}")
    _chart_gem       = _bar(_gems,                   "name",   "salary",      "var(--blue)",   lambda v: f"${v//1000}k" if v else "—")

    # ── Pre-generate table HTML ──────────────────────────────────────────────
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
            {"h": "Company",   "k": "name"},
            {"h": "City",      "k": "city"},
            {"h": "Roles",     "k": "roles",   "r": True},
            {"h": "Sal min",   "k": "sal_min", "r": True,
             "fmt": lambda v, r: f"${int(v):,}" if v else "—"},
            {"h": "Sal max",   "k": "sal_max", "r": True,
             "fmt": lambda v, r: f"${int(v):,}" if v else "—"},
        ]
    )

    # ── Pre-compute match categories ─────────────────────────────────────────
    _mpool = []
    for _r in _funded[:100]:
        _mpool.append({"src": "Funded", **_r, "liner": "", "industries": ""})
    for _r in _yc[:80]:
        _mpool.append({"src": "YC", **_r, "market": "", "industries": ""})
    for _r in _gems:
        _mpool.append({"src": "Gem", **_r, "market": "", "liner": ""})

    _mcat_def = [
        ("Healthtech",   ["health", "medical", "biotech", "pharma", "clinical", "therapeutics", "wellness"]),
        ("Fintech",      ["finance", "financial", "fintech", "payments", "banking", "insurance", "credit"]),
        ("AI & Data",    ["ai", "machine", "data", "analytics", "automation", "intelligence", "ml"]),
        ("Software",     ["software", "saas", "cloud", "security", "platform", "devops", "infrastructure"]),
        ("Sales & Mktg", ["sales", "marketing", "growth", "revenue", "advertising", "media"]),
    ]
    _mcats = {}
    for _cname, _kws in _mcat_def:
        _hits = []
        for _r in _mpool:
            _text = " ".join([
                _r.get("market","") or "",
                _r.get("industry","") or "",
                _r.get("liner","") or "",
                _r.get("industries","") or "",
                _r.get("name","") or "",
            ]).lower()
            if any(_kw in _text for _kw in _kws):
                _hits.append(_r)
        _hits.sort(key=lambda x: (-x.get("roles", 0), x["name"]))
        _mcats[_cname] = _hits[:8]

    def _match_cards(companies):
        if not companies:
            return "<p style='color:var(--mut);padding:16px'>No matches found</p>"
        cards = []
        for c in companies:
            src = c.get("src", "")
            src_cls = {"Funded": "tag-v", "YC": "tag-a", "Gem": "tag-g"}.get(src, "tag")
            city = c.get("city", "") or ""
            roles = c.get("roles", 0) or 0
            desc = c.get("liner","") or c.get("market","") or c.get("industries","") or ""
            desc = desc[:60]
            funding = c.get("funding", "")
            # Build optional fragments without backslash-in-fstring (Python 3.10 compat)
            _loc    = _esc(city) if city else "Massachusetts"
            _desc_h = f'<div class="rc-meta">{_esc(desc)}</div>' if desc else ""
            _fund_h = f'<div class="rc-meta">💰 ${_esc(funding)} raised</div>' if funding else ""
            _hire_h = f'<span class="tag tag-g">✓ {roles} role{"s" if roles != 1 else ""}</span>' if roles > 0 else ""
            cards.append(
                f'<div class="ma-rc">'
                f'<div class="rc-name">{_esc(c["name"])}</div>'
                f'<div class="rc-loc">📍 {_loc}</div>'
                f'{_desc_h}'
                f'{_fund_h}'
                f'<div style="margin-top:8px">'
                f'<span class="tag {src_cls}">{_esc(src)}</span>'
                f'{_hire_h}'
                f'</div>'
                f'</div>'
            )
        return "\n".join(cards)

    # Build category panes
    _cat_ids   = ["c-he", "c-fi", "c-ai", "c-sw", "c-sm"]
    _cat_names = [n for n, _ in _mcat_def]

    _cat_inputs = "".join(
        f'<input type="radio" name="ma-cat" id="{cid}"{" checked" if i == 0 else ""}>\n'
        for i, cid in enumerate(_cat_ids)
    )
    _cat_labels = "".join(
        f'<label for="{cid}" class="ma-catl">{_esc(cname)}</label>\n'
        for cname, cid in zip(_cat_names, _cat_ids)
    )
    _cat_panes = "".join(
        f'<div id="cp-{cid}" class="ma-catpane">'
        f'<div class="ma-res">{_match_cards(_mcats[cname])}</div>'
        f'</div>\n'
        for cname, cid in zip(_cat_names, _cat_ids)
    )
    # CSS for category selectors
    _cat_css = "".join(
        f"#{cid}:checked~#cp-{cid}{{display:block;}}"
        f"#{cid}:checked~.ma-catbar label[for='{cid}']{{background:var(--blue);color:#fff;}}"
        for cid in _cat_ids
    )

    # ── KPI HTML (static) ────────────────────────────────────────────────────
    _kpi_html = "".join(
        f'<div class="ma-kpi" style="--kc:{c}">'
        f'<div class="kpi-l">{label}</div>'
        f'<div class="kpi-n">{_D["kpi"][key]:,}</div>'
        f'<div class="kpi-d">{desc}</div>'
        f'</div>'
        for label, key, c, desc in [
            ("MA companies hiring", "companies", "var(--blue)",   "Active on Adzuna"),
            ("Funded companies",    "funded",    "var(--violet)", "VC-backed startups"),
            ("Live job postings",   "postings",  "var(--teal)",   "Via Adzuna API"),
            ("YC startups",         "yc",        "var(--amber)",  "Y Combinator alumni"),
        ]
    )

    # ════════════════════════════════════════════════════════════════════════
    # SPA HTML — tabs via CSS radio buttons, charts via CSS bars
    # ════════════════════════════════════════════════════════════════════════
    mo.Html(f"""
<style>
/* ── Design tokens ───────────────────────────────────────────────────────── */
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

/* ── Tab radio inputs: visually hidden ──────────────────────────────────── */
.ma>input[type=radio]{{
  position:absolute;opacity:0;pointer-events:none;width:0;height:0;
}}

/* ── Tab content: all hidden by default, except overview ────────────────── */
.ma-view{{display:none;padding:20px 0 60px;}}
#v-overview{{display:block;}}

/* Show the targeted view based on checked radio */
#t-ov:checked~main #v-overview{{display:block;}}
#t-ma:checked~main #v-match{{display:block;}}
#t-fu:checked~main #v-funded{{display:block;}}
#t-yc:checked~main #v-yc{{display:block;}}
#t-ge:checked~main #v-gems{{display:block;}}

/* Hide overview when another tab is selected */
#t-ma:checked~main #v-overview,
#t-fu:checked~main #v-overview,
#t-yc:checked~main #v-overview,
#t-ge:checked~main #v-overview{{display:none;}}

/* Active nav label highlight */
#t-ov:checked~header label[for="t-ov"],
#t-ma:checked~header label[for="t-ma"],
#t-fu:checked~header label[for="t-fu"],
#t-yc:checked~header label[for="t-yc"],
#t-ge:checked~header label[for="t-ge"]{{
  background:var(--blue);color:#fff;
}}

/* ── Header ─────────────────────────────────────────────────────────────── */
.ma header{{
  position:sticky;top:0;z-index:50;
  background:color-mix(in srgb,var(--bg) 88%,transparent);
  backdrop-filter:blur(10px);border-bottom:1px solid var(--line);
  margin:-8px -16px 0 -16px;
}}
.ma-bar{{padding:10px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap;}}
.ma-brand{{display:flex;gap:9px;align-items:center;font-weight:700;font-size:15px;color:inherit}}
.ma-logo{{
  width:34px;height:34px;border-radius:9px;flex-shrink:0;
  background:linear-gradient(135deg,var(--blue),var(--violet));
  display:grid;place-items:center;color:#fff;font-size:13px;font-weight:800;
}}
.ma-brand small{{display:block;font-weight:400;color:var(--mut);font-size:12px;}}
.ma-nav{{display:flex;gap:3px;flex-wrap:wrap;margin-left:auto;}}
.ma-nav label{{
  padding:7px 13px;border-radius:8px;color:var(--mut);
  font-weight:600;font-size:14px;cursor:pointer;
  transition:background .12s,color .12s;
}}
.ma-nav label:hover{{color:var(--ink);background:var(--soft)}}
.ma-theme{{
  border:1px solid var(--line);background:var(--card);color:var(--ink);
  border-radius:8px;padding:6px 10px;font-size:14px;cursor:pointer;
  transition:background .12s;margin-left:4px;
}}
.ma-theme:hover{{background:var(--soft)}}

/* ── Main content ───────────────────────────────────────────────────────── */
.ma-main{{padding:0 0 20px;}}
.ma-h1{{font-size:28px;font-weight:750;letter-spacing:-.02em;margin:28px 0 4px;}}
.ma-sub{{color:var(--mut);font-size:14px;margin:0 0 20px;}}

/* ── KPI cards ──────────────────────────────────────────────────────────── */
.ma-kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:20px;}}
.ma-kpi{{
  background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:18px 20px;box-shadow:var(--sh);position:relative;overflow:hidden;
}}
.ma-kpi::before{{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:var(--kc,var(--blue));}}
.kpi-l{{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--mut);font-weight:600;}}
.kpi-n{{font-size:34px;font-weight:750;letter-spacing:-.02em;margin:4px 0 2px;line-height:1;}}
.kpi-d{{font-size:13px;color:var(--mut);}}

/* ── Chart cards ────────────────────────────────────────────────────────── */
.ma-charts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px;margin-top:14px;}}
.ma-cc{{
  background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:18px 18px 14px;box-shadow:var(--sh);
}}
.ma-cchd{{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:12px;flex-wrap:wrap;}}
.ma-cchd b{{font-size:15px;}}
.ma-cchd span{{color:var(--mut);font-size:13px;display:block;}}
.chart-css{{overflow:hidden;}}

/* ── Tables ─────────────────────────────────────────────────────────────── */
.tbl-wrap{{overflow:auto;max-height:580px;border:1px solid var(--line);border-radius:12px;}}
.ma table{{border-collapse:collapse;width:100%;font-size:14px;background:var(--card);}}
.ma thead th{{
  position:sticky;top:0;background:var(--card);text-align:left;
  padding:10px 12px;border-bottom:1px solid var(--line);
  color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em;
  white-space:nowrap;user-select:none;
}}
.ma tbody td{{padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top;color:var(--ink);}}
.ma tbody tr:last-child td{{border-bottom:none;}}
.ma tbody tr:hover td{{background:var(--soft);}}
.ma td.r,.ma th.r{{text-align:right;}}

/* ── Tags ───────────────────────────────────────────────────────────────── */
.tag{{
  display:inline-block;font-size:11px;font-weight:650;
  padding:2px 8px;border-radius:99px;
  background:var(--soft);color:var(--blue);margin:2px 2px 0 0;
}}
.tag-g{{background:#dcfce7;color:#166534;}}
.tag-v{{background:#ede9fe;color:#6d28d9;}}
.tag-a{{background:#fef3c7;color:#92400e;}}
.tag-r{{background:#fee2e2;color:#991b1b;}}
.ma.dark .tag-g{{background:#14532d;color:#bbf7d0;}}
.ma.dark .tag-v{{background:#3b1a73;color:#ddd6fe;}}
.ma.dark .tag-a{{background:#5b3a07;color:#fde68a;}}

/* ── Match tab ──────────────────────────────────────────────────────────── */
.ma-scard{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px;box-shadow:var(--sh);}}
.ma-scard textarea{{
  width:100%;border:1px solid var(--line);background:var(--bg);color:var(--ink);
  border-radius:10px;padding:11px 13px;font:inherit;resize:vertical;
}}
.ma-scard textarea:focus{{outline:2px solid var(--blue);outline-offset:1px;}}
.ma-chips{{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0;}}
.ma-chip{{
  border:1px solid var(--line);background:var(--card);color:var(--ink);
  border-radius:99px;padding:5px 12px;font-size:13px;cursor:pointer;
  transition:border-color .12s,color .12s;
}}
.ma-chip:hover{{border-color:var(--blue);color:var(--blue);}}
.ma-btn{{
  background:var(--blue);color:#fff;border:0;border-radius:10px;
  padding:10px 20px;font:inherit;font-weight:650;cursor:pointer;
  transition:filter .12s;
}}
.ma-btn:hover{{filter:brightness(1.08);}}

/* ── Category tabs (inside match) ──────────────────────────────────────── */
.ma>input[type=radio].ma-cat-r{{
  position:absolute;opacity:0;pointer-events:none;width:0;height:0;
}}
#v-match input[type=radio]{{
  position:absolute;opacity:0;pointer-events:none;width:0;height:0;
}}
.ma-catbar{{display:flex;gap:6px;flex-wrap:wrap;margin:16px 0 10px;}}
.ma-catl{{
  padding:7px 14px;border-radius:8px;border:1px solid var(--line);
  color:var(--mut);font-size:13px;font-weight:600;cursor:pointer;
  transition:background .12s,color .12s,border-color .12s;background:var(--card);
}}
.ma-catl:hover{{border-color:var(--blue);color:var(--blue);}}
.ma-catpane{{display:none;}}
{_cat_css}

/* ── Result cards ───────────────────────────────────────────────────────── */
.ma-res{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin-top:4px;}}
.ma-rc{{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:var(--card);box-shadow:var(--sh);transition:box-shadow .15s;}}
.ma-rc:hover{{box-shadow:0 4px 20px rgba(15,23,42,.12);}}
.rc-name{{font-size:15px;font-weight:700;margin:0 0 2px;}}
.rc-loc{{color:var(--mut);font-size:13px;margin-bottom:6px;}}
.rc-meta{{color:var(--mut);font-size:13px;margin-top:2px;}}

/* ── Mobile ─────────────────────────────────────────────────────────────── */
@media(max-width:640px){{
  .ma-charts{{grid-template-columns:1fr;}}
  .ma-kpis{{grid-template-columns:repeat(2,1fr);}}
  .ma-nav label{{padding:6px 9px;font-size:13px;}}
  .ma-h1{{font-size:22px;}}
  .ma-cc{{padding:14px 12px 10px;}}
}}
</style>

<div class="ma" id="maRoot">

<!-- ── Tab radio inputs (must be direct children of .ma, before header & main) ── -->
<input type="radio" name="ma-tab" id="t-ov" checked>
<input type="radio" name="ma-tab" id="t-ma">
<input type="radio" name="ma-tab" id="t-fu">
<input type="radio" name="ma-tab" id="t-yc">
<input type="radio" name="ma-tab" id="t-ge">

<!-- ── Header ───────────────────────────────────────────────────────────── -->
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
    <button class="ma-theme" id="themeBtn" onclick="toggleDark()" title="Toggle dark mode">🌙</button>
  </div>
</header>

<!-- ── Main ─────────────────────────────────────────────────────────────── -->
<main class="ma-main">

<!-- ════ OVERVIEW ════════════════════════════════════════════════════════ -->
<div id="v-overview" class="ma-view">
  <h1 class="ma-h1">The Massachusetts hiring landscape</h1>
  <p class="ma-sub">Who is hiring, where, and how much they pay.</p>

  <!-- KPIs -->
  <div class="ma-kpis" id="kpiGrid">{_kpi_html}</div>

  <!-- Charts grid -->
  <div class="ma-charts">

    <!-- Industries by postings -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Industries hiring</b><span>Top 12 · job postings</span></div>
      </div>
      <div class="chart-css" id="chartInd">{_chart_ind}</div>
    </div>

    <!-- Industries by companies -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Industries by companies</b><span>Unique employers per sector</span></div>
      </div>
      <div class="chart-css" id="chartIndCo">{_chart_ind_co}</div>
    </div>

    <!-- Top cities by companies -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Top cities — companies</b><span>Unique employers</span></div>
      </div>
      <div class="chart-css" id="chartCityCo">{_chart_city_co}</div>
    </div>

    <!-- Top cities by postings -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Top cities — job postings</b><span>Total live listings</span></div>
      </div>
      <div class="chart-css" id="chartCityPost">{_chart_city_post}</div>
    </div>

    <!-- Healthcare salaries -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Healthcare salaries by city</b><span>Average minimum salary</span></div>
      </div>
      <div class="chart-css" id="chartSal">{_chart_sal}</div>
    </div>

    <!-- Largest funding rounds -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Largest funding rounds</b><span>Top 10 VC-backed companies · $M</span></div>
      </div>
      <div class="chart-css" id="chartFund">{_chart_fund}</div>
    </div>

    <!-- Healthcare hiring leaders -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Healthcare hiring leaders</b><span>Open roles per company</span></div>
      </div>
      <div class="chart-css" id="chartHC">{_chart_hc}</div>
    </div>

    <!-- YC by industry -->
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>YC startups by industry</b><span>All in dataset</span></div>
      </div>
      <div class="chart-css" id="chartYC">{_chart_yc}</div>
    </div>

  </div><!-- /ma-charts -->
</div><!-- /v-overview -->

<!-- ════ MATCH ════════════════════════════════════════════════════════════ -->
<div id="v-match" class="ma-view">
  <h1 class="ma-h1">Find the startup that fits you</h1>
  <p class="ma-sub">Browse by interest category, or use the AI search below.</p>

  <!-- Category radio inputs (inside v-match, siblings of catbar & panes) -->
  {_cat_inputs}

  <!-- Category labels -->
  <div class="ma-catbar">
    {_cat_labels}
  </div>

  <!-- Category result panes -->
  {_cat_panes}

  <!-- JS-enhanced free-text search (shown as enhancement if JS loads) -->
  <div class="ma-scard" style="margin-top:28px">
    <p style="font-weight:600;margin-bottom:10px">Or search by description</p>
    <textarea id="matchQ" rows="3" placeholder="e.g. I am a data analytics major at Babson interested in healthtech or fintech, looking for a funded startup in Boston"></textarea>
    <div class="ma-chips" id="matchChips"></div>
    <button class="ma-btn" onclick="runMatch()">Find my matches</button>
    <div id="matchRes"></div>
  </div>
</div>

<!-- ════ FUNDED ═══════════════════════════════════════════════════════════ -->
<div id="v-funded" class="ma-view">
  <h1 class="ma-h1">Funded MA companies</h1>
  <p class="ma-sub">1,969 VC-backed companies · 75 shown · hiring ones listed first.</p>
  <div id="tFunded">{_tbl_funded}</div>
</div>

<!-- ════ YC ═══════════════════════════════════════════════════════════════ -->
<div id="v-yc" class="ma-view">
  <h1 class="ma-h1">Y Combinator startups</h1>
  <p class="ma-sub">5,792 YC alumni in the dataset · 75 shown · hiring ones listed first.</p>
  <div id="tYC">{_tbl_yc}</div>
</div>

<!-- ════ GEMS ══════════════════════════════════════════════════════════════ -->
<div id="v-gems" class="ma-view">
  <h1 class="ma-h1">Boston hidden gems</h1>
  <p class="ma-sub">Small companies with 1–8 open roles and above-average pay — less competition, great upside.</p>

  <div class="ma-charts" style="margin-bottom:16px">
    <div class="ma-cc" style="grid-column:1/-1">
      <div class="ma-cchd">
        <div><b>Avg salary at each gem company</b><span>Dollars per year</span></div>
      </div>
      <div class="chart-css" id="chartGem">{_chart_gem}</div>
    </div>
  </div>

  <div id="tGems">{_tbl_gems}</div>

  <h2 style="font-size:18px;font-weight:700;margin:28px 0 8px">Healthcare &amp; nursing employers</h2>
  <p style="color:var(--mut);font-size:14px;margin:0 0 12px">Top 20 healthcare companies hiring in MA</p>
  <div id="tHC">{_tbl_hc}</div>
</div>

</main>
</div><!-- /ma -->

<script>
/* ── JavaScript enhancement — if Marimo blocks this, the CSS static version works ── */
const D = {_dj};

const $  = id => document.getElementById(id);
const $$ = sel => [...document.querySelectorAll(sel)];
function root() {{ return $('maRoot'); }}
const cv  = n => root() ? getComputedStyle(root()).getPropertyValue(n).trim() : '';
const esc = s => String(s==null?'':s).replace(/[&<>"]/g, c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const money = n => '$' + Number(n).toLocaleString('en-US');
const fmtSal = v => v ? money(v) : 'N/A';

/* dark mode toggle */
function toggleDark() {{
  const r = root(); if (!r) return;
  r.classList.toggle('dark'); r.classList.toggle('light');
  const btn = $('themeBtn');
  if (btn) btn.textContent = r.classList.contains('dark') ? '☀️' : '🌙';
}}
/* Sync dark mode button with prefers-color-scheme on load */
(function() {{
  const r = root(); if (!r) return;
  if (window.matchMedia && window.matchMedia('(prefers-color-scheme:dark)').matches) {{
    r.classList.add('dark');
    setTimeout(() => {{ if ($('themeBtn')) $('themeBtn').textContent = '☀️'; }}, 0);
  }}
}})();

/* KPI count-up animation (replaces static numbers) */
function animateKPIs() {{
  const kpis = [
    {{l:'MA companies hiring', n:D.kpi.companies, d:'Active on Adzuna',    c:'var(--blue)'}},
    {{l:'Funded companies',    n:D.kpi.funded,    d:'VC-backed startups',  c:'var(--violet)'}},
    {{l:'Live job postings',   n:D.kpi.postings,  d:'Via Adzuna API',      c:'var(--teal)'}},
    {{l:'YC startups',         n:D.kpi.yc,        d:'Y Combinator alumni', c:'var(--amber)'}},
  ];
  const grid = $('kpiGrid'); if (!grid) return;
  grid.innerHTML = kpis.map(k =>
    `<div class="ma-kpi" style="--kc:${{k.c}}">
       <div class="kpi-l">${{k.l}}</div>
       <div class="kpi-n" data-n="${{k.n}}">0</div>
       <div class="kpi-d">${{k.d}}</div>
     </div>`
  ).join('');
  $$('[data-n]').forEach(el => {{
    const t = +el.dataset.n, s = performance.now();
    function f(now) {{
      const p = Math.min(1, (now - s) / 700);
      el.textContent = Math.round(t * (1 - Math.pow(1 - p, 3))).toLocaleString();
      if (p < 1) requestAnimationFrame(f);
    }}
    requestAnimationFrame(f);
  }});
}}

/* Table enhancement with search + sort */
function statusTag(v) {{
  if (!v || v === 'operating') return '<span class="tag tag-g">operating</span>';
  if (v === 'acquired') return '<span class="tag tag-v">acquired</span>';
  if (v === 'closed')   return '<span class="tag tag-r">closed</span>';
  return '<span class="tag">' + esc(v) + '</span>';
}}
function hireTag(n) {{
  return +n > 0 ? `<span class="tag tag-g">✓ ${{n}} role${{n == 1 ? '' : 's'}}</span>` : '<span style="color:var(--mut)">—</span>';
}}
function fmtFnd(raw, fmt) {{ return fmt ? '$' + fmt : '—'; }}

function mkTable(hostId, cols, rows) {{
  const el = $(hostId); if (!el) return;
  let sortI = -1, asc = true, q = '', hireOnly = false;
  el.innerHTML = `
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
      <input type="search" placeholder="Search…" style="flex:1;min-width:200px;max-width:340px;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:10px;padding:9px 13px;font:inherit;font-size:14px" oninput="window['__q_${{hostId}}'](this.value)">
      <label style="font-size:14px;display:flex;gap:6px;align-items:center;cursor:pointer"><input type="checkbox" onchange="window['__h_${{hostId}}'](this.checked)"> Hiring only</label>
      <span id="${{hostId}}_cnt" style="font-size:13px;color:var(--mut);margin-left:auto"></span>
    </div>
    <div class="tbl-wrap">
      <table><thead><tr id="${{hostId}}_hd"></tr></thead><tbody id="${{hostId}}_tb"></tbody></table>
    </div>`;
  window['__q_' + hostId] = v => {{ q = v.toLowerCase(); render(); }};
  window['__h_' + hostId] = v => {{ hireOnly = v; render(); }};
  const hd = $(`${{hostId}}_hd`);
  cols.forEach((c, i) => {{
    const th = document.createElement('th');
    th.textContent = c.h; if (c.r) th.classList.add('r');
    th.onclick = () => {{ asc = sortI === i ? !asc : !c.num; sortI = i; render(); }};
    hd.appendChild(th);
  }});
  function render() {{
    let r = rows.filter(row => {{
      if (q && !Object.values(row).join(' ').toLowerCase().includes(q)) return false;
      if (hireOnly && !(+row.roles > 0)) return false;
      return true;
    }});
    if (sortI >= 0) {{
      const c = cols[sortI];
      r = [...r].sort((a, b) => {{
        let A = a[c.k] ?? '', B = b[c.k] ?? '';
        if (c.num) {{
          A = +String(A).replace(/[^0-9.]/g,'') || 0;
          B = +String(B).replace(/[^0-9.]/g,'') || 0;
          return asc ? A - B : B - A;
        }}
        return asc ? String(A).localeCompare(String(B)) : String(B).localeCompare(String(A));
      }});
    }}
    $(`${{hostId}}_tb`).innerHTML = r.map(row =>
      '<tr>' + cols.map(c => `<td class="${{c.r?'r':''}}">${{c.fmt ? c.fmt(row[c.k],row) : esc(row[c.k]??'—')}}</td>`).join('') + '</tr>'
    ).join('');
    $(`${{hostId}}_cnt`).textContent = r.length + ' of ' + rows.length;
    hd.querySelectorAll('th').forEach((th,i) => {{
      th.textContent = cols[i].h + (i===sortI?(asc?' ▲':' ▼'):'');
      if (cols[i].r) th.classList.add('r');
    }});
  }}
  render();
}}

function buildTables() {{
  mkTable('tFunded', [
    {{h:'Company',  k:'name'}},
    {{h:'City',     k:'city'}},
    {{h:'Market',   k:'market'}},
    {{h:'Funding',  k:'funding_raw', r:1, num:1, fmt:(_, row)=>fmtFnd(row.funding_raw,row.funding)}},
    {{h:'Founded',  k:'founded', r:1, num:1}},
    {{h:'Status',   k:'status', fmt:statusTag}},
    {{h:'Hiring',   k:'roles',  r:1, num:1, fmt:hireTag}},
  ], D.funded);
  mkTable('tYC', [
    {{h:'Company',      k:'name'}},
    {{h:'City',         k:'city'}},
    {{h:'Industry',     k:'industry'}},
    {{h:'Batch',        k:'batch', r:1, num:1}},
    {{h:'Team',         k:'team',  r:1, num:1}},
    {{h:'What they do', k:'liner'}},
    {{h:'Hiring',       k:'roles', r:1, num:1, fmt:hireTag}},
  ], D.yc);
  mkTable('tGems', [
    {{h:'Company',    k:'name'}},
    {{h:'City',       k:'city'}},
    {{h:'Open roles', k:'roles',  r:1, num:1}},
    {{h:'Industries', k:'industries'}},
    {{h:'Avg salary', k:'salary', r:1, num:1, fmt:v=>v?money(v):'—'}},
  ], D.gems);
  mkTable('tHC', [
    {{h:'Company',   k:'name'}},
    {{h:'City',      k:'city'}},
    {{h:'Open roles',k:'roles',   r:1, num:1}},
    {{h:'Sal min',   k:'sal_min', r:1, num:1, fmt:fmtSal}},
    {{h:'Sal max',   k:'sal_max', r:1, num:1, fmt:fmtSal}},
  ], D.hc);
}}

/* Match search */
const SYN = {{
  health:   ['health','healthcare','healthtech','medical','clinical','patient','nursing','biotech','pharma'],
  fintech:  ['fintech','finance','financial','payments','banking','insurance','crypto','mortgage','credit'],
  ai:       ['ai','agent','agents','ml','machine learning','automation','llm','automate','data'],
  software: ['software','saas','b2b','cloud','security','devops','platform','api','infrastructure'],
  robotics: ['robot','robots','robotics','hardware','manufacturing','industrial','energy','sensors'],
  consumer: ['consumer','retail','media','games','game','social','video','content','edtech','education'],
  sales:    ['sales','marketing','gtm','revenue','growth'],
}};
const STOP = new Set('i am a an the and or in at to for of on with my me looking interested graduating major startup company companies funded small boston ma massachusetts want work job jobs role roles'.split(' '));
const MCITIES = ['boston','cambridge','waltham','somerville','lowell','worcester','south boston','lexington','bedford'];

function buildPool() {{
  const p = [];
  D.funded.forEach(r => p.push({{t:'Funded',n:r.name,city:r.city,text:(r.name+' '+r.city+' '+r.market).toLowerCase(),hire:r.roles,meta:[r.funding?'$'+r.funding+' raised':null,r.founded?'Founded '+r.founded:null].filter(Boolean)}}));
  D.yc.forEach(r => p.push({{t:'YC',n:r.name,city:r.city,text:(r.name+' '+r.city+' '+r.industry+' '+r.liner).toLowerCase(),hire:r.roles,meta:[r.industry,r.liner].filter(Boolean)}}));
  D.gems.forEach(r => p.push({{t:'Gem',n:r.name,city:r.city,text:(r.name+' '+r.city+' '+r.industries).toLowerCase(),hire:r.roles,meta:[r.industries,r.salary?money(r.salary)+' avg pay':null].filter(Boolean)}}));
  return p;
}}
function runMatch() {{
  const q = $('matchQ').value.trim(), out = $('matchRes');
  if (!q) {{ out.innerHTML = '<p style="color:var(--mut);margin-top:14px">Type a few words about your interests.</p>'; return; }}
  const toks = q.toLowerCase().split(/[^a-z0-9]+/).filter(t => t && !STOP.has(t));
  const groups = Object.keys(SYN).filter(g => toks.some(t => t === g || SYN[g].includes(t)));
  const wantCity = MCITIES.filter(c => q.toLowerCase().includes(c));
  const pool = buildPool(), res = [];
  pool.forEach(c => {{
    let s = 0; const why = [];
    toks.forEach(t => {{ if (t.length>2 && c.text.includes(t)) {{ s+=2; why.push(t); }} }});
    groups.forEach(g => {{ const hit = SYN[g].filter(w=>c.text.includes(w)); if (hit.length) {{ s+=3; why.push(g); }} }});
    wantCity.forEach(ct => {{ if (c.city.toLowerCase().includes(ct)) {{ s+=2; why.push(ct); }} }});
    if (s>0) {{ if (c.hire) {{ s+=1+Math.min(c.hire,10)/10; why.push('hiring now'); }} res.push({{...c,s,why:[...new Set(why)]}});  }}
  }});
  res.sort((a,b)=>b.s-a.s);
  const top = res.slice(0,12);
  if (!top.length) {{ out.innerHTML = '<p style="color:var(--mut);margin-top:14px">No matches. Try healthcare, fintech, AI, software, or sales.</p>'; return; }}
  out.innerHTML = '<p style="color:var(--mut);font-size:14px;margin:14px 0 10px">'+top.length+' best matches from '+pool.length+' companies</p><div class="ma-res">'
    + top.map(c => {{
      const tc = c.t==='YC'?'tag-a':c.t==='Funded'?'tag-v':'tag-g';
      return `<div class="ma-rc">
        <div class="rc-name">${{esc(c.n)}}</div>
        <div class="rc-loc">${{esc(c.city||'Location n/a')}}</div>
        ${{c.meta.map(m=>'<div class="rc-meta">'+esc(m)+'</div>').join('')}}
        <div style="margin-top:8px">
          <span class="tag ${{tc}}">${{esc(c.t)}}</span>
          ${{c.hire?'<span class="tag tag-g">hiring · '+c.hire+'</span>':''}}
          ${{c.why.slice(0,3).map(w=>'<span class="tag">'+esc(w)+'</span>').join('')}}
        </div>
      </div>`;
    }}).join('') + '</div>';
}}
['Healthtech or biotech','Fintech in Boston','AI agents','Software & cloud','Sales or marketing'].forEach(t => {{
  const b = document.createElement('button');
  b.className = 'ma-chip'; b.textContent = t;
  b.onclick = () => {{ $('matchQ').value = t; runMatch(); }};
  const chips = $('matchChips');
  if (chips) chips.appendChild(b);
}});
(function() {{
  const q = $('matchQ');
  if (q) q.addEventListener('keydown', e => {{ if (e.key==='Enter' && (e.ctrlKey||e.metaKey)) runMatch(); }});
}})();

/* Init */
(function _init() {{
  if (!$('kpiGrid')) {{ setTimeout(_init, 80); return; }}
  animateKPIs();
  buildTables();
}})();
</script>
""")

if __name__ == "__main__":
    app.run()
