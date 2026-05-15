"""G2 + Capterra public listing scraper for competitive context."""

import re
import urllib.parse
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright


def collect(company: str, url: str) -> dict:
    result = {"source": "competitive", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "error": None}
    try:
        result["data"] = _scrape(company)
    except Exception as e:
        result["error"] = str(e)
    return result


def _scrape(company: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )
        try:
            g2_data = _scrape_g2(context, company)
            capterra_data = _scrape_capterra(context, company)
        finally:
            browser.close()

    competitors = list(dict.fromkeys(
        g2_data.get("competitors", []) + capterra_data.get("competitors", [])
    ))

    categories = list(dict.fromkeys(
        g2_data.get("categories", []) + capterra_data.get("categories", [])
    ))

    return {
        "g2": g2_data,
        "capterra": capterra_data,
        "combined_competitors": competitors[:10],
        "combined_categories": categories[:5],
    }


def _scrape_g2(context, company: str) -> dict:
    page = context.new_page()
    query = urllib.parse.quote(company)
    search_url = f"https://www.g2.com/search?query={query}"

    try:
        page.goto(search_url, wait_until="domcontentloaded", timeout=25_000)
        page.wait_for_timeout(2000)

        page_text = page.inner_text("body")
        data = {"search_url": search_url, "found": False}

        # Find the first product card matching the company
        product_cards = page.query_selector_all(
            "[class*='product'], [class*='listing'], [data-test*='product']"
        )

        for card in product_cards[:3]:
            card_text = card.inner_text().strip()
            if company.lower().split()[0] in card_text.lower():
                data["found"] = True
                lines = [l.strip() for l in card_text.split("\n") if l.strip()]
                data["name"] = lines[0] if lines else ""
                data["description"] = " ".join(lines[1:3]) if len(lines) > 1 else ""

                # Rating
                rating_el = card.query_selector("[class*='rating'], [class*='stars']")
                data["rating"] = rating_el.inner_text().strip() if rating_el else ""

                # Review count
                review_match = re.search(r"([\d,]+)\s*reviews?", card_text, re.IGNORECASE)
                data["review_count"] = review_match.group(0) if review_match else ""
                break

        # Categories from breadcrumbs or filters
        categories = []
        for el in page.query_selector_all("[class*='category'], [class*='breadcrumb'] a"):
            text = el.inner_text().strip()
            if text and len(text) < 60:
                categories.append(text)
        data["categories"] = list(dict.fromkeys(categories))[:5]

        # Competitors (often listed in sidebar)
        competitors = []
        for el in page.query_selector_all("[class*='competitor'], [class*='alternative'] a"):
            text = el.inner_text().strip()
            if text and text.lower() != company.lower() and len(text) < 60:
                competitors.append(text)
        data["competitors"] = list(dict.fromkeys(competitors))[:8]

        data["page_excerpt"] = page_text[:2000]
        return data

    except Exception as e:
        return {"error": str(e), "search_url": search_url}
    finally:
        page.close()


def _scrape_capterra(context, company: str) -> dict:
    page = context.new_page()
    query = urllib.parse.quote(company)
    search_url = f"https://www.capterra.com/search/?query={query}"

    try:
        page.goto(search_url, wait_until="domcontentloaded", timeout=25_000)
        page.wait_for_timeout(2000)

        page_text = page.inner_text("body")
        data = {"search_url": search_url, "found": False}

        listing_cards = page.query_selector_all(
            "[class*='listing'], [class*='product-card'], article, [data-testid*='product']"
        )

        for card in listing_cards[:3]:
            card_text = card.inner_text().strip()
            if company.lower().split()[0] in card_text.lower():
                data["found"] = True
                lines = [l.strip() for l in card_text.split("\n") if l.strip()]
                data["name"] = lines[0] if lines else ""
                data["description"] = " ".join(lines[1:3]) if len(lines) > 1 else ""

                rating_match = re.search(r"(\d\.\d)\s*/\s*5", card_text)
                data["rating"] = rating_match.group(0) if rating_match else ""

                review_match = re.search(r"([\d,]+)\s*reviews?", card_text, re.IGNORECASE)
                data["review_count"] = review_match.group(0) if review_match else ""
                break

        categories = []
        for el in page.query_selector_all("[class*='category'] a, [class*='tag']"):
            text = el.inner_text().strip()
            if text and len(text) < 60:
                categories.append(text)
        data["categories"] = list(dict.fromkeys(categories))[:5]

        competitors = []
        for el in page.query_selector_all("[class*='alternative'] a, [class*='compare'] a"):
            text = el.inner_text().strip()
            if text and text.lower() != company.lower() and len(text) < 60:
                competitors.append(text)
        data["competitors"] = list(dict.fromkeys(competitors))[:8]

        data["page_excerpt"] = page_text[:2000]
        return data

    except Exception as e:
        return {"error": str(e), "search_url": search_url}
    finally:
        page.close()
