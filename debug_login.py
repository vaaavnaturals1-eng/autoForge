import os
import sys
sys.path.insert(0, '.')

from scraper.posts import LinkedInPostScraper
from playwright.sync_api import sync_playwright
import time

os.environ["LINKEDIN_STORAGE_STATE"] = "C:/Users/dssri/Desktop/autoForge/scraper/storage_state.json"

scraper = LinkedInPostScraper(headless=False)  # visible browser
print("Launching browser...")
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False, args=[
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-infobars",
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ])
    context_kwargs = {}
    if os.path.exists(scraper.storage_state_path):
        context_kwargs["storage_state"] = scraper.storage_state_path
    context = browser.new_context(**context_kwargs)
    page = context.new_page()
    print("Going to LinkedIn feed...")
    page.goto("https://www.linkedin.com/feed/", timeout=60000)
    page.wait_for_timeout(5000)
    print(f"Current URL: {page.url}")
    if "login" in page.url or "authwall" in page.url:
        print("Redirected to login - session not valid")
    else:
        print("Seems logged in!")
        # Take a screenshot for verification
        page.screenshot(path="linkedin_test.png")
        print("Screenshot saved as linkedin_test.png")
    browser.close()