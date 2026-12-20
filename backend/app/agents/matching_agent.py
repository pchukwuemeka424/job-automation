"""Job Matching Agent: eligibility + preference scoring."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.agents.prompts import JOB_MATCHING_SYSTEM, PROMPT_VERSION
from app.models.enums import MatchRecommendation, RemotePreference
from app.models.job import EligibilityAssessment, Job, JobMatch, MatchBreakdown
from app.models.preferences import JobPreferences
from app.models.profile import CandidateProfile
from app.services.openrouter import openrouter_service
from app.services.rematch import current_version

logger = logging.getLogger(__name__)

# Warnings that are informational only and must not downgrade an APPLY recommendation
SOFT_WARNING_PREFIXES = (
    "Salary not disclosed",
    "Right-to-work not verified",
)

_EMPLOYMENT_ALIASES = {
    "full-time": "full-time",
    "fulltime": "full-time",
    "full": "full-time",
    "permanent": "full-time",
    "part-time": "part-time",
    "parttime": "part-time",
    "part": "part-time",
    "contract": "contract",
    "contractor": "contract",
    "temporary": "contract",
    "temp": "contract",
    "freelance": "contract",
    "fixed-term": "contract",
    "internship": "internship",
    "intern": "internship",
}


def normalise_employment_type(value: str) -> str:
    """Map provider employment strings to full-time / part-time / contract / internship."""
    v = re.sub(r"[\s_]+", "-", (value or "").strip().lower())
    if not v:
        return ""
    if v in _EMPLOYMENT_ALIASES:
        return _EMPLOYMENT_ALIASES[v]
    for alias, canonical in _EMPLOYMENT_ALIASES.items():
        if alias in v:
            return canonical
    return ""

# Configurable scoring weights
WEIGHTS = {
    "skills": 0.30,
    "experience": 0.25,
    "qualifications": 0.15,
    "location": 0.15,
    "salary": 0.10,
    "industry": 0.05,
}


class LLMMatchResult(BaseModel):
    skills_alignment: float = Field(ge=0.0, le=1.0)
    qualification_alignment: float = Field(ge=0.0, le=1.0)
    experience_alignment: float = Field(ge=0.0, le=1.0)
    industry_relevance: float = Field(ge=0.0, le=1.0)
    missing_requirements: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    explanation: str = ""
    recommendation: MatchRecommendation = MatchRecommendation.REVIEW


_COUNTRY_ALIASES: dict[str, tuple[str, ...]] = {
    "united kingdom": ("united kingdom", "uk", "u.k.", "gb", "great britain", "england", "scotland", "wales", "northern ireland", "london", "manchester", "birmingham", "edinburgh", "bristol", "leeds", "glasgow"),
    "uk": ("united kingdom", "uk", "u.k.", "gb", "great britain", "england", "scotland", "wales", "northern ireland", "london", "manchester", "birmingham", "edinburgh", "bristol", "leeds", "glasgow"),
    "united states": ("united states", "us", "u.s.", "usa", "u.s.a.", "new york", "san francisco", "seattle", "austin", "boston", "chicago", "los angeles"),
    "usa": ("united states", "us", "u.s.", "usa", "u.s.a."),
    "us": ("united states", "us", "u.s.", "usa", "u.s.a."),
    "united arab emirates": ("united arab emirates", "uae", "dubai", "abu dhabi"),
    "uae": ("united arab emirates", "uae", "dubai", "abu dhabi"),
    "canada": ("canada", "toronto", "vancouver", "montreal", "ottawa", "calgary"),
    "germany": ("germany", "deutschland", "berlin", "munich", "frankfurt", "hamburg"),
    "netherlands": ("netherlands", "holland", "amsterdam", "rotterdam", "utrecht"),
    "ireland": ("ireland", "dublin", "cork", "galway"),
    "australia": ("australia", "sydney", "melbourne", "brisbane", "perth"),
    "france": ("france", "paris", "lyon", "marseille"),
    "spain": ("spain", "madrid", "barcelona", "valencia"),
    "switzerland": ("switzerland", "zurich", "geneva", "basel"),
    "singapore": ("singapore",),
    "india": ("india", "bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "pune"),
}


def _matches_country(job_locs: str, countries: list[str]) -> bool:
    """Check if job location text matches any preferred country or its common aliases."""
    text = job_locs.lower()
    for country in countries:
        c = country.strip().lower()
        if not c:
            continue
        if c in ("any", "worldwide", "global", "remote"):
            return True
        aliases = _COUNTRY_ALIASES.get(c, (c,))
        for alias in aliases:
            if len(alias) <= 3:
                if re.search(rf"\b{re.escape(alias)}\b", text):
                    return True
            elif alias in text:
                return True
    return False


class JobMatchingAgent:
    def deterministic_filters(
        self,
        job: Job,
        prefs: JobPreferences,
        profile: CandidateProfile,
    ) -> EligibilityAssessment:
        """Mandatory eligibility — no LLM. Never infer right-to-work."""
        warnings: list[str] = []
        blocking: list[str] = []

        # Excluded company
        if any(
            excl.lower() in job.employer_name.lower()
            for excl in prefs.excluded_companies
            if excl
        ):
            blocking.append(f"Employer excluded: {job.employer_name}")

        # Keyword excludes
        combined = f"{job.title} {job.description}".lower()
        for kw in prefs.keywords_exclude:
            if kw and kw.lower() in combined:
                blocking.append(f"Excluded keyword present: {kw}")

        # Sponsorship — only when user has verified preference
        if prefs.requires_sponsorship is True and not prefs.accept_sponsorship_roles:
            if re.search(r"must have (the )?right to work|no sponsorship|cannot sponsor", combined):
                blocking.append("Role does not offer sponsorship; user requires sponsorship")
        if prefs.requires_sponsorship is False:
            # User does not need sponsorship — fine
            pass

        # Right-to-work: only use verified answers — never infer
        rtw = profile.verified_answers.right_to_work
        if rtw.get("countries"):
            # Soft warning if job location country not in verified list and onsite
            pass
        else:
            warnings.append(
                "Right-to-work not verified by user — eligibility cannot be confirmed"
            )

        # Country preference — allow remote roles if user accepts remote work
        preferred_countries = getattr(prefs, "preferred_countries", None) or []
        if preferred_countries:
            job_locs = " ".join([job.location or "", *(getattr(job, "locations", None) or [])]).strip()
            remote_ok = job.remote_type == "remote" and (
                RemotePreference.REMOTE in prefs.remote_preferences
                or RemotePreference.ANY in prefs.remote_preferences
            )
            if job_locs and not _matches_country(job_locs, preferred_countries) and not remote_ok:
                if prefs.willing_to_relocate:
                    warnings.append(
                        f"Job location ({job.location}) is outside preferred countries"
                    )
                else:
                    blocking.append(
                        f"Job location ({job.location}) is outside preferred countries"
                    )

        # Location preference (soft unless exclusive)
        if prefs.preferred_locations and RemotePreference.ANY not in prefs.remote_preferences:
            if job.remote_type != "remote":
                loc_ok = any(
                    pref.lower() in (job.location or "").lower()
                    for pref in prefs.preferred_locations
                )
                if not loc_ok and RemotePreference.REMOTE in prefs.remote_preferences:
                    if job.remote_type not in ("remote", "hybrid"):
                        warnings.append("Location may not match preferences")

        # Excluded locations — a fully remote role is fine if the user accepts remote work
        if prefs.excluded_locations:
            job_locs = " ".join([job.location or "", *(job.locations or [])]).lower()
            remote_ok = job.remote_type == "remote" and (
                RemotePreference.REMOTE in prefs.remote_preferences
                or RemotePreference.ANY in prefs.remote_preferences
            )
            for excl in prefs.excluded_locations:
                if excl and excl.lower() in job_locs and not remote_ok:
                    blocking.append(f"Location excluded: {excl}")
                    break

        # Employment type — only enforced when the job states a recognisable type
        if prefs.employment_types and job.employment_type:
            job_type = normalise_employment_type(job.employment_type)
            wanted = {
                normalise_employment_type(t) for t in prefs.employment_types
            } - {""}
            if job_type and wanted and job_type not in wanted:
                blocking.append(
                    f"Employment type '{job.employment_type}' not in preferences"
                )

        # Salary floor (soft if unknown)
        if prefs.min_salary and job.salary_max and job.salary_max < prefs.min_salary:
            blocking.append(
                f"Salary max ({job.salary_max}) below minimum ({prefs.min_salary})"
            )
        elif prefs.min_salary and not job.salary_min and not job.salary_max:
            warnings.append("Salary not disclosed — cannot verify minimum")

        return EligibilityAssessment(
            meets_mandatory=len(blocking) == 0,
            warnings=warnings,
            blocking_issues=blocking,
            right_to_work_checked=bool(rtw),
            sponsorship_checked=prefs.requires_sponsorship is not None,
        )

    def location_score(self, job: Job, prefs: JobPreferences) -> float:
        preferred_countries = getattr(prefs, "preferred_countries", None) or []
        job_locs = " ".join([job.location or "", *(getattr(job, "locations", None) or [])]).strip()
        if RemotePreference.ANY in prefs.remote_preferences:
            if preferred_countries and job_locs and not _matches_country(job_locs, preferred_countries):
                return 0.5 if job.remote_type == "remote" else 0.2
            return 1.0
        if job.remote_type == "remote" and RemotePreference.REMOTE in prefs.remote_preferences:
            return 1.0
        if job.remote_type == "hybrid" and RemotePreference.HYBRID in prefs.remote_preferences:
            if preferred_countries and job_locs and not _matches_country(job_locs, preferred_countries):
                return 0.3
            return 0.9
        if prefs.preferred_locations:
            if any(p.lower() in (job.location or "").lower() for p in prefs.preferred_locations):
                return 1.0
            if preferred_countries and job_locs and _matches_country(job_locs, preferred_countries):
                return 0.85
            return 0.2
        if preferred_countries:
            if job_locs and _matches_country(job_locs, preferred_countries):
                return 1.0
            return 0.2
        return 0.5

    def salary_score(self, job: Job, prefs: JobPreferences) -> float:
        if not prefs.min_salary:
            return 1.0
        if job.salary_min and job.salary_min >= prefs.min_salary:
            return 1.0
        if job.salary_max and job.salary_max >= prefs.min_salary:
            return 0.7
        if not job.salary_min and not job.salary_max:
            return 0.5
        return 0.1

    def title_relevance(self, job: Job, prefs: JobPreferences) -> float:
        if not prefs.job_titles:
            return 0.5
        title_lower = job.title.lower()
        for t in prefs.job_titles:
            if t.lower() in title_lower:
                return 1.0
        # Partial token overlap
        job_tokens = set(re.findall(r"[a-z0-9]+", title_lower))
        best = 0.0
        for t in prefs.job_titles:
            pref_tokens = set(re.findall(r"[a-z0-9]+", t.lower()))
            if not pref_tokens:
                continue
            overlap = len(job_tokens & pref_tokens) / len(pref_tokens)
            best = max(best, overlap)
        return best

    def keyword_hit(self, job: Job, prefs: JobPreferences) -> bool:
        if not prefs.keywords_include:
            return False
        text = f"{job.title} {job.description}".lower()
        return any(k and k.lower() in text for k in prefs.keywords_include)

    def passes_role_prefilter(self, job: Job, prefs: JobPreferences) -> bool:
        """Cheap pre-LLM filter: selected roles (token overlap) or included keywords."""
        if not prefs.job_titles and not prefs.keywords_include:
            return True
        if prefs.job_titles and self.title_relevance(job, prefs) >= 0.4:
            return True
        return self.keyword_hit(job, prefs)

    async def match_job(
        self,
        *,
        user_id: str,
        job: Job,
        profile: CandidateProfile,
        prefs: JobPreferences,
    ) -> JobMatch:
        eligibility = self.deterministic_filters(job, prefs, profile)
        version = current_version(profile, prefs)

        if not eligibility.meets_mandatory:
            match = await self._upsert_match(
                user_id=user_id,
                job=job,
                profile_version=version,
                match_score=0.0,
                breakdown=MatchBreakdown(),
                eligibility=eligibility,
                missing_requirements=eligibility.blocking_issues,
                strengths=[],
                explanation="Rejected by mandatory eligibility checks.",
                recommendation=MatchRecommendation.REJECT,
            )
            return match

        loc_score = self.location_score(job, prefs)
        sal_score = self.salary_score(job, prefs)
        title_score = self.title_relevance(job, prefs)
        if self.keyword_hit(job, prefs):
            title_score = max(title_score, 0.7)

        # LLM for skills/experience/qualifications
        profile_summary = {
            "summary": profile.professional_summary,
            "skills": profile.skills,
            "employment": [e.model_dump() for e in profile.employment_history[:8]],
            "education": [e.model_dump() for e in profile.education],
            "certifications": [c.model_dump() for c in profile.certifications],
        }
        llm_result = await openrouter_service.complete_structured(
            user_id=user_id,
            task_type="matching",
            system_prompt=JOB_MATCHING_SYSTEM,
            user_prompt=(
                f"Candidate profile:\n{profile_summary}\n\n"
                f"Candidate preferences:\n"
                f"- Target roles: {', '.join(prefs.job_titles) or 'not specified'}\n"
                f"- Preferred countries: {', '.join(getattr(prefs, 'preferred_countries', None) or []) or 'any'}\n"
                f"- Preferred locations: {', '.join(prefs.preferred_locations) or 'any'}\n"
                f"- Willing to relocate: {'Yes' if prefs.willing_to_relocate else 'No'}\n"
                f"- Employment types: {', '.join(prefs.employment_types) or 'any'}\n"
                f"- Minimum salary: {f'{prefs.salary_currency} {prefs.min_salary}' if prefs.min_salary else 'not set'}\n"
                f"- Required/boost keywords: {', '.join(prefs.keywords_include) or 'none'}\n"
                f"- Excluded keywords: {', '.join(prefs.keywords_exclude) or 'none'}\n"
                f"- Requires visa sponsorship: {prefs.requires_sponsorship}\n\n"
                f"Job title: {job.title}\n"
                f"Employer: {job.employer_name}\n"
                f"Location: {job.location}\n"
                f"Employment type: {job.employment_type or 'unspecified'}\n"
                f"Description:\n{job.description[:8000]}\n"
            ),
            response_model=LLMMatchResult,
            prompt_version=PROMPT_VERSION,
        )

        overall = (
            WEIGHTS["skills"] * llm_result.skills_alignment
            + WEIGHTS["experience"] * llm_result.experience_alignment
            + WEIGHTS["qualifications"] * llm_result.qualification_alignment
            + WEIGHTS["location"] * loc_score
            + WEIGHTS["salary"] * sal_score
            + WEIGHTS["industry"] * llm_result.industry_relevance
        )
        # Blend title relevance into overall
        overall = 0.85 * overall + 0.15 * title_score

        recommendation = llm_result.recommendation
        if overall < prefs.min_match_score:
            recommendation = MatchRecommendation.REJECT
        elif recommendation == MatchRecommendation.APPLY and any(
            not w.startswith(SOFT_WARNING_PREFIXES) for w in eligibility.warnings
        ):
            recommendation = MatchRecommendation.REVIEW

        breakdown = MatchBreakdown(
            skills_alignment=llm_result.skills_alignment,
            qualification_alignment=llm_result.qualification_alignment,
            experience_alignment=llm_result.experience_alignment,
            location_alignment=loc_score,
            salary_alignment=sal_score,
            industry_relevance=llm_result.industry_relevance,
            overall_score=round(overall, 4),
        )

        return await self._upsert_match(
            user_id=user_id,
            job=job,
            profile_version=version,
            match_score=round(overall, 4),
            breakdown=breakdown,
            eligibility=eligibility,
            missing_requirements=llm_result.missing_requirements,
            strengths=llm_result.strengths,
            explanation=llm_result.explanation,
            recommendation=recommendation,
        )

    async def _upsert_match(self, **kwargs) -> JobMatch:
        user_id = kwargs["user_id"]
        job = kwargs["job"]
        existing = await JobMatch.find_one(
            JobMatch.user_id == user_id,
            JobMatch.job_id == str(job.id),
        )
        now = datetime.now(timezone.utc)
        if existing:
            if existing.user_rejected:
                return existing
            existing.match_score = kwargs["match_score"]
            existing.breakdown = kwargs["breakdown"]
            existing.eligibility = kwargs["eligibility"]
            existing.missing_requirements = kwargs["missing_requirements"]
            existing.strengths = kwargs["strengths"]
            existing.explanation = kwargs["explanation"]
            existing.recommendation = kwargs["recommendation"]
            existing.profile_version = kwargs.get("profile_version")
            existing.updated_at = now
            await existing.save()
            return existing

        match = JobMatch(
            user_id=user_id,
            job_id=str(job.id),
            match_score=kwargs["match_score"],
            breakdown=kwargs["breakdown"],
            eligibility=kwargs["eligibility"],
            missing_requirements=kwargs["missing_requirements"],
            strengths=kwargs["strengths"],
            explanation=kwargs["explanation"],
            recommendation=kwargs["recommendation"],
            profile_version=kwargs.get("profile_version"),
            created_at=now,
            updated_at=now,
        )
        await match.insert()
        return match


matching_agent = JobMatchingAgent()
