import os
import sys
sys.path.insert(0, '.')

from scraper.posts import scrape_linkedin_posts

os.environ["LINKEDIN_STORAGE_STATE"] = r"C:\Users\dssri\Desktop\autoForge\scraper\storage_state.json"
# optional: set DATABASE_URL to dummy to avoid DB errors if we don't want to write
os.environ["DATABASE_URL"] = "postgresql://autoforge:dummy@127.0.0.1:5432/autoforge"

print("Testing scrape for 'Playwright hiring' with 2 posts...")
jobs = scrape_linkedin_posts(query="Playwright hiring", max_posts=2, date_filter="past-24h")
print(f"Found {len(jobs)} jobs")
for i, j in enumerate(jobs[:2]):
    print(f"- {i}: {j.get('author_name')}: {j.get('extracted_email')}")
    print(f"  Post URL: {j.get('post_url')}")
    print(f"  Snippet: {j.get('full_text')[:100]}...")