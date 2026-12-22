"""Trend research from free, public sources (no scraping of Instagram itself).

Sources: Reddit's public JSON listing, Hacker News (Algolia API) and
Google Trends daily RSS. Each returns a list of {"title", "score", "source"}.
Any source that fails is skipped, so the agent keeps working offline.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import requests

UA = {"User-Agent": "instagram-content-agent/1.0 (research script)"}
TIMEOUT = 15


def reddit(sub: str, n: int = 10) -> list[dict]:
    r = requests.get(f"https://www.reddit.com/r/{sub}/top.json", params={"t": "day", "limit": n}, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    return [
        {"title": c["data"]["title"], "score": c["data"].get("score", 0), "source": f"r/{sub}"}
        for c in r.json()["data"]["children"]
        if not c["data"].get("over_18")
    ]


def hackernews(query: str, n: int = 10) -> list[dict]:
    r = requests.get(
        "https://hn.algolia.com/api/v1/search",
        params={"query": query, "tags": "story", "numericFilters": "points>20", "hitsPerPage": n},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return [{"title": h["title"], "score": h.get("points", 0), "source": "hackernews"} for h in r.json()["hits"] if h.get("title")]


def google_trends(geo: str = "IN") -> list[dict]:
    r = requests.get("https://trends.google.com/trending/rss", params={"geo": geo}, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        traffic = item.findtext("{https://trends.google.com/trending/rss}approx_traffic") or "0"
        out.append({"title": title, "score": int(re.sub(r"\D", "", traffic) or 0), "source": f"google-trends-{geo}"})
    return out


def normalise(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s'-]", " ", title)).strip().lower()


def matches_niche(title: str, keywords: list[str]) -> bool:
    t = normalise(title)
    return not keywords or any(k.lower() in t for k in keywords)


def collect(niche: dict) -> list[dict]:
    """Gather, filter to the niche and de-duplicate trends, highest score first."""
    found: list[dict] = []
    jobs = [lambda s=s: reddit(s) for s in niche.get("subreddits", [])]
    jobs += [lambda q=q: hackernews(q) for q in niche.get("hn_queries", [])]
    if niche.get("google_trends_geo"):
        jobs.append(lambda: google_trends(niche["google_trends_geo"]))
    for job in jobs:
        try:
            found.extend(job())
        except Exception:  # a dead source must not stop the run
            continue
    keywords = niche.get("keywords", [])
    seen, out = set(), []
    for t in sorted(found, key=lambda x: x["score"], reverse=True):
        key = normalise(t["title"])[:60]
        if key in seen or not matches_niche(t["title"], keywords):
            continue
        seen.add(key)
        out.append(t)
    return out
