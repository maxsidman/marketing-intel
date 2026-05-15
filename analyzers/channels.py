"""Claude analyzer: channel mix and distribution strategy assessment."""

import json
import re

import anthropic


def analyze(company: str, url: str, collected: dict) -> dict:
    result = {"analyzer": "channels", "scores": {}, "insights": [], "recommendations": [], "error": None}
    try:
        website = collected.get("website", {}).get("data", {})
        social = collected.get("social", {}).get("data", {})
        ads = collected.get("linkedin_ads", {}).get("data", {})
        news = collected.get("news", {}).get("data", {})

        linkedin_data = social.get("linkedin", {})
        twitter_data = social.get("twitter", {})

        prompt = f"""You are a B2B demand generation strategist. Assess the channel mix for **{company}** ({url}).

=== OWNED CHANNELS ===
Website social links: {", ".join(website.get("social_links", [])) or "(none found)"}
Nav items (signal to content hubs): {", ".join(website.get("nav_structure", [])) or "(none)"}
Footer links (signal to resources): {", ".join(website.get("footer_links", [])) or "(none)"}

=== LINKEDIN ===
Login required to view: {linkedin_data.get("login_required", "unknown")}
Tagline: {linkedin_data.get("tagline", "(none)")}
Followers: {linkedin_data.get("followers", "(unknown)")}
Recent post sample: {str(linkedin_data.get("recent_posts", []))[:500]}

=== TWITTER / X ===
Handle: {twitter_data.get("handle", "(none)")}
Bio: {twitter_data.get("bio", "(none)")}
Login required: {twitter_data.get("login_required", "unknown")}
Recent tweets sample: {str(twitter_data.get("recent_tweets", []))[:500]}

=== PAID (LinkedIn Ads) ===
Ads found: {ads.get("ad_count", 0)}
Ad headlines: {", ".join(ads.get("ad_headlines", [])) or "(none)"}
Ad CTAs: {", ".join(ads.get("ad_ctas", [])) or "(none)"}

=== EARNED (News) ===
Recent articles found: {news.get("article_count", 0)}
Top topics: {", ".join(news.get("topics", [])) or "(none)"}
Sample articles: {str([a["title"] for a in news.get("articles", [])[:5]])}

Return ONLY valid JSON, no markdown fences:
{{
  "scores": {{
    "channel_diversity": <1-10>,
    "paid_presence": <1-10>,
    "social_engagement": <1-10>,
    "content_distribution": <1-10>,
    "earned_media": <1-10>
  }},
  "score_rationale": {{
    "channel_diversity": "<1-2 sentences>",
    "paid_presence": "<1-2 sentences>",
    "social_engagement": "<1-2 sentences>",
    "content_distribution": "<1-2 sentences>",
    "earned_media": "<1-2 sentences>"
  }},
  "active_channels": ["<channel 1>", "<channel 2>"],
  "missing_channels": ["<channel likely missing>"],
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
