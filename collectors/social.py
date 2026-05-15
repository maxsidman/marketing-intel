"""LinkedIn company page + Twitter/X public profile scraper."""

import re
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright


def collect(company: str, social_links: list[str] | None = None) -> dict:
    result = {"source": "social", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "error": None}
    try:
        linkedin_url = _find_linkedin(company, social_links or [])
        twitter_url = _find_twitter(social_links or [])

        data = {}
        if linkedin_url:
            data["linkedin"] = _scrape_linkedin(linkedin_url)
        else:
            data["linkedin"] = {"error": "No LinkedIn URL found"}

        if twitter_url:
            data["twitter"] = _scrape_twitter(twitter_url)
        else:
            data["twitter"] = {"error": "No Twitter/X URL found"}

        result["data"] = data
    except Exception as e:
        result["error"] = str(e)
    return result


def _find_linkedin(company: str, social_links: list[str]) -> str:
    for link in social_links:
        if "linkedin.com/company" in link:
            return link
    # Construct a best-guess URL from company name
    slug = re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-")
    return f"https://www.linkedin.com/company/{slug}"


def _find_twitter(social_links: list[str]) -> str:
    for link in social_links:
        if "twitter.com" in link or "x.com" in link:
            return link
    return ""


def _scrape_linkedin(url: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(2500)

            page_text = page.inner_text("body")
            data = {"url": url, "page_excerpt": page_text[:3000]}

            login_wall = any(kw in page_text.lower() for kw in ["sign in", "join now", "log in"])
            data["login_required"] = login_wall

            if not login_wall:
                # Tagline
                tagline_el = page.query_selector(
                    "[class*='tagline'], [class*='description'], h2, "
                    "[data-test='about-us__tagline']"
                )
                data["tagline"] = tagline_el.inner_text().strip() if tagline_el else ""

                # Follower count
                followers_el = page.query_selector("[class*='follower'], [class*='employees']")
                data["followers"] = followers_el.inner_text().strip() if followers_el else ""

                # Recent posts
                posts = []
                for el in page.query_selector_all("[class*='update'], [class*='post'], article"):
                    text = el.inner_text().strip()
                    if text and 20 < len(text) < 800:
                        posts.append(text[:400])
                data["recent_posts"] = posts[:5]
            else:
                # Extract what we can from the page text before the login wall
                lines = [l.strip() for l in page_text.split("\n") if l.strip() and len(l.strip()) > 10]
                data["tagline"] = lines[2] if len(lines) > 2 else ""
                data["recent_posts"] = []

        finally:
            browser.close()

    return data


def _scrape_twitter(url: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(3000)

            page_text = page.inner_text("body")
            data = {"url": url}

            login_wall = any(kw in page_text.lower() for kw in ["sign in to x", "log in to twitter", "create account"])
            data["login_required"] = login_wall

            # Bio
            bio_el = page.query_selector('[data-testid="UserDescription"], [class*="bio"]')
            data["bio"] = bio_el.inner_text().strip() if bio_el else ""

            # Handle from URL
            handle_match = re.search(r"(?:twitter|x)\.com/(@?[\w]+)", url)
            data["handle"] = handle_match.group(1) if handle_match else ""

            # Recent tweets
            tweets = []
            for el in page.query_selector_all('[data-testid="tweetText"]'):
                text = el.inner_text().strip()
                if text and len(text) > 10:
                    tweets.append(text[:400])
            data["recent_tweets"] = tweets[:8]
            data["page_excerpt"] = page_text[:2000]

        finally:
            browser.close()

    return data
