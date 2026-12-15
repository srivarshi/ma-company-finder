import marimo as mo

app = mo.App(width="full")

# ── Cell 1: imports ──────────────────────────────────────────────────────────
@app.cell
def __():
    import marimo as mo
    import duckdb
    import json
    from collections import Counter
    from dotenv import load_dotenv

    load_dotenv()
    DB_PATH = "db/database.duckdb"

    def get_con():
        return duckdb.connect(DB_PATH, read_only=True)

    return Counter, get_con, json, mo

# ── Cell 2: data + full SPA render ──────────────────────────────────────────
@app.cell
def __(Counter, get_con, json, mo):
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

    # Static KPI HTML so numbers show even if JS is blocked
    _kpi_html = "".join(f"""
      <div class="ma-kpi" style="--kc:{c}" onclick="goV('{go}')">
        <div class="kpi-l">{label}</div>
        <div class="kpi-n">{_D['kpi'][key]:,}</div>
        <div class="kpi-d">{desc}</div>
      </div>""" for label, key, c, go, desc in [
        ("MA companies hiring", "companies", "var(--blue)",   "gems",   "Active on Adzuna"),
        ("Funded companies",    "funded",    "var(--violet)", "funded", "VC-backed startups"),
        ("Live job postings",   "postings",  "var(--teal)",   "gems",   "Via Adzuna API"),
        ("YC startups",         "yc",        "var(--amber)",  "yc",     "Y Combinator alumni"),
    ])

    # ── SPA HTML ─────────────────────────────────────────────────────────────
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
/* header */
.ma-hdr{{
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
.ma-nav a{{
  padding:7px 13px;border-radius:8px;color:var(--mut);
  font-weight:600;font-size:14px;cursor:pointer;
  transition:background .12s,color .12s;text-decoration:none;
}}
.ma-nav a:hover{{color:var(--ink);background:var(--soft)}}
.ma-nav a.on{{background:var(--blue);color:#fff}}
.ma-theme{{
  border:1px solid var(--line);background:var(--card);color:var(--ink);
  border-radius:8px;padding:6px 10px;font-size:14px;cursor:pointer;
  transition:background .12s;margin-left:4px;
}}
.ma-theme:hover{{background:var(--soft)}}
/* views */
.ma-main{{padding:0 0 60px;}}
.ma-view{{display:none;padding:0;}}
.ma-view.on{{display:block;}}
.ma-h1{{font-size:28px;font-weight:750;letter-spacing:-.02em;margin:28px 0 4px;}}
.ma-sub{{color:var(--mut);font-size:14px;margin:0 0 20px;}}
/* KPI cards */
.ma-kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-bottom:20px;}}
.ma-kpi{{
  background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:18px 20px;box-shadow:var(--sh);position:relative;overflow:hidden;
  cursor:pointer;transition:transform .15s;
}}
.ma-kpi:hover{{transform:translateY(-2px);}}
.ma-kpi::before{{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:var(--kc,var(--blue));}}
.kpi-l{{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--mut);font-weight:600;}}
.kpi-n{{font-size:34px;font-weight:750;letter-spacing:-.02em;margin:4px 0 2px;line-height:1;}}
.kpi-d{{font-size:13px;color:var(--mut);}}
/* charts */
.ma-charts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px;margin-top:14px;}}
.ma-cc{{
  background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:18px 18px 14px;box-shadow:var(--sh);
}}
.ma-cchd{{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:10px;flex-wrap:wrap;}}
.ma-cchd b{{font-size:15px;}}
.ma-cchd span{{color:var(--mut);font-size:13px;display:block;}}
.seg{{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden;}}
.seg button{{
  border:0;background:transparent;color:var(--mut);
  padding:5px 10px;font:inherit;font-size:13px;cursor:pointer;
}}
.seg button.on{{background:var(--blue);color:#fff;}}
/* tables */
.tbl-tools{{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px;}}
.tbl-tools input[type=search]{{
  flex:1;min-width:200px;max-width:340px;
  border:1px solid var(--line);background:var(--bg);color:var(--ink);
  border-radius:10px;padding:9px 13px;font:inherit;font-size:14px;
}}
.tbl-tools input[type=search]:focus{{outline:2px solid var(--blue);outline-offset:1px;}}
.tbl-tools label{{font-size:14px;display:flex;gap:6px;align-items:center;cursor:pointer;color:var(--ink);}}
.tbl-cnt{{font-size:13px;color:var(--mut);margin-left:auto;}}
.tbl-wrap{{overflow:auto;max-height:580px;border:1px solid var(--line);border-radius:12px;}}
.ma table{{border-collapse:collapse;width:100%;font-size:14px;background:var(--card);}}
.ma thead th{{
  position:sticky;top:0;background:var(--card);text-align:left;
  padding:10px 12px;border-bottom:1px solid var(--line);
  color:var(--mut);font-size:12px;text-transform:uppercase;
  letter-spacing:.04em;cursor:pointer;white-space:nowrap;
  user-select:none;
}}
.ma thead th:hover{{color:var(--ink);}}
.ma tbody td{{padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top;color:var(--ink);}}
.ma tbody tr:last-child td{{border-bottom:none;}}
.ma tbody tr:hover td{{background:var(--soft);}}
.ma td.r,.ma th.r{{text-align:right;}}
/* tags */
.tag{{
  display:inline-block;font-size:11px;font-weight:650;
  padding:2px 8px;border-radius:99px;
  background:var(--soft);color:var(--blue);
  margin:3px 2px 0 0;
}}
.tag-g{{background:#dcfce7;color:#166534;}}
.tag-v{{background:#ede9fe;color:#6d28d9;}}
.tag-a{{background:#fef3c7;color:#92400e;}}
.tag-r{{background:#fee2e2;color:#991b1b;}}
.ma.dark .tag-g{{background:#14532d;color:#bbf7d0;}}
.ma.dark .tag-v{{background:#3b1a73;color:#ddd6fe;}}
.ma.dark .tag-a{{background:#5b3a07;color:#fde68a;}}
/* match */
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
/* result cards */
.ma-res{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin-top:14px;}}
.ma-rc{{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:var(--card);box-shadow:var(--sh);transition:box-shadow .15s;}}
.ma-rc:hover{{box-shadow:0 4px 20px rgba(15,23,42,.12);}}
.rc-name{{font-size:15px;font-weight:700;margin:0 0 2px;}}
.rc-loc{{color:var(--mut);font-size:13px;margin-bottom:6px;}}
.rc-meta{{color:var(--mut);font-size:13px;margin-top:2px;}}
/* mobile */
@media(max-width:600px){{
  .ma-charts{{grid-template-columns:1fr;}}
  .ma-kpis{{grid-template-columns:repeat(2,1fr);}}
  .ma-nav a{{padding:6px 9px;font-size:13px;}}
  .ma-h1{{font-size:22px;}}
  .tbl-cnt{{display:none;}}
}}
</style>

<div class="ma" id="maRoot">
<header class="ma-hdr">
  <div class="ma-bar">
    <div class="ma-brand">
      <div class="ma-logo">MA</div>
      <div>MA Company Finder<small>Massachusetts startup intelligence</small></div>
    </div>
    <nav class="ma-nav">
      <a class="on" onclick="goV('overview',this)">Overview</a>
      <a onclick="goV('match',this)">Find my match</a>
      <a onclick="goV('funded',this)">Funded</a>
      <a onclick="goV('yc',this)">YC startups</a>
      <a onclick="goV('gems',this)">Hidden gems</a>
    </nav>
    <button class="ma-theme" id="themeBtn" onclick="toggleDark()" title="Toggle dark mode">🌙</button>
  </div>
</header>
<main class="ma-main">

<!-- OVERVIEW -->
<div id="v-overview" class="ma-view on">
  <h1 class="ma-h1">The Massachusetts hiring landscape</h1>
  <p class="ma-sub">Who is hiring, where, and how much they pay. Click a card to jump to its section.</p>
  <div class="ma-kpis" id="kpiGrid">{_kpi_html}</div>
  <div class="ma-charts">
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Industries hiring</b><span>Top 12 by job postings</span></div>
        <div class="seg" id="indSeg">
          <button class="on" data-m="postings" onclick="setInd(this)">Postings</button>
          <button data-m="companies" onclick="setInd(this)">Companies</button>
          <button data-m="per" onclick="setInd(this)">Per company</button>
        </div>
      </div>
      <div style="position:relative;height:340px"><canvas id="cInd"></canvas></div>
    </div>
    <div class="ma-cc">
      <div class="ma-cchd">
        <div><b>Top cities</b><span>Hover to compare</span></div>
        <div class="seg" id="citySeg">
          <button class="on" data-m="both" onclick="setCity(this)">Both</button>
          <button data-m="companies" onclick="setCity(this)">Companies</button>
          <button data-m="postings" onclick="setCity(this)">Postings</button>
        </div>
      </div>
      <div style="position:relative;height:340px"><canvas id="cCity"></canvas></div>
    </div>
    <div class="ma-cc">
      <div class="ma-cchd"><div><b>Healthcare salaries by city</b><span>Average minimum salary</span></div></div>
      <div style="position:relative;height:300px"><canvas id="cSal"></canvas></div>
    </div>
    <div class="ma-cc">
      <div class="ma-cchd"><div><b>Largest funding rounds</b><span>Top 10 funded companies · $M</span></div></div>
      <div style="position:relative;height:300px"><canvas id="cFund"></canvas></div>
    </div>
    <div class="ma-cc">
      <div class="ma-cchd"><div><b>Healthcare hiring leaders</b><span>Open roles per company</span></div></div>
      <div style="position:relative;height:300px"><canvas id="cHC"></canvas></div>
    </div>
    <div class="ma-cc">
      <div class="ma-cchd"><div><b>YC startups by industry</b><span>Hiring companies highlighted</span></div></div>
      <div style="position:relative;height:300px"><canvas id="cYC"></canvas></div>
    </div>
  </div>
</div>

<!-- MATCH -->
<div id="v-match" class="ma-view">
  <h1 class="ma-h1">Find the startup that fits you</h1>
  <p class="ma-sub">Describe your background and interests. Matching works across funded companies, YC startups, and hidden gems.</p>
  <div class="ma-scard">
    <textarea id="matchQ" rows="3" placeholder="e.g. I am a data analytics major at Babson interested in healthtech or fintech, looking for a funded startup in Boston"></textarea>
    <div class="ma-chips" id="matchChips"></div>
    <button class="ma-btn" onclick="runMatch()">Find my matches</button>
    <div id="matchRes"></div>
  </div>
</div>

<!-- FUNDED -->
<div id="v-funded" class="ma-view">
  <h1 class="ma-h1">Funded MA companies</h1>
  <p class="ma-sub">1,969 VC-backed companies · 100 shown here with hiring ones first. Click any column header to sort.</p>
  <div id="tFunded"></div>
</div>

<!-- YC -->
<div id="v-yc" class="ma-view">
  <h1 class="ma-h1">Y Combinator startups</h1>
  <p class="ma-sub">5,792 YC alumni in the dataset · 100 shown. Search or filter to find hiring ones.</p>
  <div id="tYC"></div>
</div>

<!-- GEMS -->
<div id="v-gems" class="ma-view">
  <h1 class="ma-h1">Boston hidden gems</h1>
  <p class="ma-sub">Small companies with 1–8 open roles and above-average pay — less competition, great upside.</p>
  <div class="ma-charts" style="margin-bottom:16px">
    <div class="ma-cc" style="grid-column:1/-1">
      <div class="ma-cchd"><div><b>Avg salary at each gem company</b><span>Dollars per year</span></div></div>
      <div style="position:relative;height:320px"><canvas id="cGem"></canvas></div>
    </div>
  </div>
  <div id="tGems"></div>
  <h2 style="font-size:18px;font-weight:700;margin:28px 0 8px">Healthcare &amp; nursing employers</h2>
  <p style="color:var(--mut);font-size:14px;margin:0 0 12px">Top 20 healthcare companies hiring in MA</p>
  <div id="tHC"></div>
</div>

</main>
</div>

<script>
const D = {_dj};

const $  = id => document.getElementById(id);
const $$ = sel => [...document.querySelectorAll(sel)];
const root = () => $('maRoot');
const cv  = n => getComputedStyle(root()).getPropertyValue(n).trim();
const esc = s => String(s==null?'':s).replace(/[&<>"]/g, c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const money = n => '$' + Number(n).toLocaleString('en-US');
const fmtFnd = (raw, fmt) => fmt ? '$' + fmt : '—';
const fmtSal = v => v ? money(v) : 'N/A';

/* dark mode */
function toggleDark() {{
  root().classList.toggle('dark');
  $('themeBtn').textContent = root().classList.contains('dark') ? '☀️' : '🌙';
  setTimeout(() => {{
    Object.values(CHARTS).forEach(c => c.destroy());
    CHARTS = {{}};
    if (CURRENT === 'overview') drawOverview();
    if (CURRENT === 'gems')     drawGems();
  }}, 60);
}}
if (window.matchMedia && window.matchMedia('(prefers-color-scheme:dark)').matches) {{
  root().classList.add('dark');
  setTimeout(() => {{ if ($('themeBtn')) $('themeBtn').textContent = '☀️'; }}, 0);
}}

/* routing */
let CURRENT = 'overview';
function goV(v, el) {{
  $$('.ma-view').forEach(x => x.classList.remove('on'));
  const target = $('v-' + v);
  if (target) target.classList.add('on');
  $$('.ma-nav a').forEach(a => a.classList.remove('on'));
  if (el) el.classList.add('on');
  CURRENT = v;
  window.scrollTo(0, 0);
  if (v === 'overview') {{ if (window.Chart) drawOverview(); else setTimeout(drawOverview, 300); }}
  if (v === 'gems')     {{ if (window.Chart) drawGems();    else setTimeout(drawGems, 300); }}
}}

/* KPI count-up */
function buildKPIs() {{
  const kpis = [
    {{l:'MA companies hiring', n:D.kpi.companies, d:'Active on Adzuna',    c:'var(--blue)',   go:'gems'}},
    {{l:'Funded companies',    n:D.kpi.funded,    d:'VC-backed startups',  c:'var(--violet)', go:'funded'}},
    {{l:'Live job postings',   n:D.kpi.postings,  d:'Via Adzuna API',      c:'var(--teal)',   go:'gems'}},
    {{l:'YC startups',         n:D.kpi.yc,        d:'Y Combinator alumni', c:'var(--amber)',  go:'yc'}},
  ];
  $('kpiGrid').innerHTML = kpis.map(k =>
    `<div class="ma-kpi" style="--kc:${{k.c}}" onclick="goV('${{k.go}}')">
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

/* charts */
let CHARTS = {{}}, indMode = 'postings', cityMode = 'both';
function mkC(id, cfg) {{
  if (CHARTS[id]) CHARTS[id].destroy();
  const c = $(id); if (!c) return;
  CHARTS[id] = new Chart(c, cfg);
}}
function baseOpts(horiz = true) {{
  const mut = cv('--mut'), line = cv('--line');
  return {{
    responsive: true, maintainAspectRatio: false,
    indexAxis: horiz ? 'y' : 'x',
    plugins: {{ legend: {{ labels: {{ color: mut, boxWidth: 12 }} }} }},
    scales: {{
      x: {{ ticks: {{ color: mut }}, grid: {{ color: horiz ? line : 'transparent' }} }},
      y: {{ ticks: {{ color: mut }}, grid: {{ color: horiz ? 'transparent' : line }} }},
    }}
  }};
}}

function drawInd() {{
  const per = indMode === 'per';
  const data = D.ind.map(r => per ? +(r.postings / r.companies).toFixed(1) : (indMode === 'companies' ? r.companies : r.postings));
  const idx = D.ind.map((_, i) => i).sort((a, b) => data[b] - data[a]);
  const o = baseOpts(true);
  o.plugins.legend = {{ display: false }};
  o.plugins.tooltip = {{ callbacks: {{ afterLabel: c => {{
    const r = D.ind[idx[c.dataIndex]];
    return `${{r.postings}} postings · ${{r.companies}} cos · ${{(r.postings/r.companies).toFixed(1)}} per co`;
  }} }} }};
  mkC('cInd', {{
    type: 'bar',
    data: {{
      labels: idx.map(i => D.ind[i].name.replace(/ Jobs$/, '').replace('PR, Advertising & Marketing', 'Mktg & PR').replace('Healthcare & Nursing', 'Healthcare')),
      datasets: [{{ data: idx.map(i => data[i]), backgroundColor: cv('--blue'), borderRadius: 5 }}]
    }},
    options: o
  }});
}}
function setInd(btn) {{
  $$('#indSeg button').forEach(b => b.classList.remove('on'));
  btn.classList.add('on'); indMode = btn.dataset.m; drawInd();
}}

function drawCity() {{
  const o = baseOpts(true); const ds = [];
  if (cityMode !== 'postings')  ds.push({{ label: 'Companies', data: D.city.map(r => r.companies), backgroundColor: cv('--teal'),   borderRadius: 4 }});
  if (cityMode !== 'companies') ds.push({{ label: 'Postings',  data: D.city.map(r => r.postings),  backgroundColor: cv('--violet'), borderRadius: 4 }});
  mkC('cCity', {{ type: 'bar', data: {{ labels: D.city.map(r => r.name), datasets: ds }}, options: o }});
}}
function setCity(btn) {{
  $$('#citySeg button').forEach(b => b.classList.remove('on'));
  btn.classList.add('on'); cityMode = btn.dataset.m; drawCity();
}}

function drawOverview() {{
  if (!window.Chart) return;
  drawInd(); drawCity();
  let o;

  o = baseOpts(true); o.plugins.legend = {{ display: false }};
  o.scales.x.ticks.callback = v => '$' + (v / 1000).toFixed(0) + 'k';
  o.plugins.tooltip = {{ callbacks: {{ label: c => money(c.raw) }} }};
  mkC('cSal', {{ type: 'bar', data: {{ labels: D.sal.map(r => r.city), datasets: [{{ data: D.sal.map(r => r.avg), backgroundColor: cv('--amber'), borderRadius: 5 }}] }}, options: o }});

  o = baseOpts(true); o.plugins.legend = {{ display: false }};
  o.plugins.tooltip = {{ callbacks: {{ label: c => '$' + c.raw.toFixed(1) + 'M' }} }};
  mkC('cFund', {{ type: 'bar', data: {{ labels: D.top_funded.map(r => r.name), datasets: [{{ data: D.top_funded.map(r => r.v), backgroundColor: cv('--violet'), borderRadius: 5 }}] }}, options: o }});

  o = baseOpts(true); o.plugins.legend = {{ display: false }};
  mkC('cHC', {{ type: 'bar', data: {{ labels: D.hc_chart.map(r => r.name), datasets: [{{ data: D.hc_chart.map(r => r.roles), backgroundColor: cv('--teal'), borderRadius: 5 }}] }}, options: o }});

  o = baseOpts(false); o.scales.x.stacked = true; o.scales.y.stacked = true;
  mkC('cYC', {{
    type: 'bar',
    data: {{
      labels: D.yc_chart.map(r => r.ind),
      datasets: [
        {{ label: 'Hiring now', data: D.yc_chart.map(r => r.hiring),         backgroundColor: cv('--teal'),   borderRadius: 4 }},
        {{ label: 'Not listed', data: D.yc_chart.map(r => r.total - r.hiring), backgroundColor: cv('--amber'), borderRadius: 4 }},
      ]
    }},
    options: o
  }});
}}

function drawGems() {{
  if (!window.Chart || !D.gems.length) return;
  const o = baseOpts(true); o.plugins.legend = {{ display: false }};
  o.scales.x.ticks.callback = v => '$' + (v / 1000).toFixed(0) + 'k';
  o.plugins.tooltip = {{ callbacks: {{ label: c => money(c.raw) }} }};
  mkC('cGem', {{ type: 'bar', data: {{ labels: D.gems.map(r => r.name), datasets: [{{ data: D.gems.map(r => r.salary), backgroundColor: cv('--blue'), borderRadius: 5 }}] }}, options: o }});
}}

/* table builder */
function mkTable(hostId, cols, rows, opts) {{
  opts = opts || {{}};
  const el = $(hostId); if (!el) return;
  let sortI = -1, asc = true, q = '', hireOnly = false;
  el.innerHTML = `
    <div class="tbl-tools">
      <input type="search" placeholder="Search ${{opts.noun || 'rows'}}…" oninput="window['__tq_${{hostId}}'](this.value)">
      ${{opts.hireFilter ? '<label><input type="checkbox" onchange="window[\'__th_' + hostId + '\'](this.checked)"> Hiring now only</label>' : ''}}
      <span class="tbl-cnt" id="${{hostId}}_cnt"></span>
    </div>
    <div class="tbl-wrap">
      <table><thead><tr id="${{hostId}}_hd"></tr></thead><tbody id="${{hostId}}_tb"></tbody></table>
    </div>`;
  window['__tq_' + hostId] = v => {{ q = v.toLowerCase(); render(); }};
  window['__th_' + hostId] = v => {{ hireOnly = v; render(); }};
  const hd = $(`${{hostId}}_hd`);
  cols.forEach((c, i) => {{
    const th = document.createElement('th');
    th.textContent = c.h;
    if (c.r) th.classList.add('r');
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
        let A = a[c.k] == null ? '' : a[c.k];
        let B = b[c.k] == null ? '' : b[c.k];
        if (c.num) {{
          A = +String(A).replace(/[^0-9.]/g, '') || 0;
          B = +String(B).replace(/[^0-9.]/g, '') || 0;
          return asc ? A - B : B - A;
        }}
        return asc ? String(A).localeCompare(String(B)) : String(B).localeCompare(String(A));
      }});
    }}
    $(`${{hostId}}_tb`).innerHTML = r.map(row =>
      '<tr>' + cols.map(c => `<td class="${{c.r ? 'r' : ''}}">${{c.fmt ? c.fmt(row[c.k], row) : esc(row[c.k] == null ? '—' : row[c.k])}}</td>`).join('') + '</tr>'
    ).join('');
    $(`${{hostId}}_cnt`).textContent = r.length + ' of ' + rows.length;
    hd.querySelectorAll('th').forEach((th, i) => {{
      th.textContent = cols[i].h + (i === sortI ? (asc ? ' ▲' : ' ▼') : '');
      if (cols[i].r) th.classList.add('r');
    }});
  }}
  render();
}}

function statusTag(v) {{
  if (!v || v === 'operating') return '<span class="tag tag-g">operating</span>';
  if (v === 'acquired') return '<span class="tag tag-v">acquired</span>';
  if (v === 'closed')   return '<span class="tag tag-r">closed</span>';
  return '<span class="tag">' + esc(v) + '</span>';
}}
function hireTag(n) {{
  return +n > 0 ? `<span class="tag tag-g">✓ ${{n}} role${{n == 1 ? '' : 's'}}</span>` : '<span style="color:var(--mut)">—</span>';
}}

function buildTables() {{
  mkTable('tFunded', [
    {{ h: 'Company',    k: 'name' }},
    {{ h: 'City',       k: 'city' }},
    {{ h: 'Funding',    k: 'funding_raw', r: 1, num: 1, fmt: (_, row) => fmtFnd(row.funding_raw, row.funding) }},
    {{ h: 'Founded',    k: 'founded', r: 1, num: 1 }},
    {{ h: 'Status',     k: 'status', fmt: statusTag }},
    {{ h: 'Hiring now', k: 'roles',  r: 1, num: 1, fmt: hireTag }},
  ], D.funded, {{ hireFilter: true, noun: 'funded companies' }});

  mkTable('tYC', [
    {{ h: 'Company',      k: 'name' }},
    {{ h: 'City',         k: 'city' }},
    {{ h: 'Industry',     k: 'industry' }},
    {{ h: 'Batch',        k: 'batch', r: 1, num: 1 }},
    {{ h: 'Team',         k: 'team',  r: 1, num: 1 }},
    {{ h: 'What they do', k: 'liner' }},
    {{ h: 'Hiring now',   k: 'roles', r: 1, num: 1, fmt: hireTag }},
  ], D.yc, {{ hireFilter: true, noun: 'YC startups' }});

  mkTable('tGems', [
    {{ h: 'Company',    k: 'name' }},
    {{ h: 'City',       k: 'city' }},
    {{ h: 'Open roles', k: 'roles',  r: 1, num: 1 }},
    {{ h: 'Industry',   k: 'industries' }},
    {{ h: 'Avg salary', k: 'salary', r: 1, num: 1, fmt: v => v ? money(v) : 'N/A' }},
  ], D.gems, {{ noun: 'hidden gems' }});

  mkTable('tHC', [
    {{ h: 'Company',    k: 'name' }},
    {{ h: 'City',       k: 'city' }},
    {{ h: 'Open roles', k: 'roles',   r: 1, num: 1 }},
    {{ h: 'Salary min', k: 'sal_min', r: 1, num: 1, fmt: fmtSal }},
    {{ h: 'Salary max', k: 'sal_max', r: 1, num: 1, fmt: fmtSal }},
  ], D.hc, {{ noun: 'healthcare employers' }});
}}

/* match */
const SYN = {{
  health:   ['health','healthcare','healthtech','medical','clinical','patient','nursing','biotech','pharma','therapeutics'],
  fintech:  ['fintech','finance','financial','payments','banking','insurance','crypto','mortgage','credit','trading'],
  ai:       ['ai','agent','agents','ml','machine learning','automation','llm','automate','autonomous','data'],
  software: ['software','saas','b2b','cloud','security','devops','platform','api','infrastructure'],
  robotics: ['robot','robots','robotics','hardware','manufacturing','industrial','energy','sensors'],
  consumer: ['consumer','retail','media','games','game','social','video','content','edtech','education'],
  sales:    ['sales','marketing','gtm','revenue','growth'],
}};
const STOP = new Set('i am a an the and or in at to for of on with my me looking interested graduating major startup company companies funded small boston ma massachusetts want work job jobs role roles'.split(' '));
const MCITIES = ['boston','cambridge','waltham','somerville','lowell','worcester','south boston','lexington','bedford'];

function buildPool() {{
  const p = [];
  D.funded.forEach(r => p.push({{ t: 'Funded', n: r.name, city: r.city,
    text: (r.name + ' ' + r.city + ' ' + r.market).toLowerCase(), hire: r.roles,
    meta: [r.funding ? '$' + r.funding + ' raised' : null, r.founded ? 'Founded ' + r.founded : null].filter(Boolean) }}));
  D.yc.forEach(r => p.push({{ t: 'YC', n: r.name, city: r.city,
    text: (r.name + ' ' + r.city + ' ' + r.industry + ' ' + r.liner).toLowerCase(), hire: r.roles,
    meta: [r.industry, r.liner].filter(Boolean) }}));
  D.gems.forEach(r => p.push({{ t: 'Gem', n: r.name, city: r.city,
    text: (r.name + ' ' + r.city + ' ' + r.industries).toLowerCase(), hire: r.roles,
    meta: [r.industries, r.salary ? money(r.salary) + ' avg pay' : null].filter(Boolean) }}));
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
    toks.forEach(t => {{ if (t.length > 2 && c.text.includes(t)) {{ s += 2; why.push(t); }} }});
    groups.forEach(g => {{ const hit = SYN[g].filter(w => c.text.includes(w)); if (hit.length) {{ s += 3; why.push(g); }} }});
    wantCity.forEach(ct => {{ if (c.city.toLowerCase().includes(ct)) {{ s += 2; why.push(ct); }} }});
    if (s > 0) {{ if (c.hire) {{ s += 1 + Math.min(c.hire, 10) / 10; why.push('hiring now'); }} res.push({{ ...c, s, why: [...new Set(why)] }}); }}
  }});
  res.sort((a, b) => b.s - a.s);
  const top = res.slice(0, 12);
  if (!top.length) {{ out.innerHTML = '<p style="color:var(--mut);margin-top:14px">No matches. Try healthcare, fintech, AI, software, or sales.</p>'; return; }}
  out.innerHTML = '<p style="color:var(--mut);font-size:14px;margin:14px 0 10px">' + top.length + ' best matches from ' + pool.length + ' companies</p><div class="ma-res">'
    + top.map(c => {{
      const tc = c.t === 'YC' ? 'tag-a' : c.t === 'Funded' ? 'tag-v' : 'tag-g';
      return `<div class="ma-rc">
        <div class="rc-name">${{esc(c.n)}}</div>
        <div class="rc-loc">${{esc(c.city || 'Location n/a')}}</div>
        ${{c.meta.map(m => '<div class="rc-meta">' + esc(m) + '</div>').join('')}}
        <div style="margin-top:8px">
          <span class="tag ${{tc}}">${{esc(c.t)}}</span>
          ${{c.hire ? '<span class="tag tag-g">hiring · ' + c.hire + '</span>' : ''}}
          ${{c.why.slice(0, 3).map(w => '<span class="tag">' + esc(w) + '</span>').join('')}}
        </div>
      </div>`;
    }}).join('') + '</div>';
}}

['Healthtech or biotech','Fintech in Boston','AI agents','Software & cloud','Sales or marketing','Robotics & hardware'].forEach(t => {{
  const b = document.createElement('button');
  b.className = 'ma-chip'; b.textContent = t;
  b.onclick = () => {{ $('matchQ').value = t; runMatch(); }};
  $('matchChips').appendChild(b);
}});
$('matchQ').addEventListener('keydown', e => {{ if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) runMatch(); }});

/* init — wait for DOM to be fully attached before populating */
function _maInit() {{
  if (!document.getElementById('kpiGrid')) {{
    setTimeout(_maInit, 80);   /* retry until Marimo has attached the HTML */
    return;
  }}
  buildKPIs();
  buildTables();
  if (window.Chart) {{
    drawOverview();
  }} else {{
    var s = document.createElement('script');
    s.src = 'https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js';
    s.onload = function() {{ if (CUR === 'overview') drawOverview(); }};
    s.onerror = function() {{ console.warn('Chart.js CDN blocked — charts unavailable'); }};
    document.head.appendChild(s);
  }}
}}
_maInit();
</script>
""")

if __name__ == "__main__":
    app.run()
