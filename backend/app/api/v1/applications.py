"""Application management endpoints."""

from datetime import date, datetime, timezone

from beanie.operators import In
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.agents.application_agent import application_agent
from app.core.deps import CurrentUser
from app.core.exceptions import CareerOSError, to_http_exception
from app.models.application import Application, ApplicationEvent
from app.models.autopilot import AutopilotSettings
from app.models.document import Document
from app.models.enums import ApplicationStatus
from app.models.job import Job
from app.models.profile import CandidateProfile
from app.schemas.application import (
    ApplicationEventResponse,
    ApplicationListResponse,
    ApplicationResponse,
    ApproveRequest,
    MarkSubmittedRequest,
)
from app.services.storage import storage_service

router = APIRouter()


def _app_response(app: Application) -> ApplicationResponse:
    return ApplicationResponse(
        id=str(app.id),
        user_id=app.user_id,
        job_id=app.job_id,
        provider=app.provider,
        employer_name=app.employer_name,
        job_title=app.job_title,
        status=app.status,
        tailored_cv_document_id=app.tailored_cv_document_id,
        cover_letter_document_id=app.cover_letter_document_id,
        application_answers=app.application_answers,
        sensitive_questions_pending=app.sensitive_questions_pending,
        external_application_ref=app.external_application_ref,
        submission_confirmation=app.submission_confirmation,
        application_url=app.application_url,
        requires_external_completion=app.requires_external_completion,
        intervention_reason=app.intervention_reason,
        error_message=app.error_message,
        submitted_at=app.submitted_at,
        approved_at=app.approved_at,
        created_at=app.created_at,
        updated_at=app.updated_at,
    )


