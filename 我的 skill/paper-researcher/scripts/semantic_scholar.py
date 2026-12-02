# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "httpx==0.28.1",
# ]
# ///

"""Semantic Scholar CLI for citation metadata and bounded field exploration."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, unquote, urlparse

import httpx


class ToolError(Exception):
    """Raised when a Semantic Scholar query or local archive operation fails."""


API_BASE = "https://api.semanticscholar.org/graph/v1"
API_KEY = os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "").strip()
MAX_CITING_PAPERS = 1000
# The citations endpoint rejects pagination beyond the first 9,999 results for
# any one query. Exhaustive scans therefore partition large result sets by
# publication date before continuing pagination.
MAX_CITATIONS_PER_QUERY = 9999
MAX_RETRIES = 4
MAX_LONG_RATE_LIMIT_WAITS = 8
LONG_RATE_LIMIT_WAIT_SECONDS = 120.0
DEFAULT_FIELD_RESULTS = 30
DEFAULT_BRANCH_LIMIT = 20
DEFAULT_MAX_DEPTH = 2
DEFAULT_MAX_EXPANSIONS = 12
MAX_FIELD_RESULTS = 100
MAX_BRANCH_LIMIT = 100
MAX_DEPTH = 4
MAX_EXPANSIONS = 50
ARCHIVE_CITATION_THRESHOLD = 1000
ARCHIVE_ROOT = Path(
    os.environ.get("PAPER_RESEARCHER_ARCHIVE_DIR", "").strip()
    or (Path(__file__).resolve().parents[1] / "library" / "citation-searches")
).expanduser()

_request_lock = asyncio.Lock()
_last_request_at = 0.0
_paper_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_paper_cache_ttl = 300.0


def _normalize_identifier(value: str) -> str | None:
    """Convert common paper URLs and IDs to Semantic Scholar identifiers."""
    raw = value.strip()
    if not raw:
        raise ToolError("paper must not be empty")

    arxiv_match = re.search(
        r"(?:arxiv\.org/(?:abs|pdf)/|^ARXIV:)(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$",
        raw,
        flags=re.IGNORECASE,
    )
    if arxiv_match:
        return f"ARXIV:{arxiv_match.group(1)}"

    if raw.lower().startswith(("https://doi.org/", "http://doi.org/")):
        doi = unquote(urlparse(raw).path.lstrip("/"))
        return f"DOI:{doi}"

    if raw.lower().startswith("doi:"):
        return "DOI:" + raw[4:].strip()

    if re.fullmatch(r"10\.\d{4,9}/\S+", raw, flags=re.IGNORECASE):
        return f"DOI:{raw}"

    if re.fullmatch(r"[0-9a-f]{40}", raw, flags=re.IGNORECASE):
        return raw

    if re.match(r"^(ARXIV|PMID|PMCID|CorpusId|ACL|MAG):\S+$", raw, flags=re.IGNORECASE):
        return raw

    if "semanticscholar.org/paper/" in raw.lower():
        paper_id_match = re.search(r"/([0-9a-f]{40})(?:[/?#]|$)", raw, flags=re.IGNORECASE)
        if paper_id_match:
            return paper_id_match.group(1)

    return None


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After", "")
    try:
        return min(max(float(retry_after), 0.0), 30.0)
    except ValueError:
        return min(1.5 * (2**attempt), 30.0)


def _long_retry_delay(response: httpx.Response) -> float:
    retry_after = response.headers.get("Retry-After", "")
    try:
        server_delay = float(retry_after)
    except ValueError:
        server_delay = 0.0
    return min(max(server_delay, LONG_RATE_LIMIT_WAIT_SECONDS), 300.0)


async def _request(
    path: str,
    params: dict[str, Any],
    *,
    on_long_rate_limit_wait: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Call Semantic Scholar with serialization, throttling, and bounded retry."""
    global _last_request_at

    headers = {"Accept": "application/json"}
    if API_KEY:
        headers["x-api-key"] = API_KEY

    async with _request_lock:
        # Semantic Scholar's introductory API-key quota is typically 1 request/s.
        # Keep the default conservative; 429 responses still receive bounded retry.
        interval = 1.05 if API_KEY else 1.1
        elapsed = time.monotonic() - _last_request_at
        if elapsed < interval:
            await asyncio.sleep(interval - elapsed)

        url = f"{API_BASE}/{path}"
        async with httpx.AsyncClient(timeout=45.0, follow_redirects=False) as client:
            long_wait_count = 0
            attempt = 0
            while True:
                try:
                    response = await client.get(url, params=params, headers=headers)
                except httpx.RequestError as exc:
                    if attempt >= MAX_RETRIES:
                        raise ToolError(f"Semantic Scholar network error: {exc}") from exc
                    await asyncio.sleep(min(1.5 * (2**attempt), 30.0))
                    attempt += 1
                    continue

                _last_request_at = time.monotonic()
                if response.status_code in {429, 502, 503} and attempt < MAX_RETRIES:
                    await asyncio.sleep(_retry_delay(response, attempt))
                    attempt += 1
                    continue
                if response.status_code == 404:
                    raise ToolError("Semantic Scholar could not find this paper.")
                if response.status_code in {401, 403}:
                    raise ToolError(
                        "Semantic Scholar rejected the request. Check SEMANTIC_SCHOLAR_API_KEY."
                    )
                if response.status_code == 429:
                    if long_wait_count >= MAX_LONG_RATE_LIMIT_WAITS:
                        raise ToolError(
                            "Semantic Scholar rate limit persisted after short retries "
                            f"and {long_wait_count} long cooldowns. The exhaustive-scan "
                            "checkpoint was preserved for a later resume."
                        )
                    if on_long_rate_limit_wait is not None:
                        on_long_rate_limit_wait()
                    await asyncio.sleep(_long_retry_delay(response))
                    long_wait_count += 1
                    attempt = 0
                    continue
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    raise ToolError(
                        f"Semantic Scholar returned HTTP {response.status_code}."
                    ) from exc

                try:
                    payload = response.json()
                except ValueError as exc:
                    raise ToolError("Semantic Scholar returned invalid JSON.") from exc
                if not isinstance(payload, dict):
                    raise ToolError("Semantic Scholar returned an unexpected response.")
                return payload

    raise ToolError("Semantic Scholar request failed unexpectedly.")


