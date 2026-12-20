"""Profile Agent: parse CVs and build structured candidate profiles."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.agents.prompts import PROFILE_EXTRACTION_SYSTEM, PROMPT_VERSION
from app.models.profile import (
    CandidateProfile,
    CertificationEntry,
    EducationEntry,
    EmploymentEntry,
    PersonalInfo,
    ProjectEntry,
)
from app.services.cv_parser import extract_cv_text
from app.services.openrouter import openrouter_service
from app.services.storage import storage_service

logger = logging.getLogger(__name__)


class ExtractedProfile(BaseModel):
    personal: PersonalInfo = Field(default_factory=PersonalInfo)
    professional_summary: str = ""
    skills: list[str] = Field(default_factory=list)
    employment_history: list[EmploymentEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    notes: list[str] = Field(default_factory=list)


class ProfileAgent:
    async def process_cv_upload(
        self,
        *,
        user_id: str,
        data: bytes,
        filename: str,
        content_type: str,
    ) -> tuple[CandidateProfile, list[str]]:
        # Preserve original CV
        key, checksum, size = storage_service.upload(
            data=data,
            user_id=user_id,
            category="original_cv",
            filename=filename,
            content_type=content_type,
        )

        # Deterministic text extraction
        text = extract_cv_text(data, filename)

        # Structured LLM extraction
        extracted = await openrouter_service.complete_structured(
            user_id=user_id,
            task_type="extraction",
            system_prompt=PROFILE_EXTRACTION_SYSTEM,
            user_prompt=f"Extract the candidate profile from this CV text:\n\n{text[:50000]}",
            response_model=ExtractedProfile,
            prompt_version=PROMPT_VERSION,
        )

        profile = await CandidateProfile.find_one(CandidateProfile.user_id == user_id)
        if profile is None:
            profile = CandidateProfile(user_id=user_id)

        profile.personal = extracted.personal
        profile.professional_summary = extracted.professional_summary
        profile.skills = extracted.skills
        profile.employment_history = extracted.employment_history
        profile.education = extracted.education
        profile.certifications = extracted.certifications
        profile.projects = extracted.projects
        profile.languages = extracted.languages
        profile.original_cv_key = key
        profile.original_cv_filename = filename
        profile.extraction_confidence = extracted.confidence
        profile.profile_reviewed = False
        profile.updated_at = datetime.now(timezone.utc)

        if profile.id:
            await profile.save()
        else:
            await profile.insert()

        # Store document metadata
        from app.models.document import Document
        from app.models.enums import DocumentType

        await Document(
            user_id=user_id,
            document_type=DocumentType.ORIGINAL_CV,
            filename=filename,
            content_type=content_type,
            r2_storage_key=key,
            version=1,
            file_size_bytes=size,
            checksum=checksum,
        ).insert()

        return profile, extracted.notes


profile_agent = ProfileAgent()
