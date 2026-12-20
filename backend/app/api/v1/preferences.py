"""Job preferences endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.deps import CurrentUser
from app.models.autopilot import AutopilotSettings
from app.models.enums import AutopilotStatus
from app.models.preferences import JobPreferences
from app.models.profile import CandidateProfile
from app.services.rematch import queue_rematch, reset_stale_matches
from app.schemas.preferences import PreferencesResponse, PreferencesUpdateRequest

router = APIRouter()

SKILL_ROLE_MAP: list[tuple[tuple[str, ...], list[str]]] = [
    (
        ("python", "fastapi", "django", "flask", "node", "express", "go", "golang", "java", "spring", "c#", ".net", "ruby", "rails", "php", "rust"),
        ["Backend Engineer", "Software Engineer", "API Developer"],
    ),
    (
        ("react", "next.js", "nextjs", "vue", "angular", "typescript", "javascript", "tailwind", "css", "html"),
        ["Frontend Engineer", "Full Stack Engineer", "Web Developer"],
    ),
    (
        ("python", "fastapi", "django"),
        ["Python Developer"],
    ),
    (
        ("aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ci/cd", "jenkins", "github actions", "linux"),
        ["DevOps Engineer", "Cloud Engineer", "Platform Engineer", "Site Reliability Engineer"],
    ),
    (
        ("pytorch", "tensorflow", "llm", "langchain", "openai", "machine learning", "deep learning", "nlp", "rag", "ai"),
        ["AI Engineer", "Machine Learning Engineer", "Applied AI Engineer"],
    ),
    (
        ("sql", "postgresql", "spark", "airflow", "dbt", "snowflake", "bigquery", "etl", "kafka", "pandas"),
        ["Data Engineer", "Analytics Engineer", "Data Analyst"],
    ),
    (
        ("react native", "flutter", "swift", "ios", "kotlin", "android"),
        ["Mobile Engineer", "iOS Developer", "Android Developer"],
    ),
    (
        ("playwright", "cypress", "selenium", "qa", "testing", "automation"),
        ["QA Engineer", "SDET", "Test Automation Engineer"],
    ),
    (
        ("product", "roadmap", "agile", "scrum", "stakeholder"),
        ["Product Manager", "Technical Product Manager"],
    ),
    (
        ("figma", "ui/ux", "ux", "design system", "wireframe"),
        ["Product Designer", "UX Designer", "UI/UX Designer"],
    ),
    (
        ("security", "pentest", "soc", "iam", "cybersecurity", "owasp"),
        ["Security Engineer", "Application Security Engineer"],
    ),
]


def _suggest_roles_from_profile(profile: CandidateProfile | None) -> list[str]:
    if profile is None:
        return []
    seen: dict[str, str] = {}

    def add(role: str) -> None:
        clean = " ".join(role.strip().split())
        if not clean:
            return
        key = clean.lower()
        if key not in seen:
            seen[key] = clean

    # 1. Roles from employment history
    for entry in profile.employment_history or []:
        if entry.title:
            add(entry.title)

    # 2. Roles derived from skills & summary
    corpus = " ".join(
        [
            " ".join(profile.skills or []),
            profile.professional_summary or "",
            " ".join(e.title for e in (profile.employment_history or []) if e.title),
        ]
    ).lower()

    for keywords, roles in SKILL_ROLE_MAP:
        if any(kw in corpus for kw in keywords):
            for r in roles:
                add(r)

    # Fallback broad roles if CV exists but had sparse skills
    if not seen and (profile.original_cv_key or profile.professional_summary or profile.skills):
        for r in ("Software Engineer", "Full Stack Engineer", "Backend Engineer", "Frontend Engineer"):
            add(r)

    return list(seen.values())[:20]


def _to_response(prefs: JobPreferences) -> PreferencesResponse:
    return PreferencesResponse(
        id=str(prefs.id),
        user_id=prefs.user_id,
        job_titles=prefs.job_titles,
        preferred_countries=prefs.preferred_countries,
        preferred_locations=prefs.preferred_locations,
        excluded_locations=prefs.excluded_locations,
        min_salary=prefs.min_salary,
        max_salary=prefs.max_salary,
        salary_currency=prefs.salary_currency,
        employment_types=prefs.employment_types,
        remote_preferences=prefs.remote_preferences,
        willing_to_relocate=prefs.willing_to_relocate,
        requires_sponsorship=prefs.requires_sponsorship,
        accept_sponsorship_roles=prefs.accept_sponsorship_roles,
        min_match_score=prefs.min_match_score,
        excluded_companies=prefs.excluded_companies,
        keywords_include=prefs.keywords_include,
        keywords_exclude=prefs.keywords_exclude,
        created_at=prefs.created_at,
        updated_at=prefs.updated_at,
    )


@router.get("", response_model=PreferencesResponse)
async def get_preferences(user: CurrentUser):
    prefs = await JobPreferences.find_one(JobPreferences.user_id == str(user.id))
    if prefs is None:
        prefs = JobPreferences(user_id=str(user.id))
        await prefs.insert()
    return _to_response(prefs)


@router.put("", response_model=PreferencesResponse)
async def update_preferences(user: CurrentUser, body: PreferencesUpdateRequest):
    prefs = await JobPreferences.find_one(JobPreferences.user_id == str(user.id))
    if prefs is None:
        prefs = JobPreferences(user_id=str(user.id))
        await prefs.insert()

    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(prefs, key, value)
    prefs.updated_at = datetime.now(timezone.utc)
    await prefs.save()

    await _sync_autopilot(str(user.id), prefs)
    return _to_response(prefs)


async def _sync_autopilot(user_id: str, prefs: JobPreferences) -> None:
    """Apply saved preferences to Autopilot: threshold sync, stale-match reset, re-match."""
    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == user_id)
    if settings is not None and prefs.min_match_score is not None:
        settings.min_match_score = prefs.min_match_score
        settings.updated_at = datetime.now(timezone.utc)
        await settings.save()

    running = (
        settings is not None
        and settings.status == AutopilotStatus.RUNNING
        and not settings.emergency_stop
    )
    await reset_stale_matches(user_id)
    queue_rematch(user_id, run_pipeline=running)


@router.get("/suggested-roles")
async def get_suggested_roles(user: CurrentUser):
    profile = await CandidateProfile.find_one(CandidateProfile.user_id == str(user.id))
    prefs = await JobPreferences.find_one(JobPreferences.user_id == str(user.id))

    suggested = _suggest_roles_from_profile(profile)
    # Include any already-selected titles so they stay visible as selectable chips
    existing_lower = {r.lower() for r in suggested}
    for title in (prefs.job_titles if prefs else []):
        if title and title.lower() not in existing_lower:
            suggested.append(title)
            existing_lower.add(title.lower())

    return {
        "suggested_roles": suggested,
        "has_cv": bool(
            profile
            and (profile.original_cv_key or profile.professional_summary or profile.skills)
        ),
    }