async def _resolve_paper(paper: str) -> dict[str, Any]:
    cache_key = paper.strip().casefold()
    cached = _paper_cache.get(cache_key)
    if cached and time.monotonic() - cached[0] < _paper_cache_ttl:
        return dict(cached[1])

    fields = "paperId,title,year,citationCount,externalIds"
    identifier = _normalize_identifier(paper)
    if identifier:
        encoded_identifier = quote(identifier, safe=":/")
        result = await _request(f"paper/{encoded_identifier}", {"fields": fields})
        result["matchScore"] = None
        resolved = result
    else:
        result = await _request(
            "paper/search/match",
            {"query": paper.strip(), "fields": fields},
        )
        matches = result.get("data") or []
        if not matches or not isinstance(matches[0], dict):
            raise ToolError("Semantic Scholar could not match this paper title.")
        resolved = matches[0]

    cached_at = time.monotonic()
    _paper_cache[cache_key] = (cached_at, dict(resolved))
    paper_id = str(resolved.get("paperId") or "").casefold()
    if paper_id:
        _paper_cache[paper_id] = (cached_at, dict(resolved))
    return resolved


def _paper_summary(paper: dict[str, Any]) -> dict[str, Any]:
    return {
        "paper_id": paper.get("paperId"),
        "title": paper.get("title"),
        "year": paper.get("year"),
        "citation_count": int(paper.get("citationCount") or 0),
        "match_score": paper.get("matchScore"),
        "source": "Semantic Scholar",
    }


def _compact_paper(paper: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize the compact metadata used by citation and exploration tools."""
    paper_id = str(paper.get("paperId") or "").strip()
    title = str(paper.get("title") or "").strip()
    if not paper_id or not title:
        return None

    authors = [
        str(author.get("name") or "").strip()
        for author in (paper.get("authors") or [])
        if isinstance(author, dict) and str(author.get("name") or "").strip()
    ]
    fields_of_study = [
        str(field).strip()
        for field in (paper.get("fieldsOfStudy") or [])
        if str(field).strip()
    ]
    return {
        "paper_id": paper_id,
        "title": title,
        "year": paper.get("year"),
        "authors": authors,
        "venue": str(paper.get("venue") or "").strip() or None,
        "fields_of_study": fields_of_study,
        "citation_count": int(paper.get("citationCount") or 0),
    }


def _validate_int(name: str, value: int, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError(f"{name} must be an integer.")
    if value < minimum or value > maximum:
        raise ToolError(f"{name} must be between {minimum} and {maximum}.")
    return value


def _output_rank(paper: dict[str, Any]) -> tuple[int, int, str, str]:
    """Sort papers by citations, recency, then stable identifiers."""
    return (
        -int(paper.get("citation_count") or 0),
        -int(paper.get("year") or 0),
        str(paper.get("title") or "").casefold(),
        str(paper.get("paper_id") or ""),
    )


def _citation_checkpoint_path(
    paper_id: str,
    selection_limit: int | None,
) -> Path:
    suffix = str(selection_limit) if selection_limit is not None else "all"
    checkpoint_dir = Path(__file__).resolve().parents[1] / "tmp" / "citation-checkpoints"
    return checkpoint_dir / f"{paper_id}-top-{suffix}.json"


def _load_citation_checkpoint(path: Path, paper_id: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get("paper_id") != paper_id:
        return None
    return payload


def _write_citation_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary.replace(path)


def _partition_key(start_date: date | None, end_date: date | None) -> str:
    start = start_date.isoformat() if start_date is not None else ""
    end = end_date.isoformat() if end_date is not None else ""
    return f"{start}:{end}"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_archive_folder_name(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", title).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:160] or "untitled-paper"


def _archive_paths(paper_id: str, title: str) -> tuple[Path, Path, Path]:
    folder = ARCHIVE_ROOT / _safe_archive_folder_name(title)
    manifest_path = folder / "manifest.json"
    if manifest_path.exists():
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            existing = {}
        existing_id = str(existing.get("paper_id") or "")
        if existing_id and existing_id != paper_id:
            folder = ARCHIVE_ROOT / f"{_safe_archive_folder_name(title)}--{paper_id[:8]}"
            manifest_path = folder / "manifest.json"
    return folder, manifest_path, folder / "citing-papers.sqlite3"


def _initialize_archive(paper_id: str, title: str) -> dict[str, Any]:
    folder, manifest_path, database_path = _archive_paths(paper_id, title)
    folder.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS citing_papers (
                paper_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                year INTEGER,
                authors_json TEXT NOT NULL,
                venue TEXT,
                fields_of_study_json TEXT NOT NULL,
                citation_count INTEGER NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_citing_papers_rank
                ON citing_papers(citation_count DESC, year DESC, title);
            CREATE INDEX IF NOT EXISTS idx_citing_papers_year
                ON citing_papers(year);
            CREATE TABLE IF NOT EXISTS scans (
                scan_id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                scan_mode TEXT NOT NULL,
                reported_citation_count INTEGER NOT NULL,
                page_request_count INTEGER NOT NULL DEFAULT 0,
                scanned_record_count INTEGER NOT NULL DEFAULT 0,
                usable_record_count INTEGER NOT NULL DEFAULT 0,
                coverage REAL NOT NULL DEFAULT 0,
                scan_complete INTEGER NOT NULL DEFAULT 0,
                complete INTEGER NOT NULL DEFAULT 0,
                warning TEXT
            );
            """
        )
    manifest = {
        "paper_id": paper_id,
        "title": title,
        "source": "Semantic Scholar",
        "database": database_path.name,
        "updated_at": _utc_now(),
    }
    temporary = manifest_path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(manifest_path)
    return {
        "folder": folder,
        "manifest_path": manifest_path,
        "database_path": database_path,
    }


