#!/usr/bin/env python3
"""freebie-radar MCP server (stdio).

Wraps the public, unauthenticated read-only API of the freebie-radar demo
site (https://radar.zichuanlan.top) — a deals/freebies aggregator
(LINUX DO, NodeSeek, NodeLoc, Telegram channels, Steam/Epic freebies, ...).

Data source (all GET, no login, no cookies):
  - GET /api/items?...        item list (filter/search/paginate)
  - GET /api/items/{id}       single item
  - GET /api/stats            category / kind / source aggregates
  - GET /api/sources          source list (id -> display name)
  - GET /api/digests          daily digest index (date -> item ids)

Upstream project: https://github.com/ZiChuanLan/freebie-radar
"""

import os
from datetime import datetime, timedelta, timezone

import httpx
from mcp.server.fastmcp import FastMCP

BASE_URL = os.environ.get("RADAR_BASE_URL", "https://radar.zichuanlan.top").rstrip("/")
PAGE_SIZE = 100  # upstream frontend page size

mcp = FastMCP("freebie-radar")

# If you reach the internet through a proxy, it is usually given via env
# vars. httpx's own env parsing (trust_env) can choke on some no_proxy
# formats, so read the proxy URL from the env ourselves and pass it
# explicitly. The proxy value is never hardcoded or logged.
_proxy = (
    os.environ.get("HTTPS_PROXY")
    or os.environ.get("https_proxy")
    or os.environ.get("HTTP_PROXY")
    or os.environ.get("http_proxy")
)

# Some proxies TLS-intercept with a CA that lives in the system bundle
# (curl verifies fine) but not in certifi's bundle, so prefer the system CA
# file when present. Override with RADAR_CA_BUNDLE / SSL_CERT_FILE.
_ca_bundle = (
    os.environ.get("RADAR_CA_BUNDLE")
    or os.environ.get("SSL_CERT_FILE")
    or ("/etc/ssl/certs/ca-certificates.crt" if os.path.exists("/etc/ssl/certs/ca-certificates.crt") else None)
)

_client = httpx.Client(
    base_url=BASE_URL,
    timeout=30.0,
    headers={"User-Agent": "freebie-radar-mcp/1.0"},
    proxy=_proxy,
    verify=_ca_bundle if _ca_bundle else True,
    trust_env=False,
)

_source_names: dict[str, str] = {}


def _get(path: str, params: dict | None = None) -> dict:
    r = _client.get(path, params=params or {})
    r.raise_for_status()
    return r.json()


def _source_name(source_id: str) -> str:
    global _source_names
    if not _source_names:
        try:
            data = _get("/api/sources")
            _source_names = {s["id"]: s.get("name") or s["id"] for s in data.get("sources", [])}
        except Exception:
            _source_names = {}
    return _source_names.get(source_id, source_id)


def _trim(item: dict) -> dict:
    summary = (item.get("summary") or "").strip()
    if len(summary) > 200:
        summary = summary[:200] + "…"
    ai = item.get("ai") or {}
    return {
        "id": item.get("id"),
        "title": item.get("title"),
        "source": _source_name(item.get("source_id", "")),
        "source_id": item.get("source_id"),
        "category": item.get("category"),
        "kind": item.get("kind"),
        "obtain": item.get("obtain"),  # free / conditional / lottery / paid ...
        "is_free": bool(item.get("is_free")),
        "price": item.get("price"),
        "score": item.get("score"),
        "tags": item.get("tags") or [],
        "codes": item.get("codes") or [],
        "expires_at": item.get("expires_at"),
        "published_at": item.get("published_at"),
        "first_seen_at": item.get("first_seen_at"),
        "url": item.get("url"),
        "summary": summary,
        "ai_reason": ai.get("reason"),
    }


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _fetch_items(params: dict, want: int) -> tuple[int, list[dict]]:
    """Fetch up to `want` items, following limit/offset pagination."""
    items: list[dict] = []
    total = 0
    offset = 0
    while len(items) < want:
        page = dict(params, limit=min(PAGE_SIZE, want - len(items)), offset=offset)
        data = _get("/api/items", page)
        total = data.get("total", 0)
        batch = data.get("items", [])
        if not batch:
            break
        items.extend(batch)
        offset += len(batch)
        if offset >= total:
            break
    return total, items


