"""Google News RSS fetcher + optional NewsAPI support."""

import os
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone


def collect(company: str, newsapi_key: str | None = None) -> dict:
    result = {"source": "news", "collected_at": datetime.now(timezone.utc).isoformat(), "data": {}, "error": None}
    try:
        result["data"] = _fetch(company, newsapi_key or os.environ.get("NEWSAPI_KEY"))
    except Exception as e:
        result["error"] = str(e)
    return result


def _fetch(company: str, newsapi_key: str | None) -> dict:
    articles = []

    # Google News RSS (no auth required)
    rss_articles = _fetch_google_news_rss(company)
    articles.extend(rss_articles)

    # NewsAPI (optional)
    if newsapi_key:
        try:
            newsapi_articles = _fetch_newsapi(company, newsapi_key)
            articles.extend(newsapi_articles)
        except Exception:
            pass

    # Dedupe by title
    seen, unique = set(), []
    for a in articles:
        if a["title"] not in seen:
            seen.add(a["title"])
            unique.append(a)

    unique.sort(key=lambda x: x.get("published", ""), reverse=True)

    topics = _extract_topics(unique)

    return {
        "article_count": len(unique),
        "articles": unique[:15],
        "topics": topics,
        "sources_used": ["google_news_rss"] + (["newsapi"] if newsapi_key else []),
    }


def _fetch_google_news_rss(company: str) -> list[dict]:
    query = urllib.parse.quote(f'"{company}"')
    rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

    req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    articles = []

    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        source = (item.findtext("source") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        description = (item.findtext("description") or "").strip()
        link = (item.findtext("link") or "").strip()

        if title:
            articles.append({
                "title": title,
                "source": source,
                "published": pub_date,
                "summary": description[:300],
                "url": link,
                "provider": "google_news",
            })

    return articles[:20]


def _fetch_newsapi(company: str, api_key: str) -> list[dict]:
    query = urllib.parse.quote(company)
    api_url = f"https://newsapi.org/v2/everything?q={query}&sortBy=publishedAt&language=en&pageSize=10&apiKey={api_key}"

    req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        import json
        data = json.loads(resp.read())

    articles = []
    for a in data.get("articles", []):
        articles.append({
            "title": a.get("title", ""),
            "source": a.get("source", {}).get("name", ""),
            "published": a.get("publishedAt", ""),
            "summary": (a.get("description") or "")[:300],
            "url": a.get("url", ""),
            "provider": "newsapi",
        })
    return articles


def _extract_topics(articles: list[dict]) -> list[str]:
    """Extract recurring themes from article titles."""
    from collections import Counter
    import re

    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
        "has", "have", "had", "its", "that", "this", "it", "as", "not", "no",
        "new", "says", "said", "will", "can", "may", "how", "why", "what",
        "who", "when", "where",
    }

    word_counts: Counter = Counter()
    for article in articles:
        words = re.findall(r"\b[A-Za-z]{4,}\b", article["title"])
        for w in words:
            if w.lower() not in stop_words:
                word_counts[w.lower()] += 1

    return [word for word, count in word_counts.most_common(10) if count > 1]