def _archive_start_scan(
    archive: dict[str, Any],
    scan_id: str,
    citation_count: int,
) -> None:
    with sqlite3.connect(archive["database_path"]) as connection:
        connection.execute(
            """
            INSERT OR IGNORE INTO scans (
                scan_id, started_at, scan_mode, reported_citation_count
            ) VALUES (?, ?, ?, ?)
            """,
            (scan_id, _utc_now(), "exhaustive", citation_count),
        )


def _archive_upsert_records(
    archive: dict[str, Any],
    records: list[dict[str, Any]],
) -> None:
    if not records:
        return
    observed_at = _utc_now()
    rows = [
        (
            record["paper_id"],
            record["title"],
            record.get("year"),
            json.dumps(record.get("authors") or [], ensure_ascii=False),
            record.get("venue"),
            json.dumps(record.get("fields_of_study") or [], ensure_ascii=False),
            int(record.get("citation_count") or 0),
            observed_at,
            observed_at,
        )
        for record in records
    ]
    with sqlite3.connect(archive["database_path"]) as connection:
        connection.executemany(
            """
            INSERT INTO citing_papers (
                paper_id, title, year, authors_json, venue,
                fields_of_study_json, citation_count, first_seen_at, last_seen_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(paper_id) DO UPDATE SET
                title = excluded.title,
                year = excluded.year,
                authors_json = excluded.authors_json,
                venue = excluded.venue,
                fields_of_study_json = excluded.fields_of_study_json,
                citation_count = excluded.citation_count,
                last_seen_at = excluded.last_seen_at
            """,
            rows,
        )


