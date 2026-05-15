"""Claude analyzer: competitive gap analysis."""

import json
import re

import anthropic


def analyze(company: str, url: str, collected: dict) -> dict:
    result = {"analyzer": "competitive", "scores": {}, "insights": [], "recommendations": [], "error": None}
    try:
        website = collected.get("website", {}).get("data", {})
        competitive = collected.get("competitive", {}).get("data", {})
        news = collected.get("news", {}).get("data", {})

        g2 = competitive.get("g2", {})
        capterra = competitive.get("capterra", {})
        competitors = competitive.get("combined_competitors", [])
        categories = competitive.get("combined_categories", [])

        prompt = f"""You are a B2B competitive intelligence analyst. Assess competitive positioning for **{company}** ({url}).

=== COMPANY MESSAGING ===
Headline: {website.get("headline", "(none)")}
Subheadline: {website.get("subheadline", "(none)")}
Persona language: {", ".join(website.get("persona_language", [])) or "(none)"}
Page headings: {", ".join(website.get("page_headings", []))[:300] or "(none)"}

=== G2 DATA ===
Found on G2: {g2.get("found", False)}
G2 Rating: {g2.get("rating", "(none)")}
G2 Reviews: {g2.get("review_count", "(none)")}
G2 Description: {g2.get("description", "(none)")}
G2 Categories: {", ".join(g2.get("categories", [])) or "(none)"}
G2 Competitors listed: {", ".join(g2.get("competitors", [])) or "(none)"}

=== CAPTERRA DATA ===
Found on Capterra: {capterra.get("found", False)}
Capterra Rating: {capterra.get("rating", "(none)")}
Capterra Reviews: {capterra.get("review_count", "(none)")}
Capterra Categories: {", ".join(capterra.get("categories", [])) or "(none)"}
Capterra Competitors: {", ".join(capterra.get("competitors", [])) or "(none)"}

=== COMBINED ===
Category: {", ".join(categories) or "(unknown — infer from messaging)"}
Known competitors: {", ".join(competitors) or "(none found — infer likely ones)"}

=== NEWS TOPICS (signals market focus) ===
{", ".join(news.get("topics", [])) or "(none)"}

Return ONLY valid JSON, no markdown fences:
{{
  "scores": {{
    "market_presence": <1-10>,
    "review_authority": <1-10>,
    "competitive_differentiation": <1-10>,
    "category_leadership": <1-10>,
    "positioning_clarity_vs_competitors": <1-10>
  }},
  "score_rationale": {{
    "market_presence": "<1-2 sentences>",
    "review_authority": "<1-2 sentences>",
    "competitive_differentiation": "<1-2 sentences>",
    "category_leadership": "<1-2 sentences>",
    "positioning_clarity_vs_competitors": "<1-2 sentences>"
  }},
  "inferred_competitors": ["<competitor 1>", "<competitor 2>", "<competitor 3>"],
  "category": "<primary market category>",
  "differentiation_gaps": ["<gap 1>", "<gap 2>"],
  "insights": ["<insight 1>", "<insight 2>", "<insight 3>"],
  "recommendations": [
    {{"priority": 1, "title": "<title>", "problem": "<problem>", "fix": "<fix>"}},
    {{"priority": 2, "title": "<title>", "problem": "<problem>", "fix": "<fix>"}},
    {{"priority": 3, "title": "<title>", "problem": "<problem>", "fix": "<fix>"}}
  ],
  "overall_summary": "<2-3 sentences>"
}}"""

        client = anthropic.Anthropic()
        message = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=1800,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        parsed = json.loads(raw)
        result.update(parsed)

    except Exception as e:
        result["error"] = str(e)

    return result