@mcp.tool()
def list_deals(
    days: int = 7,
    limit: int = 20,
    category: str | None = None,
    kind: str | None = None,
    min_score: int | None = None,
    sort: str = "newest",
    preset: str = "verified",
) -> dict:
    """List recent deals/freebies from the radar.

    Defaults mirror the site's front page: preset="verified" (kept by
    review, not expired), newest first. `days` filters by first_seen_at
    client-side. category examples: game, ai, software, vps, goods
    (comma-separate for several). kind examples: freebie, deal, info,
    opensource. sort: newest | oldest | score | expiring | price_asc.
    preset: verified | review | all (empty string = no preset).
    """
    params: dict = {"sort": sort}
    if preset:
        params["preset"] = preset
    if category:
        params["category"] = category
    if kind:
        params["kind"] = kind
    if min_score is not None:
        params["minScore"] = min_score
    # Over-fetch a bit: the days filter is applied client-side.
    total, raw = _fetch_items(params, want=max(limit * 2, limit))
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    out = []
    for item in raw:
        seen = _parse_ts(item.get("first_seen_at")) or _parse_ts(item.get("published_at"))
        if seen is not None and seen < cutoff:
            continue
        out.append(_trim(item))
        if len(out) >= limit:
            break
    return {"total_upstream": total, "days": days, "count": len(out), "items": out}


@mcp.tool()
def search_deals(
    query: str,
    limit: int = 20,
    category: str | None = None,
    kind: str | None = None,
    min_score: int | None = None,
    preset: str | None = None,
) -> dict:
    """Keyword-search deals across the whole radar (upstream `search` param).

    Without a preset this searches everything the site has collected
    (including low-score noise); pass preset="verified" for the curated
    subset only, or min_score (0-100) to cut noise.
    """
    params: dict = {"sort": "newest", "search": query}
    if preset:
        params["preset"] = preset
    if category:
        params["category"] = category
    if kind:
        params["kind"] = kind
    if min_score is not None:
        params["minScore"] = min_score
    total, raw = _fetch_items(params, want=limit)
    return {"total_upstream": total, "count": len(raw), "items": [_trim(i) for i in raw]}


@mcp.tool()
def list_categories() -> dict:
    """List all categories and kinds with live item counts (from /api/stats)."""
    stats = _get("/api/stats")
    return {
        "totals": stats.get("totals", {}),
        "categories": [
            {"category": c["category"], "count": c["n"]} for c in stats.get("byCategory", [])
        ],
        "kinds": [{"kind": k["kind"], "count": k["n"]} for k in stats.get("byKind", [])],
    }


@mcp.tool()
def list_sources(only_enabled: bool = True) -> dict:
    """List the radar's collection sources (id, display name, item count)."""
    data = _get("/api/sources")
    out = []
    for s in data.get("sources", []):
        if only_enabled and not s.get("enabled"):
            continue
        out.append(
            {
                "id": s["id"],
                "name": s.get("name"),
                "kind": s.get("kind"),
                "items": s.get("items"),
                "latest_item_at": s.get("latest_item_at"),
            }
        )
    out.sort(key=lambda x: -(x["items"] or 0))
    return {"count": len(out), "sources": out}


@mcp.tool()
def daily_digest(date: str | None = None) -> dict:
    """Return the site's daily digest (editor-picked items) for a date
    (YYYY-MM-DD; default: the most recent digest)."""
    data = _get("/api/digests")
    digests = data.get("digests", [])
    picked = None
    for d in digests:
        if d.get("kind") != "daily":
            continue
        if date is None or d.get("date") == date:
            picked = d
            break
    if picked is None:
        return {"error": f"no daily digest for date={date}", "available": [d.get("date") for d in digests]}
    import json as _json

    ids = _json.loads(picked.get("item_ids") or "[]")
    items = []
    for item_id in ids:
        try:
            items.append(_trim(_get(f"/api/items/{item_id}")))
        except Exception:
            continue
    return {"date": picked.get("date"), "count": len(items), "items": items}


if __name__ == "__main__":
    mcp.run()