def _archive_finish_scan(
    archive: dict[str, Any],
    scan_id: str,
    fetch_info: dict[str, Any],
    citation_count: int,
    warning: str | None,
) -> int:
    with sqlite3.connect(archive["database_path"]) as connection:
        archived_record_count = int(
            connection.execute("SELECT COUNT(*) FROM citing_papers").fetchone()[0]
        )
        connection.execute(
            """
            UPDATE scans SET
                completed_at = ?, page_request_count = ?, scanned_record_count = ?,
                usable_record_count = ?, coverage = ?, scan_complete = ?,
                complete = ?, warning = ?
            WHERE scan_id = ?
            """,
            (
                _utc_now(),
                int(fetch_info["page_request_count"]),
                int(fetch_info["api_returned_records"]),
                int(fetch_info["usable_record_count"]),
                (int(fetch_info["usable_record_count"]) / citation_count)
                if citation_count
                else 1.0,
                int(bool(fetch_info["scan_complete"])),
                int(bool(fetch_info["complete"])),
                warning,
                scan_id,
            ),
        )

    manifest_path = archive["manifest_path"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    manifest.update(
        {
            "updated_at": _utc_now(),
            "archived_record_count": archived_record_count,
            "latest_scan": {
                "scan_id": scan_id,
                "citation_scan_mode": fetch_info["scan_mode"],
                "reported_citation_count": citation_count,
                "citation_page_request_count": fetch_info["page_request_count"],
                "scanned_citation_record_count": fetch_info[
                    "api_returned_records"
                ],
                "usable_citation_record_count": fetch_info[
                    "usable_record_count"
                ],
                "scan_complete": fetch_info["scan_complete"],
                "complete": fetch_info["complete"],
                "warning": warning,
            },
        }
    )
    temporary = manifest_path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(manifest_path)
    return archived_record_count


def _find_archive(paper: str) -> dict[str, Any]:
    query = paper.strip().casefold()
    if not query:
        raise ToolError("paper must not be empty")
    matches: list[dict[str, Any]] = []
    for manifest_path in ARCHIVE_ROOT.glob("*/manifest.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        paper_id = str(manifest.get("paper_id") or "")
        title = str(manifest.get("title") or "")
        if query in {paper_id.casefold(), title.casefold(), manifest_path.parent.name.casefold()}:
            matches.append(
                {
                    "folder": manifest_path.parent,
                    "manifest_path": manifest_path,
                    "database_path": manifest_path.parent
                    / str(manifest.get("database") or "citing-papers.sqlite3"),
                    "manifest": manifest,
                }
            )
    if not matches:
        raise ToolError("No saved citation archive matches this paper.")
    if len(matches) > 1:
        raise ToolError("Multiple saved citation archives match; use the paper ID.")
    return matches[0]


async def _get_citing_children(
    paper_id: str,
    citation_count: int,
    *,
    paper_title: str | None = None,
    publication_year: int | None = None,
    selection_limit: int | None = None,
    persist_records: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Scan every citing-paper page and optionally retain only an exact Top-K."""
    if selection_limit is not None:
        selection_limit = _validate_int(
            "selection_limit", selection_limit, 1, MAX_CITING_PAPERS
        )
    if citation_count <= 0:
        return [], {
            "api_returned_records": 0,
            "truncated": False,
            "complete": True,
            "scan_complete": True,
            "page_request_count": 0,
            "usable_record_count": 0,
            "scan_mode": "exhaustive",
        }

    page_request_count = 0
    api_returned_records = 0
    records_by_id: dict[str, dict[str, Any]] = {}
    seen_ids: set[str] = set()
    completed_partitions: set[str] = set()
    split_partitions: set[str] = set()
    checkpoint_path = _citation_checkpoint_path(paper_id, selection_limit)
    checkpoint_resumed = False
    long_rate_limit_wait_count = 0
    scan_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{time.time_ns()}"
    archive: dict[str, Any] | None = None

    checkpoint = _load_citation_checkpoint(checkpoint_path, paper_id)
    if checkpoint is not None:
        checkpoint_resumed = True
        scan_id = str(checkpoint.get("scan_id") or scan_id)
        page_request_count = int(checkpoint.get("page_request_count") or 0)
        api_returned_records = int(checkpoint.get("api_returned_records") or 0)
        long_rate_limit_wait_count = int(
            checkpoint.get("long_rate_limit_wait_count") or 0
        )
        seen_ids.update(
            str(value)
            for value in (checkpoint.get("seen_ids") or [])
            if str(value)
        )
        completed_partitions.update(
            str(value)
            for value in (checkpoint.get("completed_partitions") or [])
            if str(value)
        )
        split_partitions.update(
            str(value)
            for value in (checkpoint.get("split_partitions") or [])
            if str(value)
        )
        for raw in checkpoint.get("top_records") or []:
            if not isinstance(raw, dict):
                continue
            record_id = str(raw.get("paper_id") or "")
            if record_id:
                records_by_id[record_id] = raw

    if (
        persist_records
        and citation_count > ARCHIVE_CITATION_THRESHOLD
        and paper_title
    ):
        archive = _initialize_archive(paper_id, paper_title)
        _archive_start_scan(archive, scan_id, citation_count)

    def save_checkpoint() -> None:
        _write_citation_checkpoint(
            checkpoint_path,
            {
                "version": 1,
                "paper_id": paper_id,
                "scan_id": scan_id,
                "selection_limit": selection_limit,
                "page_request_count": page_request_count,
                "api_returned_records": api_returned_records,
                "long_rate_limit_wait_count": long_rate_limit_wait_count,
                "seen_ids": list(seen_ids),
                "top_records": list(records_by_id.values()),
                "completed_partitions": sorted(completed_partitions),
                "split_partitions": sorted(split_partitions),
            },
        )

    def prepare_long_rate_limit_wait() -> None:
        nonlocal long_rate_limit_wait_count
        long_rate_limit_wait_count += 1
        save_checkpoint()

    def retain(raw_records: list[Any]) -> None:
        compact_records: list[dict[str, Any]] = []
        for entry in raw_records:
            citing = entry.get("citingPaper") if isinstance(entry, dict) else None
            if not isinstance(citing, dict):
                continue
            compact = _compact_paper(citing)
            if compact is None:
                continue
            compact_records.append(compact)
            if compact["paper_id"] in seen_ids:
                continue
            seen_ids.add(compact["paper_id"])
            records_by_id[compact["paper_id"]] = compact

        if archive is not None:
            _archive_upsert_records(archive, compact_records)

        if selection_limit is not None and len(records_by_id) > selection_limit:
            best = sorted(records_by_id.values(), key=_output_rank)[:selection_limit]
            records_by_id.clear()
            records_by_id.update({paper["paper_id"]: paper for paper in best})

    async def scan_partition(
        start_date: date | None,
        end_date: date | None,
    ) -> None:
        """Scan one date range, bisecting it before the 9,999-result ceiling."""
        nonlocal page_request_count, api_returned_records

        partition = _partition_key(start_date, end_date)
        if partition in completed_partitions:
            return
        if partition in split_partitions:
            if start_date is None or end_date is None or start_date >= end_date:
                raise ToolError(f"Invalid saved citation partition: {partition}")
            midpoint = start_date + (end_date - start_date) // 2
            await scan_partition(start_date, midpoint)
            await scan_partition(midpoint + timedelta(days=1), end_date)
            completed_partitions.add(partition)
            save_checkpoint()
            return

        offset = 0
        while True:
            remaining = MAX_CITATIONS_PER_QUERY - offset
            if remaining <= 0:
                raw_next = offset
            else:
                params: dict[str, Any] = {
                    "offset": offset,
                    "limit": min(MAX_CITING_PAPERS, remaining),
                    "fields": "title,year,authors,venue,fieldsOfStudy,citationCount",
                }
                if start_date is not None or end_date is not None:
                    start = start_date.isoformat() if start_date is not None else ""
                    end = end_date.isoformat() if end_date is not None else ""
                    params["publicationDateOrYear"] = f"{start}:{end}"

                response = await _request(
                    f"paper/{paper_id}/citations",
                    params,
                    on_long_rate_limit_wait=prepare_long_rate_limit_wait,
                )
                page_request_count += 1
                raw_records = response.get("data") or []
                api_returned_records += len(raw_records)
                retain(raw_records)

                response_next = response.get("next")
                raw_next = response_next if isinstance(response_next, int) else None
                if raw_next is None:
                    completed_partitions.add(partition)
                    save_checkpoint()
                    return
                if raw_next <= offset:
                    raise ToolError(
                        "Semantic Scholar returned a non-advancing citations offset."
                    )
                if raw_next < MAX_CITATIONS_PER_QUERY:
                    offset = raw_next
                    continue

            # This filtered query has more results than the endpoint can expose.
            # Retry as two non-overlapping inclusive date ranges.
            if start_date is None or end_date is None or start_date >= end_date:
                label_start = start_date.isoformat() if start_date else "open"
                label_end = end_date.isoformat() if end_date else "open"
                raise ToolError(
                    "Semantic Scholar has at least 9,999 citations in the date "
                    f"partition {label_start}:{label_end}; the Graph API cannot "
                    "exhaustively page this indivisible partition."
                )
            midpoint = start_date + (end_date - start_date) // 2
            split_partitions.add(partition)
            save_checkpoint()
            await scan_partition(start_date, midpoint)
            await scan_partition(midpoint + timedelta(days=1), end_date)
            completed_partitions.add(partition)
            save_checkpoint()
            return

    current_year = date.today().year
    start_year = (
        publication_year
        if isinstance(publication_year, int) and publication_year > 0
        else current_year - 50
    )
    # Include anomalous citations dated before the target paper, then use
    # bounded yearly partitions that can be recursively split. Keep a final
    # open range for future-dated metadata.
    await scan_partition(None, date(start_year - 1, 12, 31))
    for year in range(start_year, current_year + 2):
        await scan_partition(date(year, 1, 1), date(year, 12, 31))
    await scan_partition(date(current_year + 2, 1, 1), None)

    try:
        checkpoint_path.unlink()
    except FileNotFoundError:
        pass

    records = sorted(records_by_id.values(), key=_output_rank)
    if selection_limit is not None:
        records = records[:selection_limit]
    scan_complete = True
    complete = len(seen_ids) == citation_count
    fetch_info = {
        "api_returned_records": api_returned_records,
        "truncated": False,
        "complete": complete,
        "scan_complete": scan_complete,
        "page_request_count": page_request_count,
        "usable_record_count": len(seen_ids),
        "scan_mode": "exhaustive",
        "checkpoint_resumed": checkpoint_resumed,
        "long_rate_limit_wait_count": long_rate_limit_wait_count,
    }
    archived_record_count = 0
    if archive is not None:
        archive_warning = (
            "All date partitions were requested, but usable unique metadata did "
            "not match the reported citation count."
            if not complete
            else None
        )
        archived_record_count = _archive_finish_scan(
            archive, scan_id, fetch_info, citation_count, archive_warning
        )
    fetch_info.update(
        {
            "records_archived": archive is not None,
            "archived_record_count": archived_record_count,
            "archive_folder": str(archive["folder"]) if archive is not None else None,
            "archive_database": (
                str(archive["database_path"]) if archive is not None else None
            ),
        }
    )
    return records, fetch_info


async def get_citation_count(paper: str) -> dict[str, Any]:
    """Get a paper's total Semantic Scholar citation count.

    `paper` may be an exact title, arXiv URL/ID, DOI URL/ID, Semantic Scholar
    paper URL/ID, PMID, PMCID, CorpusId, ACL ID, or MAG ID.
    """
    return _paper_summary(await _resolve_paper(paper))


async def get_citing_papers(paper: str) -> dict[str, Any]:
    """Scan all citing papers and return up to 1000 most-cited records.

    Always scans every citations page and returns the paper's total citation
    count and scan metrics. When more than 1000 usable records exist, the full
    metadata is archived locally while the CLI output contains only the 1000
    most-cited records.
    """
    resolved = await _resolve_paper(paper)
    summary = _paper_summary(resolved)
    total = summary["citation_count"]
    records, fetch_info = await _get_citing_children(
        summary["paper_id"],
        total,
        paper_title=summary.get("title"),
        publication_year=summary.get("year"),
        selection_limit=MAX_CITING_PAPERS,
        persist_records=total > ARCHIVE_CITATION_THRESHOLD,
    )

    truncated = fetch_info["usable_record_count"] > len(records)
    warnings: list[str] = []
    if truncated:
        archive_note = (
            "完整记录已保存到本地档案。"
            if fetch_info.get("records_archived")
            else "完整记录未建立本地档案。"
        )
        warnings.append(
            f"已扫描全部引用分页并获得 {fetch_info['usable_record_count']} 条"
            f"可用且去重的元数据；本次响应仅返回引用量最高的 {len(records)} 条，"
            f"{archive_note}"
        )
    if not fetch_info["complete"]:
        warnings.append(
            f"警告：已请求所有 citations 分页，但 Semantic Scholar 报告 "
            f"{total} 次引用，本次只得到 "
            f"{fetch_info['usable_record_count']} 条可用且去重的元数据。"
        )
    warning = " ".join(warnings) or None

    return {
        **summary,
        "maximum_papers": MAX_CITING_PAPERS,
        "citation_scan_mode": "exhaustive",
        "citation_page_request_count": fetch_info["page_request_count"],
        "scanned_citation_record_count": fetch_info["api_returned_records"],
        "usable_citation_record_count": fetch_info["usable_record_count"],
        "checkpoint_resumed": fetch_info["checkpoint_resumed"],
        "long_rate_limit_wait_count": fetch_info["long_rate_limit_wait_count"],
        "returned_paper_count": len(records),
        "coverage": (
            fetch_info["usable_record_count"] / total if total else 1.0
        ),
        "scan_complete": fetch_info["scan_complete"],
        "truncated": truncated,
        "complete": fetch_info["complete"],
        "warning": warning,
        "records_archived": fetch_info.get("records_archived", False),
        "archived_record_count": fetch_info.get("archived_record_count", 0),
        "archive_folder": fetch_info.get("archive_folder"),
        "archive_database": fetch_info.get("archive_database"),
        "citing_papers": [
            {key: value for key, value in record.items() if key != "paper_id"}
            for record in records
        ],
    }


async def get_top_citing_papers(
    paper: str,
    limit: int = DEFAULT_BRANCH_LIMIT,
) -> dict[str, Any]:
    """Return a paper's most-cited citing papers across all citing records.

    Always follows every citations page and selects Top-K across all usable
    records. Exhaustive scans can require hundreds of API requests for highly
    cited papers.
    """
    limit = _validate_int("limit", limit, 1, MAX_BRANCH_LIMIT)
    resolved = await _resolve_paper(paper)
    summary = _paper_summary(resolved)
    total = summary["citation_count"]
    records, fetch_info = await _get_citing_children(
        summary["paper_id"],
        total,
        paper_title=summary.get("title"),
        publication_year=summary.get("year"),
        selection_limit=limit,
        persist_records=total > ARCHIVE_CITATION_THRESHOLD,
    )

    warning = None
    if not fetch_info["complete"]:
        warning = (
            f"警告：已请求所有 citations 分页，但 Semantic Scholar 报告 "
            f"{total} 次引用，本次只得到 "
            f"{fetch_info['usable_record_count']} 条可用且去重的元数据；"
            "Top-K 仅对本次可用记录严格成立。"
        )

    return {
        **summary,
        "requested_top_k": limit,
        "citation_scan_mode": "exhaustive",
        "citation_page_request_count": fetch_info["page_request_count"],
        "scanned_citation_record_count": fetch_info["api_returned_records"],
        "usable_citation_record_count": fetch_info["usable_record_count"],
        "checkpoint_resumed": fetch_info["checkpoint_resumed"],
        "long_rate_limit_wait_count": fetch_info["long_rate_limit_wait_count"],
        "coverage": (
            fetch_info["usable_record_count"] / total if total else 1.0
        ),
        "scan_complete": fetch_info["scan_complete"],
        "complete": fetch_info["complete"],
        "truncated": fetch_info["truncated"],
        "warning": warning,
        "records_archived": fetch_info.get("records_archived", False),
        "archived_record_count": fetch_info.get("archived_record_count", 0),
        "archive_folder": fetch_info.get("archive_folder"),
        "archive_database": fetch_info.get("archive_database"),
        "returned_paper_count": len(records),
        "top_citing_papers": [
            {key: value for key, value in record.items() if key != "paper_id"}
            for record in records
        ],
    }


async def query_saved_citing_papers(
    paper: str,
    limit: int = DEFAULT_BRANCH_LIMIT,
    exclude_title_terms: list[str] | None = None,
    exclude_fields_of_study: list[str] | None = None,
    min_year: int | None = None,
    max_year: int | None = None,
) -> dict[str, Any]:
    """Filter and rank a saved citation archive without network requests.

    Results are ordered by each citing paper's own citation count. Title-term
    exclusions are case-insensitive substring matches. Field exclusions are
    case-insensitive exact matches against Semantic Scholar fields of study.
    """
    limit = _validate_int("limit", limit, 1, 1000)
    if min_year is not None:
        min_year = _validate_int("min_year", min_year, 1, 9999)
    if max_year is not None:
        max_year = _validate_int("max_year", max_year, 1, 9999)
    if min_year is not None and max_year is not None and min_year > max_year:
        raise ToolError("min_year must not exceed max_year.")

    def normalized_terms(name: str, values: list[str] | None) -> list[str]:
        if values is None:
            return []
        if not isinstance(values, list) or any(
            not isinstance(value, str) for value in values
        ):
            raise ToolError(f"{name} must be a list of strings.")
        return [value.strip().casefold() for value in values if value.strip()]

    title_terms = normalized_terms("exclude_title_terms", exclude_title_terms)
    excluded_fields = set(
        normalized_terms("exclude_fields_of_study", exclude_fields_of_study)
    )
    archive = _find_archive(paper)
    database_path = archive["database_path"]
    if not database_path.exists():
        raise ToolError("The saved citation archive database is missing.")

    clauses: list[str] = []
    parameters: list[Any] = []
    if min_year is not None:
        clauses.append("year >= ?")
        parameters.append(min_year)
    if max_year is not None:
        clauses.append("year <= ?")
        parameters.append(max_year)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT paper_id, title, year, authors_json, venue,
               fields_of_study_json, citation_count
        FROM citing_papers
        {where}
        ORDER BY citation_count DESC, year DESC, title, paper_id
    """

    matched_count = 0
    papers: list[dict[str, Any]] = []
    with sqlite3.connect(database_path) as connection:
        archived_record_count = int(
            connection.execute("SELECT COUNT(*) FROM citing_papers").fetchone()[0]
        )
        for row in connection.execute(sql, parameters):
            title = str(row[1] or "")
            if any(term in title.casefold() for term in title_terms):
                continue
            try:
                fields = json.loads(row[5] or "[]")
            except ValueError:
                fields = []
            normalized_fields = {
                str(field).casefold() for field in fields if str(field).strip()
            }
            if excluded_fields.intersection(normalized_fields):
                continue
            matched_count += 1
            if len(papers) >= limit:
                continue
            try:
                authors = json.loads(row[3] or "[]")
            except ValueError:
                authors = []
            papers.append(
                {
                    "paper_id": row[0],
                    "title": title,
                    "year": row[2],
                    "authors": authors,
                    "venue": row[4],
                    "fields_of_study": fields,
                    "citation_count": int(row[6] or 0),
                }
            )

    manifest = archive["manifest"]
    return {
        "paper_id": manifest.get("paper_id"),
        "title": manifest.get("title"),
        "source": "local Semantic Scholar citation archive",
        "network_requests_made": 0,
        "archive_folder": str(archive["folder"]),
        "archive_database": str(database_path),
        "archived_record_count": archived_record_count,
        "latest_scan": manifest.get("latest_scan"),
        "filters": {
            "exclude_title_terms": exclude_title_terms or [],
            "exclude_fields_of_study": exclude_fields_of_study or [],
            "min_year": min_year,
            "max_year": max_year,
        },
        "matched_paper_count": matched_count,
        "returned_paper_count": len(papers),
        "papers": papers,
    }


async def explore_field(
    query: str,
    result_limit: int = DEFAULT_FIELD_RESULTS,
    branch_limit: int = DEFAULT_BRANCH_LIMIT,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_expansions: int = DEFAULT_MAX_EXPANSIONS,
) -> dict[str, Any]:
    """Build a bounded Top-K citation tree for a research-field query.

    The initial pool contains the most-cited Semantic Scholar bulk-search
    matches. It then expands papers in descending citation-count order. A
    citing paper enters the fixed-size result pool only when its citation count
    is strictly greater than the current last-place paper. Newly admitted
    papers can themselves be expanded until the depth or request budget is
    reached. Every expanded node scans all citations pages before selecting its
    branch Top-K. This is still a bounded discovery heuristic, not an exhaustive
    field ranking.
    """
    query = query.strip()
    if not query:
        raise ToolError("query must not be empty")
    result_limit = _validate_int("result_limit", result_limit, 5, MAX_FIELD_RESULTS)
    branch_limit = _validate_int("branch_limit", branch_limit, 1, MAX_BRANCH_LIMIT)
    max_depth = _validate_int("max_depth", max_depth, 1, MAX_DEPTH)
    max_expansions = _validate_int(
        "max_expansions", max_expansions, 1, MAX_EXPANSIONS
    )
    search = await _request(
        "paper/search/bulk",
        {
            "query": query,
            "limit": result_limit,
            "sort": "citationCount:desc",
            "fields": "title,year,authors,venue,fieldsOfStudy,citationCount",
        },
    )
    roots = [
        compact
        for raw in (search.get("data") or [])
        if isinstance(raw, dict) and (compact := _compact_paper(raw)) is not None
    ]
    roots.sort(key=_output_rank)
    roots = roots[:result_limit]
    if not roots:
        raise ToolError("Semantic Scholar found no papers for this field query.")

    nodes: dict[str, dict[str, Any]] = {}
    pool_ids: set[str] = set()
    frontier: list[str] = []
    for root in roots:
        paper_id = root["paper_id"]
        nodes[paper_id] = {
            **root,
            "depth": 0,
            "source": "initial_field_search",
            "discovered_from": [],
        }
        pool_ids.add(paper_id)
        frontier.append(paper_id)

    explored: set[str] = set()
    expansion_count = 0
    examined_child_count = 0
    admitted_descendant_count = 0
    replaced_count = 0
    citation_page_request_count = 0
    scanned_citation_record_count = 0
    warnings: list[str] = []
    incomplete_expansions: list[str] = []

    while frontier and expansion_count < max_expansions:
        frontier.sort(key=lambda paper_id: _output_rank(nodes[paper_id]))
        parent_id = frontier.pop(0)
        if parent_id in explored or parent_id not in pool_ids:
            continue
        parent = nodes[parent_id]
        if int(parent["depth"]) >= max_depth:
            continue

        explored.add(parent_id)
        expansion_count += 1
        children, fetch_info = await _get_citing_children(
            parent_id,
            int(parent["citation_count"]),
            publication_year=parent.get("year"),
            selection_limit=branch_limit,
        )
        citation_page_request_count += int(fetch_info["page_request_count"])
        scanned_citation_record_count += int(fetch_info["api_returned_records"])
        if not fetch_info["complete"]:
            incomplete_expansions.append(parent["title"])

        for child in children:
            examined_child_count += 1
            child_id = child["paper_id"]
            if child_id in nodes:
                known = nodes[child_id]
                if parent["title"] not in known["discovered_from"]:
                    known["discovered_from"].append(parent["title"])
                continue

            child_node = {
                **child,
                "depth": int(parent["depth"]) + 1,
                "source": "citation_tree",
                "discovered_from": [parent["title"]],
            }
            nodes[child_id] = child_node

            if len(pool_ids) < result_limit:
                pool_ids.add(child_id)
                frontier.append(child_id)
                admitted_descendant_count += 1
                continue

            worst_id = max(pool_ids, key=lambda paper_id: _output_rank(nodes[paper_id]))
            worst = nodes[worst_id]
            if child_node["citation_count"] <= worst["citation_count"]:
                continue

            pool_ids.remove(worst_id)
            pool_ids.add(child_id)
            frontier.append(child_id)
            admitted_descendant_count += 1
            replaced_count += 1

    if incomplete_expansions:
        warnings.append(
            f"{len(incomplete_expansions)} 个已展开节点完成了分页扫描，"
            "但 Semantic Scholar 报告的引用总数与实际返回记录数不一致；"
            "Top-K 仅对本次可用记录严格成立。"
        )
    if frontier and expansion_count >= max_expansions:
        warnings.append(
            f"搜索在达到 {max_expansions} 次节点展开上限后停止，仍有候选节点未展开。"
        )
    warnings.append(
        "该结果是启发式发现集，会偏向早发表且引用量高的论文，不是对整个领域的穷尽排名。"
    )

    ranked = sorted((nodes[paper_id] for paper_id in pool_ids), key=_output_rank)
    result_papers: list[dict[str, Any]] = []
    for rank, paper in enumerate(ranked, start=1):
        result_papers.append(
            {
                "rank": rank,
                "title": paper["title"],
                "year": paper["year"],
                "authors": paper["authors"],
                "venue": paper["venue"],
                "fields_of_study": paper["fields_of_study"],
                "citation_count": paper["citation_count"],
                "source": paper["source"],
                "depth": paper["depth"],
                "discovered_from": paper["discovered_from"],
            }
        )

    stopped_reason = (
        "max_expansions_reached"
        if frontier and expansion_count >= max_expansions
        else "frontier_exhausted_or_depth_limit_reached"
    )
    return {
        "query": query,
        "algorithm": "bounded_best_first_citation_expansion",
        "algorithm_description": (
            "固定容量 Top-K 候选池 + 按引用量排序的最佳优先引用扩展"
        ),
        "exhaustive": False,
        "parameters": {
            "result_limit": result_limit,
            "branch_limit": branch_limit,
            "max_depth": max_depth,
            "max_expansions": max_expansions,
            "citation_scan_mode": "exhaustive",
        },
        "estimated_initial_matches": search.get("total"),
        "initial_paper_count": len(roots),
        "expansion_count": expansion_count,
        "citation_page_request_count": citation_page_request_count,
        "scanned_citation_record_count": scanned_citation_record_count,
        "examined_child_count": examined_child_count,
        "admitted_descendant_count": admitted_descendant_count,
        "replaced_count": replaced_count,
        "result_count": len(result_papers),
        "cutoff_citation_count": (
            result_papers[-1]["citation_count"] if result_papers else None
        ),
        "stopped_reason": stopped_reason,
        "incomplete_expansion_titles": incomplete_expansions,
        "warnings": warnings,
        "papers": result_papers,
        "source": "Semantic Scholar",
    }


def _build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for Semantic Scholar citation workflows."""
    parser = argparse.ArgumentParser(
        description="Semantic Scholar citation metadata and bounded field exploration CLI."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    count_parser = subparsers.add_parser(
        "count", help="Get a paper's total Semantic Scholar citation count."
    )
    count_parser.add_argument("paper", help="Paper title, arXiv/DOI/S2 URL or ID.")

    citing_parser = subparsers.add_parser(
        "citing", help="Scan all citing papers and return up to 1000 most-cited records."
    )
    citing_parser.add_argument("paper", help="Paper title, arXiv/DOI/S2 URL or ID.")

    top_parser = subparsers.add_parser(
        "top-citing",
        help="Return a paper's Top-K most-cited citing papers across all citing records.",
    )
    top_parser.add_argument("paper", help="Paper title, arXiv/DOI/S2 URL or ID.")
    top_parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_BRANCH_LIMIT,
        help=f"Number of top citing papers to return (default: {DEFAULT_BRANCH_LIMIT}).",
    )

    saved_parser = subparsers.add_parser(
        "query-saved",
        help="Filter and rank a saved local citation archive without network requests.",
    )
    saved_parser.add_argument("paper", help="Paper title, paper ID, or archive folder.")
    saved_parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_BRANCH_LIMIT,
        help=f"Maximum matching papers to return (default: {DEFAULT_BRANCH_LIMIT}).",
    )
    saved_parser.add_argument(
        "--exclude-title-term",
        action="append",
        dest="exclude_title_terms",
        default=None,
        help="Case-insensitive substring to exclude from titles (repeatable).",
    )
    saved_parser.add_argument(
        "--exclude-field",
        action="append",
        dest="exclude_fields_of_study",
        default=None,
        help="Case-insensitive field of study to exclude (repeatable).",
    )
    saved_parser.add_argument("--min-year", type=int, default=None, help="Minimum year.")
    saved_parser.add_argument("--max-year", type=int, default=None, help="Maximum year.")

    explore_parser = subparsers.add_parser(
        "explore",
        help="Build a bounded Top-K citation tree for a research-field query.",
    )
    explore_parser.add_argument("query", help="English research-field search query.")
    explore_parser.add_argument(
        "--result-limit",
        type=int,
        default=DEFAULT_FIELD_RESULTS,
        help=f"Candidate pool size (default: {DEFAULT_FIELD_RESULTS}).",
    )
    explore_parser.add_argument(
        "--branch-limit",
        type=int,
        default=DEFAULT_BRANCH_LIMIT,
        help=f"Top-K citing papers examined per expanded node (default: {DEFAULT_BRANCH_LIMIT}).",
    )
    explore_parser.add_argument(
        "--max-depth",
        type=int,
        default=DEFAULT_MAX_DEPTH,
        help=f"Maximum citation tree depth (default: {DEFAULT_MAX_DEPTH}).",
    )
    explore_parser.add_argument(
        "--max-expansions",
        type=int,
        default=DEFAULT_MAX_EXPANSIONS,
        help=f"Maximum expanded nodes (default: {DEFAULT_MAX_EXPANSIONS}).",
    )

    return parser


async def _run_cli(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "count":
        return await get_citation_count(args.paper)
    if args.command == "citing":
        return await get_citing_papers(args.paper)
    if args.command == "top-citing":
        return await get_top_citing_papers(args.paper, limit=args.limit)
    if args.command == "query-saved":
        return await query_saved_citing_papers(
            args.paper,
            limit=args.limit,
            exclude_title_terms=args.exclude_title_terms,
            exclude_fields_of_study=args.exclude_fields_of_study,
            min_year=args.min_year,
            max_year=args.max_year,
        )
    if args.command == "explore":
        return await explore_field(
            args.query,
            result_limit=args.result_limit,
            branch_limit=args.branch_limit,
            max_depth=args.max_depth,
            max_expansions=args.max_expansions,
        )
    raise ToolError(f"Unknown command: {args.command}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        result = asyncio.run(_run_cli(args))
    except ToolError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