@router.get("", response_model=ApplicationListResponse)
async def list_applications(
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    review_queue: bool = False,
):
    skip = (page - 1) * page_size
    filters = [Application.user_id == str(user.id)]
    if status_filter:
        filters.append(Application.status == status_filter)
    if review_queue:
        filters.append(
            In(
                Application.status,
                [
                    ApplicationStatus.READY_FOR_REVIEW,
                    ApplicationStatus.AWAITING_CREDENTIALS,
                    ApplicationStatus.AWAITING_HUMAN_INTERVENTION,
                ],
            )
        )

    apps = (
        await Application.find(*filters)
        .sort(-Application.created_at)
        .skip(skip)
        .limit(page_size)
        .to_list()
    )
    total = await Application.find(*filters).count()
    return ApplicationListResponse(
        items=[_app_response(a) for a in apps],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application(application_id: str, user: CurrentUser):
    app = await Application.get(application_id)
    if app is None or app.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Not found", "code": "not_found"})
    return _app_response(app)


@router.get("/{application_id}/events", response_model=list[ApplicationEventResponse])
async def get_events(application_id: str, user: CurrentUser):
    app = await Application.get(application_id)
    if app is None or app.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Not found", "code": "not_found"})
    events = (
        await ApplicationEvent.find(ApplicationEvent.application_id == application_id)
        .sort(-ApplicationEvent.timestamp)
        .to_list()
    )
    return [
        ApplicationEventResponse(
            id=str(e.id),
            application_id=e.application_id,
            event_type=e.event_type,
            description=e.description,
            timestamp=e.timestamp,
        )
        for e in events
    ]


@router.get("/{application_id}/documents/{doc_type}")
async def download_application_document(
    application_id: str,
    doc_type: str,
    user: CurrentUser,
):
    """Stream tailored CV or cover letter PDF for an owned application."""
    if doc_type not in ("cv", "cover_letter"):
        raise HTTPException(
            status_code=400,
            detail={"message": "doc_type must be cv or cover_letter", "code": "validation_error"},
        )

    app = await Application.get(application_id)
    if app is None or app.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Not found", "code": "not_found"})

    doc_id = (
        app.tailored_cv_document_id
        if doc_type == "cv"
        else app.cover_letter_document_id
    )
    if not doc_id:
        raise HTTPException(
            status_code=404,
            detail={"message": "Document not ready", "code": "not_found"},
        )

    doc = await Document.get(doc_id)
    if doc is None or doc.user_id != str(user.id):
        raise HTTPException(
            status_code=404,
            detail={"message": "Document not found", "code": "not_found"},
        )

    try:
        data = storage_service.download(doc.r2_storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"message": "Document file missing from storage", "code": "not_found"},
        ) from exc

    filename = doc.filename or f"{doc_type}.pdf"
    return Response(
        content=data,
        media_type=doc.content_type or "application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.post("/{application_id}/approve", response_model=ApplicationResponse)
async def approve_application(
    application_id: str, user: CurrentUser, body: ApproveRequest
):
    app = await Application.get(application_id)
    if app is None or app.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Not found", "code": "not_found"})

    if body.answers:
        app.application_answers.update(body.answers)
        # Clear resolved sensitive questions
        resolved = set(body.answers.keys())
        app.sensitive_questions_pending = [
            q for q in app.sensitive_questions_pending if q not in resolved
        ]

    if app.sensitive_questions_pending:
        app.status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
        app.intervention_reason = "Some sensitive questions still unanswered"
    else:
        app.status = ApplicationStatus.READY_FOR_REVIEW
        app.intervention_reason = ""
        app.approved_at = datetime.now(timezone.utc)

    app.updated_at = datetime.now(timezone.utc)
    await app.save()
    await ApplicationEvent(
        application_id=str(app.id),
        user_id=str(user.id),
        event_type="approved",
        description=body.notes or "User approved application",
    ).insert()
    return _app_response(app)


@router.post("/{application_id}/mark-submitted", response_model=ApplicationResponse)
async def mark_submitted(
    application_id: str, user: CurrentUser, body: MarkSubmittedRequest
):
    """Record that you submitted the application yourself on the employer's site."""
    app = await Application.get(application_id)
    if app is None or app.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Not found", "code": "not_found"})
    if app.status == ApplicationStatus.SUBMITTED:
        return _app_response(app)

    now = datetime.now(timezone.utc)
    reference = body.reference.strip()
    app.status = ApplicationStatus.SUBMITTED
    app.submitted_at = now
    app.submission_confirmation = "manual"
    app.external_application_ref = reference or app.external_application_ref
    app.intervention_reason = ""
    app.requires_external_completion = False
    app.error_message = ""
    app.updated_at = now
    await app.save()

    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == str(user.id))
    if settings is not None:
        today = date.today().isoformat()
        if settings.applications_today_date != today:
            settings.applications_today = 0
            settings.applications_today_date = today
        settings.applications_today += 1
        settings.applications_submitted_total += 1
        settings.updated_at = now
        await settings.save()

    details = ["Marked submitted by you"]
    if reference:
        details.append(f"reference {reference}")
    if body.note.strip():
        details.append(body.note.strip())
    await ApplicationEvent(
        application_id=str(app.id),
        user_id=str(user.id),
        event_type="submitted",
        description=", ".join(details),
        metadata={"manual": True, "reference": reference},
    ).insert()
    return _app_response(app)


@router.post("/{application_id}/submit", response_model=ApplicationResponse)
async def submit_application(application_id: str, user: CurrentUser):
    app = await Application.get(application_id)
    if app is None or app.user_id != str(user.id):
        raise HTTPException(status_code=404, detail={"message": "Not found", "code": "not_found"})

    profile = await CandidateProfile.find_one(CandidateProfile.user_id == str(user.id))
    job = await Job.get(app.job_id)
    if profile is None or job is None:
        raise HTTPException(
            status_code=400,
            detail={"message": "Profile or job missing", "code": "validation_error"},
        )

    try:
        app = await application_agent.submit(application=app, profile=profile, job=job)
    except CareerOSError as exc:
        raise to_http_exception(exc) from exc

    return _app_response(app)
