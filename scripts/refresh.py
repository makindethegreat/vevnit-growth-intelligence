#!/usr/bin/env python3
"""Fetch configured public RSS/Atom feeds, deduplicate, and update the JSON archive.

This is an ingestion foundation, not a full-text crawler or AI research engine.
It never invents summaries: unprocessed feed entries are clearly marked for review.
"""
from __future__ import annotations
import hashlib, json, os, re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import feedparser
import requests

ROOT = Path(os.environ.get("APP_DIR", Path(__file__).resolve().parents[1]))
CONFIG = ROOT / "config" / "sources.json"
STORIES = ROOT / "data" / "stories.json"
STATUS = ROOT / "data" / "status.json"
BRIEFINGS = ROOT / "data" / "briefings.json"
NOW = datetime.now(timezone.utc).isoformat()

def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def canonical(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))

def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]

def clean(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value or "")).strip()

def main():
    config = load(CONFIG, {"sources": []})
    archive = load(STORIES, {"version": 1, "items": []})
    status = {"status": "Running", "last_successful_run": None, "sources_checked": 0,
              "items_added": 0, "last_error": None}
    existing = {x.get("canonical_url") or canonical(x.get("source_url", "")): x
                for x in archive.get("items", []) if x.get("source_url")}
    errors = []
    session = requests.Session()
    session.headers.update({"User-Agent": "VevnitGrowthIntelligence/0.1 (+https://github.com/makindethegreat/vevnit-growth-intelligence)"})

    for source in config.get("sources", []):
        url = source.get("url")
        if not url:
            continue
        try:
            response = session.get(url, timeout=25)
            response.raise_for_status()
            parsed = feedparser.parse(response.content)
            if parsed.bozo and not parsed.entries:
                raise ValueError(str(parsed.bozo_exception))
            status["sources_checked"] += 1
            for entry in parsed.entries[:40]:
                link = canonical(entry.get("link", ""))
                if not link or link in existing:
                    continue
                published = entry.get("published") or entry.get("updated") or ""
                title = clean(entry.get("title", "Untitled item"))
                summary = clean(entry.get("summary", "") or entry.get("description", ""))
                story = {
                    "id": digest(link), "headline": title,
                    "source_name": source.get("name", parsed.feed.get("title", "Unknown source")),
                    "source_url": entry.get("link", ""), "canonical_url": link,
                    "published_at": published, "event_date": None, "discovered_at": NOW,
                    "last_verified_at": NOW, "primary_category": source.get("category", "Uncategorised"),
                    "secondary_categories": [], "summary": summary[:1200],
                    "confirmed_facts": [], "evidence_status": "Feed metadata — not independently verified",
                    "evidence_strength": "Unverified", "limitations": "Feed entry only. Open and verify the original source before treating claims as fact.",
                    "methodology": None, "sample_size": None, "population": None,
                    "fieldwork_period": None, "sponsor": None,
                    "vevnit_relevance": "Pending editorial assessment.",
                    "strategic_implication": "Pending source verification and analysis.",
                    "linkedin_angle": "No distinct angle established. Verify the original source before developing an angle.",
                    "angle_confidence": "Unassessed", "suggested_treatment": "Review",
                    "editorial_score": 0, "priority": "Monitor", "tags": [],
                    "duplicate_of": None, "source_tier": source.get("tier"),
                    "archived_in_notion": False, "notion_page_url": None
                }
                archive.setdefault("items", []).append(story)
                existing[link] = story
                status["items_added"] += 1
        except Exception as exc:  # keep other feeds running if one source fails
            errors.append(f"{source.get('name', url)}: {type(exc).__name__}: {exc}")

    archive["updated_at"] = NOW
    status["last_successful_run"] = NOW if status["sources_checked"] else None
    status["status"] = "Completed with source errors" if errors else ("Completed" if status["sources_checked"] else "Failed")
    status["last_error"] = " | ".join(errors[:8]) if errors else None
    status["items_total"] = len(archive.get("items", []))
    STORIES.parent.mkdir(parents=True, exist_ok=True)
    STORIES.write_text(json.dumps(archive, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(status, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
