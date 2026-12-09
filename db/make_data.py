import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

app_id = os.getenv("ADZUNA_APP_ID")
app_key = os.getenv("ADZUNA_APP_KEY")

# Broad MA city searches for general landscape
city_searches = [
    {"where": "Boston, Massachusetts"},
    {"where": "Cambridge, Massachusetts"},
    {"where": "Somerville, Massachusetts"},
    {"where": "Worcester, Massachusetts"},
    {"where": "Lowell, Massachusetts"},
    {"where": "Springfield, Massachusetts"},
    {"where": "Newton, Massachusetts"},
    {"where": "Quincy, Massachusetts"},
    {"where": "Waltham, Massachusetts"},
    {"where": "Framingham, Massachusetts"},
]

# Startup/tech keyword searches in Boston & Cambridge
startup_searches = [
    {"where": "Boston, Massachusetts",   "what": "software engineer"},
    {"where": "Boston, Massachusetts",   "what": "product manager"},
    {"where": "Boston, Massachusetts",   "what": "data scientist"},
    {"where": "Boston, Massachusetts",   "what": "startup"},
    {"where": "Boston, Massachusetts",   "what": "growth marketing"},
    {"where": "Boston, Massachusetts",   "what": "venture"},
    {"where": "Cambridge, Massachusetts","what": "software engineer"},
    {"where": "Cambridge, Massachusetts","what": "product manager"},
    {"where": "Cambridge, Massachusetts","what": "biotech"},
    {"where": "Cambridge, Massachusetts","what": "machine learning"},
    {"where": "Somerville, Massachusetts","what": "software engineer"},
    {"where": "Waltham, Massachusetts",  "what": "software engineer"},
    {"where": "Boston, Massachusetts",   "what": "SaaS"},
    {"where": "Boston, Massachusetts",   "what": "fintech"},
    {"where": "Boston, Massachusetts",   "what": "healthtech"},
]

all_postings = []
seen_ids = set()

def fetch_pages(searches, pages=5, label=""):
    for search in searches:
        city = search["what"] + " @ " + search["where"] if "what" in search else search["where"]
        print(f"\n{label} Fetching: {city}")
        for page in range(1, pages + 1):
            url = f"https://api.adzuna.com/v1/api/jobs/us/search/{page}"
            params = {
                "app_id": app_id,
                "app_key": app_key,
                "where": search["where"],
                "results_per_page": 50,
                "content-type": "application/json"
            }
            if "what" in search:
                params["what"] = search["what"]

            response = requests.get(url, params=params)
            data = response.json()
            results = data.get("results", [])

            new = [p for p in results if p.get("id") not in seen_ids]
            for p in new:
                seen_ids.add(p.get("id"))
            all_postings.extend(new)

            print(f"  Page {page}: {len(results)} results ({len(new)} new) | Total: {len(all_postings)}")
            if len(results) < 50:
                break

fetch_pages(city_searches, pages=5, label="[City]")
fetch_pages(startup_searches, pages=3, label="[Startup]")

print(f"\n✅ Total unique postings collected: {len(all_postings)}")

os.makedirs("db/data", exist_ok=True)
with open("db/data/ma_job_postings.json", "w") as f:
    json.dump(all_postings, f)

print("Saved to db/data/ma_job_postings.json")
