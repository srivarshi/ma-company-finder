# Your project's name

## The Plan

## The Plan

**Who it is for.** Students, job seekers, and anyone curious about the Massachusetts business landscape, whether they want to work at, invest in, or learn about companies they have never heard of. The person outside this course who will try it is a Babson student looking for companies in their field that are actively hiring.

**What they do and what they see.** The user types a natural language description of what they are looking for, such as "small healthcare companies in Worcester that are hiring" or "mid-size tech companies near Boston." The AI step parses that sentence into filters for industry, city, and company size which go into a SQL query as parameters. The user sees a table of matching companies, how many open roles each has, and when they last posted a job, along with a short AI-generated summary explaining why a company might be worth exploring.

**Real data.** The job_postings table holds real data pulled from the Adzuna API using Python. Adzuna provides live job listings filtered to Massachusetts, including company name, job title, location, and date posted. The source is https://developer.adzuna.com.

**Tables and the join.** The product uses two tables: companies, built from the Massachusetts Secretary of State business registry (corp.sec.state.ma.us), which holds company name, city, and entity type; and job_summary, derived from the Adzuna job postings, which holds the number of open roles and the most recent posting date per company. The SQL query joins companies to job_summary on company name to show which registered MA companies are actively hiring and in what volume.

**The AI step.** A model receives the sentence the user typed and returns structured values — industry keyword, city, and size that are passed into the SQL query as parameters. This lets anyone search in plain English without knowing how the data is structured, which is the core of what makes the product useful.
## How to use it

1. Open this folder in a terminal.
2. `uv sync`
3. `uv run marimo run <your-notebook>.py`, with the path to your notebook in place of `<your-notebook>.py`, angle brackets included.
