from types import SimpleNamespace

from app.agents.matching_agent import matching_agent
from app.models.enums import RemotePreference
from app.models.preferences import JobPreferences
from app.models.profile import CandidateProfile, PersonalInfo, VerifiedAnswers


def _job(**kwargs):
    defaults = {
        "provider": "adzuna",
        "employer_name": "Acme",
        "board_identifier": "adzuna:gb",
        "external_job_id": "1",
        "title": "Engineer",
        "description": "Python FastAPI role",
        "location": "London",
        "content_hash": "abc",
        "salary_min": None,
        "salary_max": None,
        "remote_type": "onsite",
        "employment_type": None,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _prefs(**kwargs):
    """Build preferences without Beanie init."""
    base = {
        "user_id": "u1",
        "excluded_companies": [],
        "keywords_exclude": [],
        "keywords_include": [],
        "min_salary": None,
        "requires_sponsorship": None,
        "accept_sponsorship_roles": False,
        "preferred_locations": [],
        "remote_preferences": [RemotePreference.ANY],
        "job_titles": [],
    }
    base.update(kwargs)
    return JobPreferences.model_construct(**base)


def _profile(**kwargs):
    return CandidateProfile.model_construct(
        user_id="u1",
        personal=PersonalInfo(),
        verified_answers=VerifiedAnswers(),
        **kwargs,
    )


def test_excluded_company_blocks():
    job = _job(employer_name="BadCorp Ltd")
    prefs = _prefs(excluded_companies=["BadCorp"])
    profile = _profile()
    result = matching_agent.deterministic_filters(job, prefs, profile)
    assert not result.meets_mandatory
    assert any("excluded" in b.lower() for b in result.blocking_issues)


def test_salary_below_minimum_blocks():
    job = _job(salary_max=40000)
    prefs = _prefs(min_salary=80000)
    profile = _profile()
    result = matching_agent.deterministic_filters(job, prefs, profile)
    assert not result.meets_mandatory


def test_right_to_work_warning_without_verification():
    job = _job()
    prefs = _prefs(remote_preferences=[RemotePreference.ANY])
    profile = _profile()
    result = matching_agent.deterministic_filters(job, prefs, profile)
    assert result.meets_mandatory
    assert any("right-to-work" in w.lower() for w in result.warnings)


def test_preferred_country_allows_matching_city_alias():
    job = _job(location="London, UK", remote_type="onsite")
    prefs = _prefs(preferred_countries=["United Kingdom"])
    profile = _profile()
    result = matching_agent.deterministic_filters(job, prefs, profile)
    assert result.meets_mandatory
    assert matching_agent.location_score(job, prefs) == 1.0


def test_preferred_country_blocks_non_matching_onsite_role():
    job = _job(location="Berlin, Germany", remote_type="onsite")
    prefs = _prefs(preferred_countries=["United Kingdom"], willing_to_relocate=False)
    profile = _profile()
    result = matching_agent.deterministic_filters(job, prefs, profile)
    assert not result.meets_mandatory
    assert any("preferred countries" in b.lower() for b in result.blocking_issues)


def test_preferred_country_warns_when_willing_to_relocate():
    job = _job(location="Berlin, Germany", remote_type="onsite")
    prefs = _prefs(preferred_countries=["United Kingdom"], willing_to_relocate=True)
    profile = _profile()
    result = matching_agent.deterministic_filters(job, prefs, profile)
    assert result.meets_mandatory
    assert any("preferred countries" in w.lower() for w in result.warnings)
