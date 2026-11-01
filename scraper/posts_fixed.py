import os
import json
import logging
import re
import hashlib
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright
from dotenv import load_dotenv
from scraper.extractor import semantic_extract_job

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dotenv_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path)

logger = logging.getLogger(__name__)


class SessionExpired(Exception):
    pass


LINKEDIN_BASE = "https://www.linkedin.com"

def absolute_url(url):
    if not url:
        return None
    url = url.strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return urljoin(LINKEDIN_BASE, url)
    return url

class LinkedInPostScraper:
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.storage_state_path = os.getenv("LINKEDIN_STORAGE_STATE", os.path.join(project_root, "scraper", "storage_state.json"))
        print(f"[DEBUG] Using storage state path: {self.storage_state_path}")

    def search_posts(self, keywords: str, max_posts: int = 20, known_ids=()) -> list:
        posts = []
        encoded_keywords = keywords.replace(" ", "%20")
        url = f"https://www.linkedin.com/search/results/content/?keywords={encoded_keywords}&origin=GLOBAL_SEARCH_HEADER&datePosted=%5B%22past-24h%22%5D"

        logger.info(f"Opening browser session for LinkedIn feed content search: '{keywords}'")

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=self.headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-infobars",
                    "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ]
            )

            context_kwargs = {}
            if os.path.exists(self.storage_state_path):
                context_kwargs["storage_state"] = self.storage_state_path

            context = browser.new_context(**context_kwargs)
            page = context.new_page()

            try:
                page.goto(url, timeout=60000)
                page.wait_for_timeout(6000)

                if "login" in page.url or "authwall" in page.url:
                    raise SessionExpired("LinkedIn session expired or unauthenticated.")

                logger.info("Scrolling to load feed posts...")
                for _ in range(4):
                    page.evaluate("window.scrollBy(0, 1500)")
                    page.wait_for_timeout(2000)

                selectors = ["div[role='listitem']", "div.feed-shared-update-v2", "article"]
                post_cards = []
                for sel in selectors:
                    cards = page.locator(sel).all()
                    if cards:
                        post_cards = cards
                        break

                for idx, card in enumerate(post_cards[:max_posts]):
                    try:
                        # 1. Strict exclusion rules check
                        card_html = card.inner_html()
                        text = card.inner_text().strip()
                        if len(text) < 30:
                            continue

                        # Check for job listing indicators or /jobs/view/ links
                        link_elems = card.locator("a[href]").all()
                        candidate_links = []
                        mailto_links = []
                        is_job_listing = False

                        for link in link_elems:
                            href = link.get_attribute("href")
                            if href:
                                abs_href = absolute_url(href)
                                candidate_links.append(abs_href)
                                if href.startswith("mailto:"):
                                    m_email = href.replace("mailto:", "").split("?")[0]
                                    if m_email not in mailto_links:
                                        mailto_links.append(m_email)
                                if "/jobs/view/" in href or "/jobs/" in href:
                                    is_job_listing = True

                        if is_job_listing:
                            logger.info(f"Skipping dedicated job listing or /jobs/ link in card {idx}")
                            continue

                        # Check for Easy Apply or job card specific controls
                        lower_text = text.lower()
                        if "easy apply" in lower_text or "apply to this job" in lower_text:
                            # Verify if it's a dedicated job card rather than a normal feed post mentioning apply
                            if "about the job" in lower_text or "about the role" in lower_text or card.locator("button:has-text('Easy Apply')").count() > 0:
                                logger.info(f"Skipping dedicated job card with application control in card {idx}")
                                continue

                        # Try to click "see more" / "more" to expand truncated text if practical
                        try:
                            see_more_btn = card.locator("button.feed-shared-inline-show-more-text__see-more-less-toggle, button:has-text('...more'), button:has-text('see more')").first
                            if see_more_btn.is_visible():
                                see_more_btn.click(timeout=1000)
                                page.wait_for_timeout(500)
                                text = card.inner_text().strip()
                        except Exception:
                            pass

                        post_id = "post_" + hashlib.sha1(text[:400].encode()).hexdigest()[:16]
                        if post_id in known_ids:
                            continue

                                                # Capture post URL / identifier using UI menu method
                                                post_url = None
                                                known_method = None

                                                try:
                                                    # Grant clipboard permissions for LinkedIn origin
                                                    context.grant_permissions(['clipboard-read', 'clipboard-write'], origins=['https://www.linkedin.com'])
                                                    # Scroll card into view
                                                    card.evaluate('element => element.scrollIntoView({behavior: "smooth", block: "center"})')
                                                    page.wait_for_timeout(200)
                                                    # Find the control menu button
                                                    menu_btn = card.locator('button[aria-label^="Open control menu for post"]').first
                                                    if menu_btn.is_visible():
                                                        menu_btn.click(timeout=2000)
                                                        # Wait for menu to appear
                                                        page.wait_for_selector('div[role="menu"]', timeout=3000)
                                                        # Find "Copy link to post" item
                                                        copy_item = page.locator('div[role="menu"] >> text="Copy link to post"').first
                                                        if copy_item.is_visible():
                                                            copy_item.click(timeout=2000)
                                                            page.wait_for_timeout(300)
                                                            # Read clipboard
                                                            clipboard_text = page.evaluate("() => navigator.clipboard.readText()")
                                                            if clipboard_text:
                                                                post_url = clipboard_text.strip()
                                                                # Remove query string
                                                                if '?' in post_url:
                                                                    post_url = post_url.split('?')[0]
                                                                known_method = 'menu'
                                                        # Close menu by pressing Escape
                                                        try:
                                                            page.keyboard.press('Escape')
                                                        except:
                                                            pass
                                                except Exception as e:
                                                    logger.debug(f"Menu-based permalink extraction failed: {e}")

                                                # Fallback to previous scanning methods if menu didn't work
                                                if not post_url:
                                                    # Scan candidate_links for typical LinkedIn post URLs
                                                    for l in candidate_links:
                                                        if l and ("/feed/update/" in l or "/posts/" in l or "/activity/" in l):
                                                            post_url = l
                                                            known_method = 'candidate_links'
                                                            break

                                                if not post_url:
                                                    # Try to read URN from data attributes
                                                    try:
                                                        for attr in ["data-id", "data-urn", "data-activity-id", "id"]:
                                                            val = card.get_attribute(attr)
                                                            if val and "activity:" in val:
                                                                match = re.search(r"activity:(\d+)", val)
                                                                if match:
                                                                    post_url = f"https://www.linkedin.com/feed/update/urn:li:activity:{match.group(1)}/"
                                                                    known_method = 'data-attr'
                                                                    break
                                                    except Exception:
                                                        pass

                                                # If still no URL, warn and keep None (will be handled later)
                                                    if not post_url:
                                                        logger.warning(f"Could not extract a valid permalink for post {post_id}. Setting post_url to None.")

                        # Author name & profile URL
                        author_name = None
                        author_profile_url = next((l for l in candidate_links if "/in/" in l), None)

                        # Try to extract author name from header if possible
                        try:
                            author_elem = card.locator(".update-components-actor__title span[aria-hidden='true'], .feed-shared-actor__name").first
                            if author_elem.is_visible():
                                author_name = author_elem.inner_text().strip()
                        except Exception:
                            pass

                        # Build raw payload for Gemini
                        raw_payload = {
                            "source": "linkedin",
                            "source_post_id": post_id,
                            "post_url": post_url,
                            "author_name": author_name,
                            "author_profile_url": author_profile_url,
                            "search_keywords": keywords,
                            "post_text": text,
                            "candidate_links": candidate_links,
                            "mailto_links": mailto_links
                        }

                        # Simple extraction without Gemini
                        # Determine if likely hiring post based on keywords
                        lower_text = text.lower()
                        hiring_indicators = ["hiring", "job opening", "we are hiring", "we're hiring", "looking for", "vacancy", "position open", "join our team", "we are seeking"]
                        is_hiring = any(indicator in lower_text for indicator in hiring_indicators)
                        # Recruiter email from mailto_links
                        recruiter_email = mailto_links[0] if mailto_links else None
                        # Recruiter name: author_name if available
                        recruiter_name = author_name
                        # Build final record
                        final_record = {
                            "source": "linkedin",
                            "source_post_id": post_id,
                            "post_url": post_url,
                            "author_name": author_name,
                            "author_profile_url": author_profile_url,
                            "posted_at": None,
                            "search_keywords": keywords,
                            "is_hiring_post": is_hiring,
                            "company": None,
                            "job_title": None,
                            "location": None,
                            "work_mode": None,
                            "employment_type": None,
                            "experience_requirement": None,
                            "salary": None,
                            "notice_period": None,
                            "skills": [],
                            "requirements": [],
                            "recruiter_name": recruiter_name,
                            "recruiter_profile_url": None,
                            "recruiter_email": recruiter_email,
                            "contact_details": [{"type": "email", "value": e} for e in mailto_links],
                            "application_url": None,
                            "description": text[:500],
                            "full_text": text
                        }
                        posts.append(final_record)
                    except Exception as e:
                        logger.warning(f"Error parsing feed post {idx}: {e}")
            finally:
                browser.close()
        return posts


def scrape_linkedin_posts(query: str, max_posts: int = 15, date_filter: str = "past-24h"):
    scraper = LinkedInPostScraper()
    return scraper.search_posts(keywords=query, max_posts=max_posts)
