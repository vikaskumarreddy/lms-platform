import hashlib
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional

import feedparser
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.content import ContentCategory, ResearchSource, Series, Topic
from app.services.budget import record_usage

logger = logging.getLogger(__name__)

TECH_KEYWORDS = {
    "java", "spring", "spring boot", "angular", "typescript", "javascript", "python",
    "git", "database", "postgres", "postgresql", "mysql", "sql", "redis", "docker",
    "kubernetes", "microservices", "api", "rest", "oauth", "jwt", "auth", "upi",
    "payment", "cloud", "aws", "ai", "llm", "agent", "mcp", "security", "cybersecurity",
    "compiler", "jvm", "debug", "bug", "deploy", "production", "interview", "career",
    "resume", "engineering", "student", "developer", "backend", "frontend", "devops",
    "rust", "go", "linux", "performance", "latency", "concurrency", "locking", "transaction",
    "software", "coding", "framework", "open source", "startup", "architecture", "scalability",
}

EDUCATIONAL_SIGNALS = {"how", "why", "guide", "architecture", "deep dive", "explained", "internals", "tutorial", "pattern", "fix", "lesson", "benchmark", "design"}
COMEDY_SIGNALS = {"bug", "production", "friday", "merge", "conflict", "null", "legacy", "meeting", "deadline", "debug", "oops", "incident", "outage", "regex", "typo"}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    stop = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has", "into", "your", "about", "what", "when", "where", "how", "why", "using", "new", "more", "than", "also"}
    return {w for w in words if len(w) > 2 and w not in stop}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _clean_html(raw: str, max_len: int = 500) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def _parse_date(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if isinstance(val, str):
        try:
            dt = parsedate_to_datetime(val)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


def _extract_facts(title: str, summary: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", f"{summary}")
    facts = [s.strip() for s in sentences if len(s.strip()) >= 25][:4]
    if not facts and title:
        facts = [f"Reported topic: {title}"]
    return facts


def _score_topic(
    title: str,
    summary: str,
    published_at: Optional[datetime],
    credibility: float,
    corroborated_count: int,
    duplicate_sim: float,
    learning_boosts: dict[str, float],
    category_slug: str,
) -> dict[str, float]:
    blob = f"{title} {summary}".lower()
    keyword_hits = sum(1 for kw in TECH_KEYWORDS if kw in blob)
    relevance = min(100.0, 35.0 + keyword_hits * 12.0)

    edu_hits = sum(1 for kw in EDUCATIONAL_SIGNALS if kw in blob)
    educational = min(100.0, 42.0 + edu_hits * 14.0 + (12.0 if keyword_hits >= 2 else 0.0))

    comedy_hits = sum(1 for kw in COMEDY_SIGNALS if kw in blob)
    entertainment = min(100.0, 38.0 + comedy_hits * 16.0 + (8.0 if "?" in title or "!" in title else 0.0))

    now = datetime.now(timezone.utc)
    if published_at:
        age_days = max(0.0, (now - published_at).total_seconds() / 86400.0)
        if age_days <= 2:
            timeliness = 98.0
        elif age_days <= 7:
            timeliness = 86.0
        elif age_days <= 30:
            timeliness = 68.0
        else:
            timeliness = 45.0
    else:
        timeliness = 55.0

    shareability = min(100.0, 40.0 + (15.0 if len(title) <= 85 else 5.0) + min(25.0, (comedy_hits + edu_hits) * 7.0) + (10.0 if corroborated_count >= 1 else 0.0))
    cred_score = min(100.0, credibility * 85.0 + min(15.0, corroborated_count * 10.0))

    # Weighted total with duplication penalty and optional historical analytics boost
    raw_total = (
        relevance * 0.24
        + educational * 0.18
        + entertainment * 0.16
        + timeliness * 0.14
        + shareability * 0.14
        + cred_score * 0.14
    )
    dup_penalty = 35.0 if duplicate_sim >= 0.65 else (15.0 if duplicate_sim >= 0.45 else 0.0)
    boost = learning_boosts.get(category_slug, 0.0)
    total = max(0.0, min(100.0, raw_total - dup_penalty + boost))

    return {
        "total": round(total, 1),
        "relevance": round(relevance, 1),
        "educational": round(educational, 1),
        "entertainment": round(entertainment, 1),
        "timeliness": round(timeliness, 1),
        "shareability": round(shareability, 1),
        "credibility": round(cred_score, 1),
    }


def _infer_category_slug(title: str, summary: str, default_slug: str) -> str:
    blob = f"{title} {summary}".lower()
    if any(w in blob for w in ("interview", "fresher", "resume", "placement", "career", "hiring", "salary")):
        return "career-placement"
    if any(w in blob for w in ("bug", "production", "outage", "merge conflict", "incident", "friday", "funny", "meme", "nullpointer")):
        return "developer-comedy"
    if any(w in blob for w in ("how ", "architecture", "internals", "explained", "locking", "upi", "jwt", "oauth", "rest api", "jvm")):
        return "how-tech-works"
    return default_slug


def _fetch_rss(url: str, source_name: str, limit: int = 12) -> list[dict[str, Any]]:
    with httpx.Client(timeout=15.0, follow_redirects=True, headers={"User-Agent": "AxisoraForgeResearchBot/1.0 (+https://axisoraforge.in)"}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)
    items = []
    for entry in parsed.entries[:limit]:
        title = _clean_html(getattr(entry, "title", ""), 280)
        summary = _clean_html(getattr(entry, "summary", "") or getattr(entry, "description", ""), 600)
        link = getattr(entry, "link", "")
        pub = _parse_date(getattr(entry, "published", None) or getattr(entry, "updated", None))
        if title and link:
            items.append({"title": title, "summary": summary, "url": link, "published_at": pub, "source_name": source_name})
    return items


def _fetch_hackernews(url: str, source_name: str, limit: int = 15) -> list[dict[str, Any]]:
    items = []
    with httpx.Client(timeout=15.0, headers={"User-Agent": "AxisoraForgeResearchBot/1.0"}) as client:
        ids_resp = client.get(url)
        ids_resp.raise_for_status()
        story_ids = ids_resp.json()[:limit]
        for sid in story_ids:
            try:
                sr = client.get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
                if sr.status_code != 200:
                    continue
                data = sr.json() or {}
                title = str(data.get("title", "")).strip()
                link = str(data.get("url") or f"https://news.ycombinator.com/item?id={sid}")
                ts = data.get("time")
                pub = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
                summary = f"Hacker News discussion with {data.get('score', 0)} points and {data.get('descendants', 0)} comments."
                if title:
                    items.append({"title": title, "summary": summary, "url": link, "published_at": pub, "source_name": source_name})
            except Exception:
                continue
    return items


def _fetch_devto(url: str, source_name: str, limit: int = 12) -> list[dict[str, Any]]:
    with httpx.Client(timeout=15.0, headers={"User-Agent": "AxisoraForgeResearchBot/1.0"}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        rows = resp.json()[:limit]
    items = []
    for row in rows:
        title = str(row.get("title", "")).strip()
        summary = str(row.get("description", "")).strip()
        link = str(row.get("url", "")).strip()
        pub = _parse_date(row.get("published_at") or row.get("created_at"))
        tags = ", ".join(row.get("tag_list") or [])
        if tags:
            summary = f"{summary} Tags: {tags}".strip()
        if title and link:
            items.append({"title": title, "summary": summary[:600], "url": link, "published_at": pub, "source_name": source_name})
    return items


def _fetch_github(url: str, source_name: str, limit: int = 10) -> list[dict[str, Any]]:
    with httpx.Client(timeout=15.0, headers={"Accept": "application/vnd.github+json", "User-Agent": "AxisoraForgeResearchBot/1.0"}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()
    items = []
    for repo in data.get("items", [])[:limit]:
        name = repo.get("full_name", "")
        desc = repo.get("description") or "Trending open-source developer repository."
        stars = repo.get("stargazers_count", 0)
        lang = repo.get("language") or "Software"
        title = f"{name} ({lang}) — {desc[:120]}"
        link = repo.get("html_url", "")
        pub = _parse_date(repo.get("pushed_at") or repo.get("created_at"))
        if link:
            items.append({
                "title": title[:280],
                "summary": f"{desc} Stars: {stars}. Primary language: {lang}.",
                "url": link,
                "published_at": pub,
                "source_name": source_name,
            })
    return items


def _fetch_source(source: ResearchSource, limit: int = 12) -> list[dict[str, Any]]:
    if source.source_type == "hn_api":
        return _fetch_hackernews(source.url, source.name, limit=limit)
    if source.source_type == "devto_api":
        return _fetch_devto(source.url, source.name, limit=limit)
    if source.source_type == "github_api":
        return _fetch_github(source.url, source.name, limit=limit)
    return _fetch_rss(source.url, source.name, limit=limit)


def run_research_cycle(
    db: Session,
    max_per_source: int = 10,
    source_ids: Optional[list[int]] = None,
    learning_boosts: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """Execute autonomous permitted-source research, cross-source verification, dedup & scoring."""
    query = db.query(ResearchSource).filter(ResearchSource.is_active.is_(True))
    if source_ids:
        query = query.filter(ResearchSource.id.in_(source_ids))
    sources = query.all()

    categories = {c.slug: c.id for c in db.query(ContentCategory).all()}
    series_by_cat: dict[int, int] = {}
    for s in db.query(Series).filter(Series.is_active.is_(True)).all():
        series_by_cat.setdefault(s.category_id, s.id)

    existing_topics = db.query(Topic).all()
    existing_fps = {t.fingerprint for t in existing_topics if t.fingerprint}
    existing_tokens = [(t.id, _tokenize(t.title)) for t in existing_topics]

    fetched_items: list[tuple[ResearchSource, dict[str, Any]]] = []
    source_errors: list[dict[str, str]] = []

    for src in sources:
        try:
            rows = _fetch_source(src, limit=max_per_source)
            src.last_fetched_at = datetime.now(timezone.utc)
            src.last_error = ""
            for r in rows:
                fetched_items.append((src, r))
            db.commit()
        except Exception as exc:
            err_msg = str(exc)[:300]
            src.last_error = err_msg
            db.commit()
            source_errors.append({"source": src.name, "error": err_msg})
            logger.warning("Research source '%s' fetch failed: %s", src.name, err_msg)

    # Record zero-cost public research usage
    record_usage(
        db,
        provider="rss_free",
        service_type="search",
        operation="research_cycle",
        units=float(len(sources)),
        meta={"fetched_items": len(fetched_items), "errors": len(source_errors)},
    )

    # Cross-source corroboration map across freshly fetched items
    item_tokens = [_tokenize(it["title"]) for _, it in fetched_items]
    boosts = learning_boosts or {}

    created_count = 0
    skipped_exact = 0
    duplicate_flagged = 0
    created_ids: list[int] = []

    for idx, (src, item) in enumerate(fetched_items):
        title = item["title"].strip()
        if not title:
            continue
        fp = hashlib.sha256(f"{title.lower()}|{item['url'].lower()}".encode("utf-8")).hexdigest()
        if fp in existing_fps:
            skipped_exact += 1
            continue

        tokens = item_tokens[idx]
        # Corroboration across independent sources in this batch
        corroborating = []
        for j, (other_src, other_item) in enumerate(fetched_items):
            if j == idx or other_src.name == src.name:
                continue
            if _jaccard(tokens, item_tokens[j]) >= 0.35:
                corroborating.append({
                    "source_name": other_src.name,
                    "url": other_item["url"],
                    "title": other_item["title"],
                })

        # Duplicate check against previously saved topics
        max_sim = 0.0
        for _, ex_tok in existing_tokens:
            sim = _jaccard(tokens, ex_tok)
            if sim > max_sim:
                max_sim = sim

        cat_slug = _infer_category_slug(title, item["summary"], src.category_slug)
        cat_id = categories.get(cat_slug) or categories.get("technology-trends")
        scores = _score_topic(
            title=title,
            summary=item["summary"],
            published_at=item["published_at"],
            credibility=src.credibility_score,
            corroborated_count=len(corroborating),
            duplicate_sim=max_sim,
            learning_boosts=boosts,
            category_slug=cat_slug,
        )

        # Only keep topics reasonably relevant to Axisora Forge's audience
        if scores["relevance"] < 40.0 and len(corroborating) == 0:
            continue

        if len(corroborating) >= 1:
            verification = "verified"
        elif src.credibility_score >= 0.85:
            verification = "partial"
        else:
            verification = "unverified"

        status = "duplicate" if max_sim >= 0.65 else "discovered"
        if status == "duplicate":
            duplicate_flagged += 1

        topic = Topic(
            category_id=cat_id,
            series_id=series_by_cat.get(cat_id) if cat_id else None,
            title=title[:300],
            summary=item["summary"][:1000],
            key_facts=_extract_facts(title, item["summary"]),
            source_url=item["url"][:700],
            source_name=src.name[:150],
            corroborating_sources=corroborating[:5],
            published_at=item["published_at"],
            verification_status=verification,
            fingerprint=fp,
            score_total=scores["total"],
            score_relevance=scores["relevance"],
            score_educational=scores["educational"],
            score_entertainment=scores["entertainment"],
            score_timeliness=scores["timeliness"],
            score_shareability=scores["shareability"],
            score_credibility=scores["credibility"],
            duplicate_similarity=round(max_sim, 3),
            status=status,
            created_by="research_agent",
        )
        db.add(topic)
        db.flush()
        existing_fps.add(fp)
        existing_tokens.append((topic.id, tokens))
        created_ids.append(topic.id)
        created_count += 1

    db.commit()
    return {
        "sources_checked": len(sources),
        "raw_items_fetched": len(fetched_items),
        "topics_created": created_count,
        "skipped_exact": skipped_exact,
        "duplicate_flagged": duplicate_flagged,
        "source_errors": source_errors,
        "created_topic_ids": created_ids,
    }
