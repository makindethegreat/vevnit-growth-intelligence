#!/usr/bin/env python3
"""Ingest public feeds, extract accessible article text, and preserve evidence provenance.

This is an evidence-collection pipeline. It does not invent conclusions or AI summaries.
"""
from __future__ import annotations
import hashlib, json, os, re, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import feedparser
import requests
import trafilatura

ROOT = Path(os.environ.get("APP_DIR", Path(__file__).resolve().parents[1]))
CONFIG = ROOT / "config" / "sources.json"
STORIES = ROOT / "data" / "stories.json"
STATUS = ROOT / "data" / "status.json"
NOW = datetime.now(timezone.utc).isoformat()
MAX_ENTRIES_PER_SOURCE = int(os.environ.get("MAX_ENTRIES_PER_SOURCE", "12"))
MAX_ARTICLES_PER_RUN = int(os.environ.get("MAX_ARTICLES_PER_RUN", "100"))

def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def canonical(url: str) -> str:
    parts = urlsplit((url or "").strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))

def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]

def clean(value: str) -> str:
    return re.sub(r"\\s+", " ", re.sub(r"<[^>]+>", " ", value or "")).strip()

def extract_article(session: requests.Session, url: str):
    try:
        response = session.get(url, timeout=(8, 18), allow_redirects=True)
        response.raise_for_status()
        if "text/html" not in response.headers.get("content-type", "").lower():
            return None, "Non-HTML response"
        text = trafilatura.extract(
            response.text, url=response.url, include_comments=False,
            include_tables=True, include_links=False, favor_precision=True
        )
        if not text or len(text.strip()) < 500:
            return None, "Full-text extraction unavailable or too short"
        return text.strip(), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"

def main():
    config = load(CONFIG, {"sources": []})
    archive = load(STORIES, {"version": 1, "items": []})
    archive.setdefault("items", [])
    existing = {x.get("canonical_url") or canonical(x.get("source_url", "")): x
                for x in archive["items"] if x.get("source_url")}
    status = {
        "status": "Running", "started_at": NOW, "last_successful_run": None,
        "sources_configured": len(config.get("sources", [])), "sources_checked": 0,
        "sources_failed": 0, "items_added": 0, "articles_extracted": 0,
        "extraction_failures": 0, "items_total": len(archive["items"]),
        "last_error": None, "pipeline_stage": "feed_ingestion_and_article_extraction"
    }
    errors, extraction_errors = [], []
    session = requests.Session()
    session.headers.update({"User-Agent": "VevnitGrowthIntelligence/0.2 (+https://github.com/makindethegreat/vevnit-growth-intelligence)"})
    stop = False

    for source in config.get("sources", []):
        if stop:
            break
        url = source.get("url")
        if not url:
            continue
        try:
            response = session.get(url, timeout=(8, 20))
            response.raise_for_status()
            parsed = feedparser.parse(response.content)
            if parsed.bozo and not parsed.entries:
                raise ValueError(str(parsed.bozo_exception))
            status["sources_checked"] += 1
            added_for_source = 0
            for entry in parsed.entries:
                if added_for_source >= MAX_ENTRIES_PER_SOURCE or status["items_added"] >= MAX_ARTICLES_PER_RUN:
                    break
                original_url = entry.get("link", "")
                link = canonical(original_url)
                if not link or link in existing:
                    continue
                published = entry.get("published") or entry.get("updated") or ""
                title = clean(entry.get("title", "Untitled item"))
                feed_summary = clean(entry.get("summary", "") or entry.get("description", ""))
                full_text, extraction_error = extract_article(session, original_url)
                if full_text:
                    status["articles_extracted"] += 1
                else:
                    status["extraction_failures"] += 1
                    if extraction_error:
                        extraction_errors.append(f"{source.get('name', url)}: {extraction_error}")
                story = {
                    "id": digest(link), "headline": title,
                    "source_name": source.get("name", parsed.feed.get("title", "Unknown source")),
                    "source_url": original_url, "canonical_url": link,
                    "published_at": published, "discovered_at": NOW,
                    "last_verified_at": None,
                    "primary_category": source.get("category", "Uncategorised"),
                    "secondary_categories": [],
                    "summary": feed_summary[:1800],
                    "article_text": full_text[:30000] if full_text else None,
                    "article_text_status": "extracted" if full_text else "unavailable",
                    "extraction_error": extraction_error,
                    "confirmed_facts": [],
                    "evidence_status": "Source content collected — claims not independently verified",
                    "evidence_strength": "Unverified",
                    "limitations": "Automated collection only. Verify claims, dates, methodology and context against the original source before publication.",
                    "vevnit_relevance": None,
                    "strategic_implication": None,
                    "linkedin_angle": None,
                    "angle_confidence": "Unassessed",
                    "suggested_treatment": "Needs analysis",
                    "editorial_score": None, "priority": "Unassessed",
                    "tags": [], "duplicate_of": None, "source_tier": source.get("tier"),
                    "archived_in_notion": False, "notion_page_url": None
                }
                archive["items"].append(story)
                existing[link] = story
                status["items_added"] += 1
                added_for_source += 1
            if status["items_added"] >= MAX_ARTICLES_PER_RUN:
                stop = True
        except Exception as exc:
            status["sources_failed"] += 1
            errors.append(f"{source.get('name', url)}: {type(exc).__name__}: {exc}")
        time.sleep(0.15)

    archive["updated_at"] = datetime.now(timezone.utc).isoformat()
    status["items_total"] = len(archive["items"])
    status["finished_at"] = datetime.now(timezone.utc).isoformat()
    status["last_successful_run"] = status["finished_at"] if status["sources_checked"] else None
    status["status"] = "Completed with source errors" if errors else ("Completed" if status["sources_checked"] else "Failed")
    status["last_error"] = " | ".join(errors[:8]) if errors else None
    status["extraction_notes"] = "Article extraction is best-effort; some publishers block automated access or expose only partial content."
    status["extraction_error_samples"] = extraction_errors[:8]
    STORIES.parent.mkdir(parents=True, exist_ok=True)
    STORIES.write_text(json.dumps(archive, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(status, ensure_ascii=False, indent=2))
    if not status["sources_checked"]:
        raise SystemExit("No sources were successfully checked; inspect source errors.")

if __name__ == "__main__":
    main()
