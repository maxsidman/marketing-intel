"""Claude analyzer: positioning, value proposition, and ICP clarity."""

import json
import re

import anthropic


def analyze(company: str, url: str, collected: dict) -> dict:
    result = {"analyzer": "messaging", "scores": {}, "insights": [], "recommendations": [], "error": None}
    try:
        website = collected.get("website", {}).get("data", {})
        ads = collected.get("linkedin_ads", {}).get("data", {})

        prompt = f"""You are a B2B positioning strategist. Analyze the messaging for **{company}** ({url}).

=== WEBSITE DATA ===
Headline: {website.get("headline", "(none)")}
Subheadline: {website.get("subheadline", "(none)")}
Meta description: {website.get("meta_description", "(none)")}
Primary CTA: {website.get("primary_cta", "(none)")}
Secondary CTAs: {", ".join(website.get("secondary_ctas", [])) or "(none)"}
Nav structure: {", ".join(website.get("nav_structure", [])) or "(none)"}
Persona language: {", ".join(website.get("persona_language", [])) or "(none)"}
Page headings: {", ".join(website.get("page_headings", [])) or "(none)"}

=== AD COPY (LinkedIn) ===
Headlines: {", ".join(ads.get("ad_headlines", [])) or "(none)"}
CTAs: {", ".join(ads.get("ad_ctas", [])) or "(none)"}

=== PAGE EXCERPT ===
{website.get("page_excerpt", "")[:3000]}

Return ONLY valid JSON, no markdown fences:
{{
  "scores": {{
    "value_proposition_clarity": <1-10>,
    "icp_specificity": <1-10>,
    "messaging_differentiation": <1-10>,
    "cta_strength": <1-10>,
    "headline_impact": <1-10>
  }},
  "score_rationale": {{
    "value_proposition_clarity": "<1-2 sentences>",
    "icp_specificity": "<1-2 sentences>",
    "messaging_differentiation": "<1-2 sentences>",
    "cta_strength": "<1-2 sentences>",
    "headline_impact": "<1-2 sentences>"
  }},
  "insights": ["<insight 1>", "<insight 2>", "<insight 3>"],
  "icp_signals": ["<who they seem to target>"],
  "positioning_archetype": "<e.g. Challenger, Specialist, Enterprise Leader>",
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
