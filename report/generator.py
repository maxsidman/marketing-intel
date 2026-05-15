"""Assemble the full markdown report from collected data and analyzer outputs."""

import os
from datetime import datetime, timezone

from jinja2 import Environment, FileSystemLoader


def generate(
    company: str,
    url: str,
    collected: dict,
    analyses: dict,
    collectors_run: list[str],
) -> str:
    template_dir = os.path.join(os.path.dirname(__file__), "templates")
    env = Environment(loader=FileSystemLoader(template_dir), autoescape=False)
    template = env.get_template("full_report.md.j2")

    messaging = analyses.get("messaging", {})
    channels = analyses.get("channels", {})
    content = analyses.get("content", {})
    competitive_analysis = analyses.get("competitive", {})

    website_data = collected.get("website", {}).get("data", {})
    competitive_data = collected.get("competitive", {}).get("data", {})
    news_data = collected.get("news", {}).get("data", {})

    g2 = competitive_data.get("g2", {})
    capterra = competitive_data.get("capterra", {})
    competitors = competitive_data.get("combined_competitors", [])

    # Compute per-analyzer averages
    def avg_scores(analyzer: dict) -> float:
        scores = analyzer.get("scores", {})
        if not scores:
            return 0.0
        return round(sum(scores.values()) / len(scores), 1)

    msg_avg = avg_scores(messaging)
    chan_avg = avg_scores(channels)
    cont_avg = avg_scores(content)
    comp_avg = avg_scores(competitive_analysis)

    scored = [s for s in [msg_avg, chan_avg, cont_avg, comp_avg] if s > 0]
    overall = round(sum(scored) / len(scored), 1) if scored else 0.0

    # Collect top recommendations across all analyzers, tagged by source
    all_recs = []
    for source, analyzer in [
        ("Messaging", messaging),
        ("Channels", channels),
        ("Content", content),
        ("Competitive", competitive_analysis),
    ]:
        for rec in analyzer.get("recommendations", [])[:3]:
            all_recs.append({**rec, "source": source})
    # Take top 6 by priority, preserving source mix
    top_recommendations = all_recs[:6]

    # Executive summary from each analyzer
    summaries = [
        a.get("overall_summary", "")
        for a in [messaging, channels, content, competitive_analysis]
        if a.get("overall_summary")
    ]
    executive_summary = " ".join(summaries[:2])

    news_articles = news_data.get("articles", [])

    ctx = {
        "company": company,
        "url": url,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "collectors_run": collectors_run,
        "overall_score": overall,
        "scores": {
            "messaging": msg_avg,
            "channels": chan_avg,
            "content": cont_avg,
            "competitive": comp_avg,
        },
        "executive_summary": executive_summary,
        # Website
        "website": website_data,
        # Competitive
        "g2": g2,
        "capterra": capterra,
        "competitors": competitors,
        # News
        "news_count": news_data.get("article_count", 0),
        "news_topics": news_data.get("topics", []),
        "news_articles": news_articles[:8],
        # Analyzers
        "messaging": messaging,
        "channels": channels,
        "channel_avg": chan_avg,
        "content": content,
        "content_avg": cont_avg,
        "competitive_analysis": competitive_analysis,
        "competitive_avg": comp_avg,
        # Action plan
        "top_recommendations": top_recommendations,
    }

    return template.render(**ctx)
