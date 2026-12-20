"""Profile and CV upload endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.agents.profile_agent import profile_agent
from app.config import get_settings
from app.core.deps import CurrentUser
from app.core.exceptions import CareerOSError, to_http_exception
from app.models.autopilot import AutopilotSettings
from app.models.enums import AutopilotStatus
from app.models.profile import CandidateProfile
from app.services.rematch import queue_rematch, reset_stale_matches
from app.schemas.profile import CVUploadResponse, ProfileResponse, ProfileUpdateRequest

router = APIRouter()


def _to_response(profile: CandidateProfile) -> ProfileResponse:
    return ProfileResponse(
        id=str(profile.id),
        user_id=profile.user_id,
        personal=profile.personal,
        professional_summary=profile.professional_summary,
        skills=profile.skills,
        employment_history=profile.employment_history,
        education=profile.education,
        certifications=profile.certifications,
        projects=profile.projects,
        languages=profile.languages,
        verified_answers=profile.verified_answers,
        original_cv_filename=profile.original_cv_filename,
        profile_reviewed=profile.profile_reviewed,
        extraction_confidence=profile.extraction_confidence,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


@router.post("/upload-cv", response_model=CVUploadResponse)
async def upload_cv(user: CurrentUser, file: UploadFile = File(...)):
    settings = get_settings()
    filename = file.filename or "cv.pdf"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": f"Allowed types: {settings.allowed_cv_extensions}", "code": "validation_error"},
        )

    data = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"message": f"File exceeds {settings.max_upload_size_mb}MB", "code": "validation_error"},
        )

    try:
        profile, notes = await profile_agent.process_cv_upload(
            user_id=str(user.id),
            data=data,
            filename=filename,
            content_type=file.content_type or "application/octet-stream",
        )
    except CareerOSError as exc:
        raise to_http_exception(exc) from exc

    await _refresh_matches(str(user.id))

    return CVUploadResponse(
        message="CV uploaded and profile extracted. Please review for accuracy.",
        profile=_to_response(profile),
        extraction_notes=notes,
    )


@router.get("", response_model=ProfileResponse)
async def get_profile(user: CurrentUser):
    profile = await CandidateProfile.find_one(CandidateProfile.user_id == str(user.id))
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Profile not found. Upload a CV first.", "code": "not_found"},
        )
    return _to_response(profile)


@router.patch("", response_model=ProfileResponse)
async def update_profile(user: CurrentUser, body: ProfileUpdateRequest):
    profile = await CandidateProfile.find_one(CandidateProfile.user_id == str(user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail={"message": "Profile not found", "code": "not_found"})

    updates = body.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(profile, key, value)
    profile.updated_at = datetime.now(timezone.utc)
    await profile.save()
    await _refresh_matches(str(user.id))
    return _to_response(profile)


async def _refresh_matches(user_id: str) -> None:
    """Drop matches scored against the previous CV and re-match in the background."""
    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == user_id)
    running = (
        settings is not None
        and settings.status == AutopilotStatus.RUNNING
        and not settings.emergency_stop
    )
    await reset_stale_matches(user_id)
    queue_rematch(user_id, run_pipeline=running)
