from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://www.linkedin.com/login")
    input("Log in until you see your feed, then press Enter here... ")
    context.storage_state(path="scraper/storage_state.json")
    browser.close()
