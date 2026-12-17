# Class Feedback — Checkpoint 6

## The Input & What Happened

**Input given:** "looking for startups in healthtech hiring for product roles in Boston"  
**My prediction:** Top results would be healthtech companies in Boston with product roles  
**What the product showed:** Returned funded and YC healthtech companies with matching roles — AI summary appeared above results describing the kind of company that fits

---

## Questions I Was Asked

- **How do you know the numbers on the dashboard are right?**  
  Answered: KPIs come directly from DuckDB COUNT queries on the raw tables. I verified the join count two ways — SQL INNER JOIN and Python set intersection — and both returned the same number (Section 4 in the README).

- **What does your product show if the AI API returns an error?**  
  Answered: It falls back silently to keyword matching and still returns results — the user sees the same cards, just without the blue AI summary line at the top.

- **Which tables does your query join? On which column?**  
  Answered: Three tables — `crunchbase_companies`, `job_postings`, and `yc_companies` — joined on `company_name`, lowercased on both sides with `LOWER()` to handle inconsistent casing across sources.

---

## "I Would Want" Feedback from Classmates

- "As a job seeker, I would want a **city filter** alongside the industry filter — location is usually my first requirement before industry."
- "As a user, I would want to see **job posting dates** and a flag for potentially stale or expired listings so I don't waste time applying to inactive postings."
- "As a first-time visitor, I would want **Find My Match to be the landing page** — it's the most useful feature and should be the first thing I see." *(Pam also suggested this.)*
- "As a job seeker, I would want to **upload my resume or LinkedIn profile** instead of typing a description — it would give the AI more to work with."
- "As a user, I would want the app to **surface companies with high recent hiring activity** (last 1–2 months) and deprioritize or flag companies that haven't posted in a while."

---

## Other Feedback Noted

- Peer noted interest in **periodic data refresh** to capture new job postings as they come in (dashboard currently shows a snapshot)
- Visual design praised — "pretty," good color use; noted significant time invested in aesthetics
- Coverage depth appreciated: startups, funding models, multiple roles per listing all represented
