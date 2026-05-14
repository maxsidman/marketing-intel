#!/usr/bin/env python3
"""marketing-intel: Scrape a company website and score its messaging with Claude."""

import argparse
import json
import re
import sys
from datetime import datetime

import anthropic
from playwright.sync_api import sync_playwright


def scrape_website(url: str) -> dict:
    """Use Playwright to extract messaging signals from the homepage."""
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
            page.wait_for_timeout(2000)  # let JS hydrate

            data = {}

            # --- Headline: first h1, falling back to og:title ---
            h1 = page.query_selector("h1")
            data["headline"] = h1.inner_text().strip() if h1 else ""
            if not data["headline"]:
                og = page.query_selector('meta[property="og:title"]')
                data["headline"] = og.get_attribute("content").strip() if og else ""

            # --- Subheadline: first h2 or a prominent subtitle element ---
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

            # --- Primary CTA: first prominent button/link in hero area ---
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

            # --- Nav structure: top-level nav links ---
            nav_links = page.query_selector_all("nav a, header nav a, [role='navigation'] a")
            nav_texts = []
            seen_nav = set()
            for el in nav_links:
                text = el.inner_text().strip()
                if text and text not in seen_nav and len(text) < 60:
                    seen_nav.add(text)
                    nav_texts.append(text)
            data["nav_structure"] = nav_texts[:12]

            # --- Persona language: "for [noun]" patterns anywhere on page ---
            page_text = page.inner_text("body")
            persona_pattern = re.compile(
                r"\bfor\s+([A-Z][a-zA-Z\s]{2,30}|[a-z]{3,}(?:\s+[a-z]{3,}){0,2})\b",
                re.IGNORECASE,
            )
            persona_matches = persona_pattern.findall(page_text)
            stop = {"the", "a", "an", "your", "our", "free", "you", "us", "me", "all"}
            personas = []
            seen_p: set = set()
            for m in persona_matches:
                clean = m.strip().lower()
                if clean not in stop and clean not in seen_p and len(clean) > 2:
                    seen_p.add(clean)
                    personas.append(m.strip())
            data["persona_language"] = personas[:15]

            # --- Full above-the-fold text for richer analysis ---
            data["page_excerpt"] = page_text[:4000]

        finally:
            browser.close()

    return data


def analyze_with_claude(company: str, url: str, scraped: dict) -> dict:
    """Send scraped data to Claude and get a structured assessment."""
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
    {{
      "priority": 1,
      "title": "<short action title>",
      "problem": "<what is weak or missing>",
      "fix": "<specific, actionable change to make>"
    }},
    {{
      "priority": 2,
      "title": "<short action title>",
      "problem": "<what is weak or missing>",
      "fix": "<specific, actionable change to make>"
    }},
    {{
      "priority": 3,
      "title": "<short action title>",
      "problem": "<what is weak or missing>",
      "fix": "<specific, actionable change to make>"
    }}
  ],
  "overall_summary": "<2-3 sentence synthesis of the messaging posture>"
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


def score_bar(score: int, max_score: int = 10) -> str:
    filled = round(score / max_score * 10)
    return "█" * filled + "░" * (10 - filled)


def render_markdown(company: str, url: str, scraped: dict, analysis: dict) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    scores = analysis["scores"]
    rationale = analysis.get("score_rationale", {})
    recs = analysis["recommendations"]
    summary = analysis.get("overall_summary", "")

    vp = scores["value_proposition_clarity"]
    icp = scores["icp_specificity"]
    diff = scores["messaging_differentiation"]
    overall = round((vp + icp + diff) / 3, 1)

    lines = [
        f"# Marketing Intelligence Report: {company}",
        f"**URL:** {url}  ",
        f"**Generated:** {now}",
        "",
        "---",
        "",
        "## Scraped Signals",
        "",
        "| Signal | Extracted Value |",
        "|--------|----------------|",
        f"| Headline | {scraped.get('headline') or '*(not found)*'} |",
        f"| Subheadline | {scraped.get('subheadline') or '*(not found)*'} |",
        f"| Primary CTA | {scraped.get('primary_cta') or '*(not found)*'} |",
        f"| Nav items | {', '.join(scraped.get('nav_structure', [])) or '*(none)*'} |",
        f"| Persona language | {', '.join(scraped.get('persona_language', [])) or '*(none detected)*'} |",
        "",
        "---",
        "",
        "## Messaging Scores",
        "",
        f"**Overall: {overall}/10**",
        "",
        "| Dimension | Score | Bar |",
        "|-----------|-------|-----|",
        f"| Value Proposition Clarity | {vp}/10 | `{score_bar(vp)}` |",
        f"| ICP Specificity | {icp}/10 | `{score_bar(icp)}` |",
        f"| Messaging Differentiation | {diff}/10 | `{score_bar(diff)}` |",
        "",
    ]

    if rationale:
        lines += [
            "### Score Rationale",
            "",
            f"**Value Proposition Clarity ({vp}/10):** {rationale.get('value_proposition_clarity', '')}",
            "",
            f"**ICP Specificity ({icp}/10):** {rationale.get('icp_specificity', '')}",
            "",
            f"**Messaging Differentiation ({diff}/10):** {rationale.get('messaging_differentiation', '')}",
            "",
        ]

    lines += [
        "---",
        "",
        "## Top 3 Recommendations",
        "",
    ]

    for rec in recs:
        lines += [
            f"### {rec['priority']}. {rec['title']}",
            "",
            f"**Problem:** {rec['problem']}",
            "",
            f"**Fix:** {rec['fix']}",
            "",
        ]

    if summary:
        lines += [
            "---",
            "",
            "## Summary",
            "",
            summary,
            "",
        ]

    lines += [
        "---",
        "",
        "*Report generated by marketing-intel using Claude claude-opus-4-7*",
    ]

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Scrape a company homepage and score its marketing messaging with Claude.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python marketing_intel.py "Acme Corp" https://acme.com
  python marketing_intel.py "Stripe" https://stripe.com --output report.md
  python marketing_intel.py "Linear" https://linear.app --json
""",
    )
    parser.add_argument("company", help="Company name (e.g. 'Stripe')")
    parser.add_argument("url", help="Homepage URL (e.g. https://stripe.com)")
    parser.add_argument("--output", "-o", metavar="FILE", help="Write report to a file")
    parser.add_argument(
        "--json", dest="json_only", action="store_true", help="Output raw JSON instead of markdown"
    )
    parser.add_argument(
        "--scrape-only", action="store_true", help="Only scrape — skip Claude analysis"
    )
    args = parser.parse_args()

    url = args.url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    print(f"[1/3] Scraping {url} ...", file=sys.stderr)
    try:
        scraped = scrape_website(url)
    except Exception as e:
        print(f"Error during scraping: {e}", file=sys.stderr)
        sys.exit(1)

    if args.scrape_only:
        print(json.dumps(scraped, indent=2))
        return

    print("[2/3] Analyzing with Claude ...", file=sys.stderr)
    try:
        analysis = analyze_with_claude(args.company, url, scraped)
    except json.JSONDecodeError as e:
        print(f"Claude returned invalid JSON: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error during Claude analysis: {e}", file=sys.stderr)
        sys.exit(1)

    print("[3/3] Generating report ...", file=sys.stderr)

    if args.json_only:
        output = json.dumps({"scraped": scraped, "analysis": analysis}, indent=2)
    else:
        output = render_markdown(args.company, url, scraped, analysis)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Report written to {args.output}", file=sys.stderr)
    else:
        print(output)


if __name__ == "__main__":
    main()
