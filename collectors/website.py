"""Playwright scraper: homepage copy, structure, and signals."""

import re
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright


def collect(url: str) -> dict:
    result = {"source": "website", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "error": None}
    try:
        result["data"] = _scrape(url)
    except Exception as e:
        result["error"] = str(e)
    return result


def _scrape(url: str) -> dict:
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
            page.wait_for_timeout(2000)

            data = {}

            # Headline
            h1 = page.query_selector("h1")
            data["headline"] = h1.inner_text().strip() if h1 else ""
            if not data["headline"]:
                og = page.query_selector('meta[property="og:title"]')
                data["headline"] = og.get_attribute("content").strip() if og else ""

            # Meta description
            meta_desc = page.query_selector('meta[name="description"]')
            data["meta_description"] = meta_desc.get_attribute("content").strip() if meta_desc else ""

            # Subheadline
            sub_candidates = page.query_selector_all(
                "h2, [class*='subtitle'], [class*='subhead'], [class*='tagline'], "
                "[class*='hero'] p, [class*='banner'] p"
            )
            data["subheadline"] = ""
            for el in sub_candidates[:5]:
                text = el.inner_text().strip()
                if 10 < len(text) < 300:
                    data["subheadline"] = text
                    break

            # Primary CTA
            cta_candidates = page.query_selector_all(
                "a[class*='cta'], a[class*='button'], a[class*='btn'], "
                "button[class*='cta'], button[class*='primary'], "
                "[class*='hero'] a, [class*='banner'] a, header a"
            )
            data["primary_cta"] = ""
            seen: set = set()
            for el in cta_candidates:
                text = el.inner_text().strip()
                if text and text not in seen and len(text) < 80:
                    seen.add(text)
                    data["primary_cta"] = text
                    break

            # Secondary CTAs
            secondary = []
            for el in cta_candidates[1:6]:
                text = el.inner_text().strip()
                if text and text not in seen and len(text) < 80:
                    seen.add(text)
                    secondary.append(text)
            data["secondary_ctas"] = secondary

            # Nav structure
            nav_links = page.query_selector_all("nav a, header nav a, [role='navigation'] a")
            nav_texts, seen_nav = [], set()
            for el in nav_links:
                text = el.inner_text().strip()
                if text and text not in seen_nav and len(text) < 60:
                    seen_nav.add(text)
                    nav_texts.append(text)
            data["nav_structure"] = nav_texts[:12]

            # Footer links (signal product breadth)
            footer_links = page.query_selector_all("footer a")
            footer_texts, seen_f = [], set()
            for el in footer_links:
                text = el.inner_text().strip()
                if text and text not in seen_f and len(text) < 60:
                    seen_f.add(text)
                    footer_texts.append(text)
            data["footer_links"] = footer_texts[:20]

            # Persona language
            page_text = page.inner_text("body")
            persona_pattern = re.compile(
                r"\bfor\s+([A-Z][a-zA-Z\s]{2,30}|[a-z]{3,}(?:\s+[a-z]{3,}){0,2})\b",
                re.IGNORECASE,
            )
            stop = {"the", "a", "an", "your", "our", "free", "you", "us", "me", "all"}
            personas, seen_p = [], set()
            for m in persona_pattern.findall(page_text):
                clean = m.strip().lower()
                if clean not in stop and clean not in seen_p and len(clean) > 2:
                    seen_p.add(clean)
                    personas.append(m.strip())
            data["persona_language"] = personas[:15]

            # All h2/h3 headings (signal content themes)
            headings = []
            for el in page.query_selector_all("h2, h3"):
                text = el.inner_text().strip()
                if text and len(text) < 120:
                    headings.append(text)
            data["page_headings"] = headings[:20]

            # Social links in footer/nav
            social_links = []
            for el in page.query_selector_all("a[href*='linkedin'], a[href*='twitter'], a[href*='x.com'], a[href*='youtube'], a[href*='instagram']"):
                href = el.get_attribute("href") or ""
                if href:
                    social_links.append(href)
            data["social_links"] = list(dict.fromkeys(social_links))[:6]

            data["page_excerpt"] = page_text[:5000]

        finally:
            browser.close()

    return data
