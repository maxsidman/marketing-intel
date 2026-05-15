#!/usr/bin/env python3
"""marketing-intel web app — Flask front-end for the CLI tool."""

import json
import os
import re
import threading
from datetime import datetime

import anthropic
from flask import Flask, render_template, request, jsonify
from playwright.sync_api import sync_playwright

app = Flask(__name__)


# ── Scraping ──────────────────────────────────────────────────────────────────

def scrape_website(url: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(2000)

            data = {}

            h1 = page.query_selector("h1")
            data["headline"] = h1.inner_text().strip() if h1 else ""
            if not data["headline"]:
                og = page.query_selector('meta[property="og:title"]')
                data["headline"] = og.get_attribute("content").strip() if og else ""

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

            cta_candidates = page.query_selector_all(
                "a[class*='cta'], a[class*='button'], a[class*='btn'], "
                "button[class*='cta'], button[class*='primary'], "
                "[class*='hero'] a, [class*='banner'] a, header a"
            )
            data["primary_cta"] = ""
            seen = set()
            for el in cta_candidates:
                text = el.inner_text().strip()
                if text and text not in seen and len(text) < 80:
                    seen.add(text)
                    data["primary_cta"] = text
                    break

            nav_links = page.query_selector_all("nav a, header nav a, [role='navigation'] a")
            nav_texts = []
            seen_nav = set()
            for el in nav_links:
                text = el.inner_text().strip()
                if text and text not in seen_nav and len(text) < 60:
                    seen_nav.add(text)
                    nav_texts.append(text)
            data["nav_structure"] = nav_texts[:12]

            page_text = page.inner_text("body")
            persona_pattern = re.compile(
                r"\bfor\s+([A-Z][a-zA-Z\s]{2,30}|[a-z]{3,}(?:\s+[a-z]{3,}){0,2})\b",
                re.IGNORECASE,
            )
            persona_matches = persona_pattern.findall(page_text)
            stop = {"the", "a", "an", "your", "our", "free", "you", "us", "me", "all"}
            personas, seen_p = [], set()
            for m in persona_matches:
                clean = m.strip().lower()
                if clean not in stop and clean not in seen_p and len(clean) > 2:
                    seen_p.add(clean)
                    personas.append(m.strip())
            data["persona_language"] = personas[:15]
            data["page_excerpt"] = page_text[:4000]
        finally:
            browser.close()
    return data


# ── Claude analysis ───────────────────────────────────────────────────────────

def analyze_with_claude(company: str, url: str, scraped: dict) -> dict:
    client = anthropic.Anthropic()
    prompt = f"""You are a B2B marketing strategist specializing in positioning and messaging.

Analyze the following homepage data for **{company}** ({url}) and return a JSON object.

=== SCRAPED DATA ===
Headline: {scraped.get("headline", "(none)")}
Subheadline: {scraped.get("subheadline", "(none)")}
Primary CTA: {scraped.get("primary_cta", "(none)")}
Nav structure: {", ".join(scraped.get("nav_structure", [])) or "(none)"}
Persona language found: {", ".join(scraped.get("persona_language", [])) or "(none detected)"}

Page excerpt (first 4000 chars):
{scraped.get("page_excerpt", "")}
=== END DATA ===

Return ONLY valid JSON with this exact schema — no markdown fences, no extra text:

{{
  "scores": {{
    "value_proposition_clarity": <integer 1-10>,
    "icp_specificity": <integer 1-10>,
    "messaging_differentiation": <integer 1-10>
  }},
  "score_rationale": {{
    "value_proposition_clarity": "<1-2 sentence explanation>",
    "icp_specificity": "<1-2 sentence explanation>",
    "messaging_differentiation": "<1-2 sentence explanation>"
  }},
  "recommendations": [
    {{"priority": 1, "title": "<short action title>", "problem": "<what is weak>", "fix": "<specific change>"}},
    {{"priority": 2, "title": "<short action title>", "problem": "<what is weak>", "fix": "<specific change>"}},
    {{"priority": 3, "title": "<short action title>", "problem": "<what is weak>", "fix": "<specific change>"}}
  ],
  "overall_summary": "<2-3 sentence synthesis>"
}}"""

    message = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = message.content[0].text.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json()
    company = data.get("company", "").strip()
    url = data.get("url", "").strip()

    if not company or not url:
        return jsonify({"error": "Company name and URL are required."}), 400

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    api_key = data.get("api_key", "").strip() or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return jsonify({"error": "Anthropic API key is required."}), 400
    os.environ["ANTHROPIC_API_KEY"] = api_key

    try:
        scraped = scrape_website(url)
    except Exception as e:
        return jsonify({"error": f"Scraping failed: {e}"}), 500

    try:
        analysis = analyze_with_claude(company, url, scraped)
    except Exception as e:
        return jsonify({"error": f"Claude analysis failed: {e}"}), 500

    return jsonify({"scraped": scraped, "analysis": analysis, "company": company, "url": url})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
