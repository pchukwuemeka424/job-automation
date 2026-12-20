"""Adzuna Job Search API client."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.models.enums import JobProvider

logger = logging.getLogger(__name__)

ADZUNA_BASE_URL = "https://api.adzuna.com/v1/api/jobs"

COUNTRY_CURRENCY: dict[str, str] = {
    "gb": "GBP",
    "us": "USD",
    "ca": "CAD",
    "au": "AUD",
    "nz": "NZD",
    "de": "EUR",
    "fr": "EUR",
    "nl": "EUR",
    "es": "EUR",
    "it": "EUR",
    "at": "EUR",
    "be": "EUR",
    "ch": "CHF",
    "pl": "PLN",
    "br": "BRL",
    "in": "INR",
    "sg": "SGD",
    "za": "ZAR",
}


class AdzunaClient:
    """Async client for the Adzuna Jobs API."""

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.adzuna_app_id and settings.adzuna_app_key)

    async def search_jobs(
        self,
        *,
        what: str = "",
        where: str = "",
        country: str | None = None,
        page: int = 1,
        results_per_page: int | None = None,
        salary_min: int | None = None,
        max_days_old: int | None = 14,
        full_time: bool | None = None,
        part_time: bool | None = None,
        permanent: bool | None = None,
        contract: bool | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        if not settings.adzuna_app_id or not settings.adzuna_app_key:
            raise RuntimeError("Adzuna API credentials (ADZUNA_APP_ID / ADZUNA_APP_KEY) are not configured")

        cc = (country or settings.adzuna_country or "gb").lower().strip()
        per_page = results_per_page or settings.adzuna_results_per_page or 50

        params: dict[str, Any] = {
            "app_id": settings.adzuna_app_id,
            "app_key": settings.adzuna_app_key,
            "results_per_page": min(max(per_page, 1), 50),
            "content-type": "application/json",
        }
        if what:
            params["what"] = what
        if where:
            params["where"] = where
        if salary_min:
            params["salary_min"] = int(salary_min)
        if max_days_old is not None:
            params["max_days_old"] = int(max_days_old)
        if full_time:
            params["full_time"] = 1
        if part_time:
            params["part_time"] = 1
        if permanent:
            params["permanent"] = 1
        if contract:
            params["contract"] = 1

        url = f"{ADZUNA_BASE_URL}/{cc}/search/{max(page, 1)}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()

    def normalise_job(
        self,
        raw: dict[str, Any],
        *,
        country: str = "gb",
        board_identifier: str = "",
        employer_board_id: str = "",
    ) -> dict[str, Any]:
        cc = country.lower().strip() or "gb"
        external_id = str(raw.get("id") or "")
        title = (raw.get("title") or "").strip()
        description = (raw.get("description") or "").strip()
        employer_name = ((raw.get("company") or {}).get("display_name") or "Unknown Employer").strip()

        loc_obj = raw.get("location") or {}
        location = (loc_obj.get("display_name") or "").strip()
        areas = [str(a) for a in (loc_obj.get("area") or []) if a]
        locations = [location] if location else areas

        salary_min = raw.get("salary_min")
        salary_max = raw.get("salary_max")
        salary_min_int = int(round(salary_min)) if isinstance(salary_min, (int, float)) else None
        salary_max_int = int(round(salary_max)) if isinstance(salary_max, (int, float)) else None
        currency = COUNTRY_CURRENCY.get(cc, "")
        salary_raw = ""
        if salary_min_int and salary_max_int and salary_min_int != salary_max_int:
            salary_raw = f"{currency} {salary_min_int:,} - {salary_max_int:,}".strip()
        elif salary_min_int and salary_min_int == salary_max_int:
            salary_raw = f"{currency} {salary_min_int:,}".strip()
        elif salary_min_int:
            salary_raw = f"{currency} {salary_min_int:,}+".strip()

        contract_parts = [
            p.replace("_", " ")
            for p in (raw.get("contract_time"), raw.get("contract_type"))
            if p
        ]
        employment_type = ", ".join(contract_parts)

        text_blob = f"{title} {location} {description}".lower()
        if "remote" in text_blob:
            remote_type = "remote"
        elif "hybrid" in text_blob:
            remote_type = "hybrid"
        elif location:
            remote_type = "onsite"
        else:
            remote_type = "unknown"

        category_label = (raw.get("category") or {}).get("label") or ""
        departments = [category_label] if category_label else []

        posted_at = None
        created_raw = raw.get("created")
        if isinstance(created_raw, str) and created_raw:
            try:
                posted_at = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None

        content_hash = hashlib.sha256(
            f"{title}|{employer_name}|{location}|{description}".encode("utf-8")
        ).hexdigest()

        return {
            "provider": JobProvider.ADZUNA,
            "employer_name": employer_name,
            "employer_board_id": employer_board_id,
            "board_identifier": board_identifier or f"adzuna:{cc}",
            "external_job_id": external_id,
            "title": title,
            "description": description,
            "description_html": "",
            "location": location,
            "locations": locations,
            "salary_min": salary_min_int,
            "salary_max": salary_max_int,
            "salary_currency": currency,
            "salary_raw": salary_raw,
            "employment_type": employment_type,
            "remote_type": remote_type,
            "application_url": raw.get("redirect_url") or "",
            "departments": departments,
            "categories": raw.get("category") or {},
            "application_fields": [],
            "content_hash": content_hash,
            "posted_at": posted_at,
            "updated_at_external": posted_at,
            "raw_payload": raw,
        }


adzuna_client = AdzunaClient()
