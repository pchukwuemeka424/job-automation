"""Job Hunter Agent: discover vacancies from the Adzuna Job Search API."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import get_settings
from app.integrations.adzuna import adzuna_client
from app.models.enums import JobProvider
from app.models.job import Job
from app.models.preferences import JobPreferences
from app.services.sponsorship import classify_sponsorship

logger = logging.getLogger(__name__)

MAX_SEARCH_QUERIES = 5
STALE_AFTER_DAYS = 21
NON_GEOGRAPHIC_LOCATIONS = {"remote", "anywhere", "hybrid", "uk", "united kingdom"}

COUNTRY_NAME_TO_ADZUNA_CODE: dict[str, str] = {
    "united kingdom": "gb",
    "uk": "gb",
    "gb": "gb",
    "great britain": "gb",
    "united states": "us",
    "usa": "us",
    "us": "us",
    "canada": "ca",
    "australia": "au",
    "new zealand": "nz",
    "germany": "de",
    "france": "fr",
    "netherlands": "nl",
    "spain": "es",
    "italy": "it",
    "austria": "at",
    "belgium": "be",
    "switzerland": "ch",
    "poland": "pl",
    "brazil": "br",
    "india": "in",
    "singapore": "sg",
    "south africa": "za",
}


class JobHunterAgent:
    async def discover_all(
        self, *, max_queries: int | None = None, max_pages: int | None = None
    ) -> dict[str, Any]:
        if not adzuna_client.is_configured():
            logger.warning("Adzuna credentials missing — skipping job discovery")
            return {"new": 0, "updated": 0, "expired": 0, "errors": 0}
        try:
            result = await self.discover_adzuna(max_queries=max_queries, max_pages=max_pages)
        except Exception as exc:
            logger.exception("Adzuna discovery failed")
            return {"new": 0, "updated": 0, "expired": 0, "errors": 1, "error": str(exc)[:300]}
        result["expired"] = await self.expire_stale_jobs()
        return {**result, "errors": 0}

    async def expire_stale_jobs(self, max_age_days: int = STALE_AFTER_DAYS) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        stale = await Job.find(
            Job.provider == JobProvider.ADZUNA,
            Job.is_expired == False,  # noqa: E712
            Job.last_seen_at < cutoff,
        ).to_list()
        for job in stale:
            job.is_expired = True
            await job.save()
        return len(stale)

    async def _queries_from_preferences(
        self, max_queries: int = MAX_SEARCH_QUERIES
    ) -> tuple[list[str], str, int | None, str | None, dict[str, bool]]:
        queries: list[str] = []
        where = ""
        salary_min: int | None = None
        country_code: str | None = None
        emp_types: set[str] = set()

        for prefs in await JobPreferences.find_all().to_list():
            for title in prefs.job_titles:
                title = title.strip()
                if title and title.lower() not in {q.lower() for q in queries}:
                    queries.append(title)
            if not queries:
                for kw in prefs.keywords_include:
                    kw = kw.strip()
                    if kw and kw.lower() not in {q.lower() for q in queries}:
                        queries.append(kw)
            if not country_code:
                for c in getattr(prefs, "preferred_countries", None) or []:
                    code = COUNTRY_NAME_TO_ADZUNA_CODE.get(c.strip().lower())
                    if code:
                        country_code = code
                        break
            if not where:
                where = next(
                    (
                        loc.strip()
                        for loc in prefs.preferred_locations
                        if loc.strip() and loc.strip().lower() not in NON_GEOGRAPHIC_LOCATIONS
                    ),
                    "",
                )
            if prefs.min_salary and (salary_min is None or prefs.min_salary < salary_min):
                salary_min = prefs.min_salary
            for et in prefs.employment_types or []:
                if et and et.strip():
                    emp_types.add(et.strip().lower())

        emp_flags: dict[str, bool] = {}
        if emp_types == {"full-time"}:
            emp_flags["full_time"] = True
        elif emp_types == {"part-time"}:
            emp_flags["part_time"] = True
        elif emp_types == {"contract"}:
            emp_flags["contract"] = True

        return queries[:max_queries], where, salary_min, country_code, emp_flags

    async def discover_adzuna(
        self,
        *,
        queries: list[str] | None = None,
        where: str = "",
        country: str | None = None,
        max_pages: int | None = None,
        salary_min: int | None = None,
        max_days_old: int = 14,
        max_queries: int | None = None,
    ) -> dict[str, int]:
        """Search Adzuna with explicit queries, or the job titles saved in preferences.

        Each query × page is one Adzuna API call, so queries are capped.
        """
        if not adzuna_client.is_configured():
            raise RuntimeError("Adzuna API credentials are not configured")

        settings = get_settings()
        pages = max_pages or settings.adzuna_max_pages or 1
        per_page = settings.adzuna_results_per_page or 50

        search_queries = [q.strip() for q in (queries or []) if q and q.strip()]
        emp_flags: dict[str, bool] = {}
        pref_country: str | None = None
        if not search_queries:
            (
                search_queries,
                pref_where,
                pref_salary,
                pref_country,
                emp_flags,
            ) = await self._queries_from_preferences(max_queries or MAX_SEARCH_QUERIES)
            where = where or pref_where
            salary_min = salary_min if salary_min is not None else pref_salary
        if not search_queries:
            logger.info("No job titles in preferences — nothing to search on Adzuna")
            return {"new": 0, "updated": 0, "expired": 0}

        cc = (country or pref_country or settings.adzuna_country or "gb").lower().strip()

        new_count = 0
        updated_count = 0
        now = datetime.now(timezone.utc)

        for query in search_queries:
            for page in range(1, pages + 1):
                payload = await adzuna_client.search_jobs(
                    what=query,
                    where=where,
                    country=cc,
                    page=page,
                    salary_min=salary_min,
                    max_days_old=max_days_old,
                    **emp_flags,
                )
                results = payload.get("results") or []
                for raw in results:
                    data = adzuna_client.normalise_job(raw, country=cc)
                    if not data["external_job_id"]:
                        continue
                    data["sponsorship"] = classify_sponsorship(f"{data.get('title', '')} {data.get('description', '')}")
                    existing = await Job.find_one(
                        Job.provider == data["provider"],
                        Job.board_identifier == data["board_identifier"],
                        Job.external_job_id == data["external_job_id"],
                    )
                    if existing is None:
                        await Job(
                            **data, discovered_at=now, last_seen_at=now, is_expired=False
                        ).insert()
                        new_count += 1
                    else:
                        if existing.content_hash != data["content_hash"]:
                            for key, value in data.items():
                                setattr(existing, key, value)
                            updated_count += 1
                        existing.last_seen_at = now
                        existing.is_expired = False
                        await existing.save()
                if len(results) < per_page:
                    break

        return {"new": new_count, "updated": updated_count, "expired": 0}


job_hunter_agent = JobHunterAgent()
