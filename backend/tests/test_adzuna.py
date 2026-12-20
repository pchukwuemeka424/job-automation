"""Tests for Adzuna result normalisation (no network)."""

from app.integrations.adzuna import adzuna_client
from app.models.enums import JobProvider

RAW = {
    "id": "4711",
    "title": "Cyber Security Analyst",
    "description": "Hybrid role monitoring SIEM alerts.",
    "company": {"display_name": "Acme Security"},
    "location": {"display_name": "Leeds, West Yorkshire", "area": ["UK", "Yorkshire", "Leeds"]},
    "salary_min": 40000.0,
    "salary_max": 50000.0,
    "contract_time": "full_time",
    "contract_type": "permanent",
    "category": {"label": "IT Jobs", "tag": "it-jobs"},
    "created": "2026-12-17T09:30:00Z",
    "redirect_url": "https://www.adzuna.co.uk/jobs/land/ad/4711",
}


def test_normalise_maps_core_fields():
    job = adzuna_client.normalise_job(RAW, country="gb")
    assert job["provider"] == JobProvider.ADZUNA
    assert job["board_identifier"] == "adzuna:gb"
    assert job["external_job_id"] == "4711"
    assert job["employer_name"] == "Acme Security"
    assert job["location"] == "Leeds, West Yorkshire"
    assert job["salary_currency"] == "GBP"
    assert job["salary_raw"] == "GBP 40,000 - 50,000"
    assert job["employment_type"] == "full time, permanent"
    assert job["remote_type"] == "hybrid"
    assert job["application_url"].startswith("https://www.adzuna.co.uk/")
    assert job["posted_at"].year == 2026


def test_normalise_single_salary_and_missing_fields():
    raw = {**RAW, "salary_max": 40000.0, "company": {}, "description": ""}
    job = adzuna_client.normalise_job(raw, country="gb")
    assert job["salary_raw"] == "GBP 40,000"
    assert job["employer_name"] == "Unknown Employer"
