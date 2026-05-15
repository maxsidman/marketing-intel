"""LinkedIn Ad Library scraper — public, no auth required."""

import re
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright


def collect(company: str, url: str) -> dict:
    result = {"source": "linkedin_ads", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "error": None}
    try:
        result["data"] = _scrape(company)
    except Exception as e:
        result["error"] = str(e)
    return result


def _scrape(company: str) -> dict:
    search_url = f"https://www.linkedin.com/ad-library/search?companyName={company.replace(' ', '%20')}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )
        try:
            page.goto(search_url, wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(3000)

            data = {
                "search_url": search_url,
                "ad_count": 0,
                "ads": [],
                "ad_formats": [],
                "ad_headlines": [],
                "ad_body_copy": [],
                "ad_ctas": [],
            }

            page_text = page.inner_text("body")

            # Check if we hit a login wall
            if any(kw in page_text.lower() for kw in ["sign in", "join now", "log in to"]):
                data["note"] = "LinkedIn requires login to view ad library. Returning partial data from page text."

            # Try to extract ad cards
            ad_cards = page.query_selector_all(
                "[class*='ad-library'], [class*='ad-card'], [class*='sponsored'], "
                "[data-test*='ad'], article"
            )

            headlines, bodies, ctas, formats = [], [], [], []

            for card in ad_cards[:20]:
                text = card.inner_text().strip()
                if not text or len(text) < 10:
                    continue

                lines = [l.strip() for l in text.split("\n") if l.strip()]
                if lines:
                    headlines.append(lines[0][:200])
                if len(lines) > 1:
                    bodies.append(" ".join(lines[1:3])[:300])

                # CTA buttons inside card
                for btn in card.query_selector_all("button, a[class*='btn']"):
                    btn_text = btn.inner_text().strip()
                    if btn_text and len(btn_text) < 50:
                        ctas.append(btn_text)

            # Fallback: grep headlines from page text
            if not headlines:
                headline_pattern = re.compile(r'"([^"]{20,150})"')
                for m in headline_pattern.findall(page_text)[:10]:
                    headlines.append(m)

            data["ad_count"] = len(ad_cards)
            data["ad_headlines"] = list(dict.fromkeys(headlines))[:10]
            data["ad_body_copy"] = list(dict.fromkeys(bodies))[:5]
            data["ad_ctas"] = list(dict.fromkeys(ctas))[:8]
            data["page_excerpt"] = page_text[:3000]

        finally:
            browser.close()

    return data
