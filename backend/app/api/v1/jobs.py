"""Job discovery and match endpoints."""

from fastapi import APIRouter, HTTPException, Query

from app.agents.application_agent import application_agent
from app.agents.cv_optimisation_agent import cv_optimisation_agent
from app.agents.job_hunter_agent import job_hunter_agent
from app.core.deps import CurrentUser
from app.core.exceptions import CareerOSError, to_http_exception
from app.models.application import Application
from app.models.enums import ApplicationStatus
from app.models.job import Job, JobMatch
from app.models.profile import CandidateProfile
from app.schemas.application import ApplicationResponse
from app.services.rematch import (
    is_rematching,
    load_current_version,
    queue_rematch,
    reset_stale_matches,
)
from app.schemas.job import (
    JobListResponse,
    JobMatchResponse,
    JobResponse,
    MatchListResponse,
)

router = APIRouter()


def _job_response(job: Job) -> JobResponse:
    return JobResponse(
        id=str(job.id),
        provider=job.provider,
        employer_name=job.employer_name,
        external_job_id=job.external_job_id,
        title=job.title,
        description=job.description,
        location=job.location,
        locations=job.locations,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_raw=job.salary_raw,
        employment_type=job.employment_type,
        remote_type=job.remote_type,
        application_url=job.application_url,
        departments=job.departments,
        is_expired=job.is_expired,
        sponsorship=job.sponsorship or "unknown",
        posted_at=job.posted_at,
        discovered_at=job.discovered_at,
    )


@router.get("", response_model=JobListResponse)
async def list_jobs(
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    provider: str | None = None,
    sponsorship: str | None = Query(None, pattern="^(offered|not_offered|unknown)$"),
):
    skip = (page - 1) * page_size
    query: dict = {"is_expired": False}
    if provider:
        query["provider"] = provider
    if sponsorship:
        query["sponsorship"] = sponsorship
    if q:
        # Text search fallback
        jobs = (
            await Job.find({"$text": {"$search": q}, **query})
            .skip(skip)
            .limit(page_size)
            .to_list()
        )
        total = await Job.find({"$text": {"$search": q}, **query}).count()
    else:
        jobs = (
            await Job.find(query)
            .sort(-Job.discovered_at)
            .skip(skip)
            .limit(page_size)
            .to_list()
        )
        total = await Job.find(query).count()

    return JobListResponse(
        items=[_job_response(j) for j in jobs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/matches", response_model=MatchListResponse)
async def list_matches(
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    recommendation: str | None = None,
):
    skip = (page - 1) * page_size
    user_id = str(user.id)
    filters = [
        JobMatch.user_id == user_id,
        JobMatch.user_rejected == False,  # noqa: E712
    ]
    version = await load_current_version(user_id)
    if await reset_stale_matches(user_id) > 0:
        queue_rematch(user_id)
    if version is not None:
        # Hide matches scored against a previous CV or preferences
        filters.append({"profile_version": {"$gte": version}})
    if recommendation:
        filters.append(JobMatch.recommendation == recommendation)

    matches = (
        await JobMatch.find(*filters)
        .sort(-JobMatch.match_score)
        .skip(skip)
        .limit(page_size)
        .to_list()
    )
    total = await JobMatch.find(*filters).count()

    items = []
    for m in matches:
        job = await Job.get(m.job_id)
        items.append(
            JobMatchResponse(
                id=str(m.id),
                user_id=m.user_id,
                job_id=m.job_id,
                job=_job_response(job) if job else None,
                match_score=m.match_score,
                breakdown=m.breakdown,
                eligibility=m.eligibility,
                missing_requirements=m.missing_requirements,
                strengths=m.strengths,
                explanation=m.explanation,
                recommendation=m.recommendation,
                user_rejected=m.user_rejected,
                created_at=m.created_at,
            )
        )

    return MatchListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        rematching=is_rematching(user_id),
    )


@router.post("/matches/{match_id}/prepare", response_model=ApplicationResponse)
async def prepare_match_application(match_id: str, user: CurrentUser):
    """Generate tailored docs and prepare an application from a match."""
    match = await JobMatch.get(match_id)
    if match is None or match.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Match not found", "code": "not_found"})
    if match.user_rejected:
        raise HTTPException(
            status_code=400,
            detail={"message": "Match was rejected", "code": "validation_error"},
        )

    profile = await CandidateProfile.find_one(CandidateProfile.user_id == str(user.id))
    job = await Job.get(match.job_id)
    if profile is None:
        raise HTTPException(
            status_code=400,
            detail={"message": "Upload your CV before preparing applications", "code": "validation_error"},
        )
    if job is None or job.is_expired:
        raise HTTPException(
            status_code=400,
            detail={"message": "Job is missing or expired", "code": "validation_error"},
        )

    existing = await Application.find_one(
        Application.user_id == str(user.id),
        Application.job_id == match.job_id,
    )
    from app.api.v1.applications import _app_response

    if existing and existing.status not in (
        ApplicationStatus.DISCOVERED,
        ApplicationStatus.MATCHED,
    ):
        return _app_response(existing)

    try:
        await application_agent.enrich_job_application_fields(job)
        docs = await cv_optimisation_agent.generate_documents(
            user_id=str(user.id), profile=profile, job=job
        )
        app = await application_agent.prepare_application(
            user_id=str(user.id),
            job=job,
            profile=profile,
            match_id=str(match.id),
            cv_doc=docs["cv"],
            cover_doc=docs["cover_letter"],
            cover_letter_text=docs.get("cover_letter_text", ""),
        )
    except CareerOSError as exc:
        raise to_http_exception(exc) from exc

    return _app_response(app)


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, user: CurrentUser):
    job = await Job.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail={"message": "Job not found", "code": "not_found"})
    return _job_response(job)


@router.post("/discover/adzuna")
async def discover_adzuna_jobs(
    user: CurrentUser,
    q: str | None = None,
    where: str = "",
    country: str | None = None,
    max_pages: int = Query(2, ge=1, le=5),
):
    try:
        result = await job_hunter_agent.discover_adzuna(
            queries=[q] if q else None,
            where=where,
            country=country,
            max_pages=max_pages,
        )
        return result
    except RuntimeError as exc:
        raise HTTPException(
            status_code=400,
            detail={"message": str(exc), "code": "adzuna_not_configured"},
        ) from exc


@router.post("/{job_id}/reject")
async def reject_job(job_id: str, user: CurrentUser):
    match = await JobMatch.find_one(
        JobMatch.user_id == str(user.id),
        JobMatch.job_id == job_id,
    )
    if match is None:
        # Create a rejected match stub
        job = await Job.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail={"message": "Job not found", "code": "not_found"})
        from app.models.enums import MatchRecommendation

        match = JobMatch(
            user_id=str(user.id),
            job_id=job_id,
            recommendation=MatchRecommendation.REJECT,
            user_rejected=True,
            explanation="Rejected by user",
        )
        await match.insert()
    else:
        match.user_rejected = True
        await match.save()
    return {"message": "Job rejected", "job_id": job_id}
