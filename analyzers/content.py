"""Claude analyzer: content strategy review."""

import json
import re

import anthropic


def analyze(company: str, url: str, collected: dict) -> dict:
    result = {"analyzer": "content", "scores": {}, "insights": [], "recommendations": [], "error": None}
    try:
        website = collected.get("website", {}).get("data", {})
        news = collected.get("news", {}).get("data", {})
        social = collected.get("social", {}).get("data", {})

        linkedin_posts = social.get("linkedin", {}).get("recent_posts", [])
        tweets = social.get("twitter", {}).get("recent_tweets", [])

        articles = news.get("articles", [])
        article_titles = [a["title"] for a in articles[:10]]

        prompt = f"""You are a B2B content strategist. Review the content strategy for **{company}** ({url}).

=== WEBSITE CONTENT SIGNALS ===
Page headings (h2/h3): {", ".join(website.get("page_headings", [])) or "(none)"}
Nav items: {", ".join(website.get("nav_structure", [])) or "(none)"}
Footer links: {", ".join(website.get("footer_links", [])) or "(none)"}
Meta description: {website.get("meta_description", "(none)")}

=== THOUGHT LEADERSHIP (News) ===
Article count in news: {news.get("article_count", 0)}
Recurring topics: {", ".join(news.get("topics", [])) or "(none)"}
Recent article titles:
{chr(10).join(f"- {t}" for t in article_titles) or "(none found)"}

=== SOCIAL CONTENT ===
LinkedIn posts (sample):
{chr(10).join(f"- {p[:200]}" for p in linkedin_posts[:3]) or "(none / login required)"}

Twitter posts (sample):
{chr(10).join(f"- {t[:200]}" for t in tweets[:5]) or "(none / login required)"}

=== PAGE EXCERPT ===
{website.get("page_excerpt", "")[:2000]}

Return ONLY valid JSON, no markdown fences:
{{
  "scores": {{
    "content_depth": <1-10>,
    "topic_authority": <1-10>,
    "seo_signals": <1-10>,
    "social_content_quality": <1-10>,
    "thought_leadership": <1-10>
  }},
  "score_rationale": {{
    "content_depth": "<1-2 sentences>",
    "topic_authority": "<1-2 sentences>",
    "seo_signals": "<1-2 sentences>",
    "social_content_quality": "<1-2 sentences>",
    "thought_leadership": "<1-2 sentences>"
  }},
  "content_themes": ["<theme 1>", "<theme 2>", "<theme 3>"],
  "content_gaps": ["<gap 1>", "<gap 2>"],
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
