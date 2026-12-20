"""CV Optimisation Agent: tailored CVs and cover letters."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.agents.prompts import COVER_LETTER_SYSTEM, CV_TAILORING_SYSTEM, PROMPT_VERSION
from app.models.document import Document
from app.models.enums import DocumentType
from app.models.job import Job
from app.models.profile import CandidateProfile
from app.services.document_generator import (
    generate_cover_letter_docx,
    generate_cover_letter_pdf,
    generate_cv_docx,
    generate_cv_pdf,
)
from app.services.openrouter import openrouter_service
from app.services.storage import storage_service

logger = logging.getLogger(__name__)


class TailoredCVContent(BaseModel):
    professional_summary: str = ""
    highlighted_skills: list[str] = Field(default_factory=list)
    employment_history: list[dict] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class CoverLetterContent(BaseModel):
    cover_letter: str


def _norm(value: object) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _merge_employment_history(
    verified: list[dict], tailored: list[dict]
) -> list[dict]:
    """Preserve every verified role and its factual fields; only apply tailored text."""
    if not verified:
        return []

    tailored_dicts = [t for t in (tailored or []) if isinstance(t, dict)]
    used: set[int] = set()

    def _find_match(entry: dict) -> dict | None:
        v_company = _norm(entry.get("company"))
        v_title = _norm(entry.get("title"))

        # 1. Exact normalised (company, title) match
        for idx, t in enumerate(tailored_dicts):
            if idx in used:
                continue
            if _norm(t.get("company")) == v_company and _norm(t.get("title")) == v_title:
                used.add(idx)
                return t

        # 2. Fallback: unambiguous match on company or title
        for idx, t in enumerate(tailored_dicts):
            if idx in used:
                continue
            t_company = _norm(t.get("company"))
            t_title = _norm(t.get("title"))
            if (v_company and t_company == v_company) or (v_title and t_title == v_title):
                used.add(idx)
                return t

        return None

    merged: list[dict] = []
    for entry in verified:
        base = dict(entry)
        match = _find_match(base)
        if match:
            tailored_desc = str(match.get("description") or "").strip()
            if tailored_desc:
                base["description"] = tailored_desc
            raw_ach = match.get("achievements")
            if isinstance(raw_ach, list):
                cleaned = [str(a).strip() for a in raw_ach if str(a).strip()]
                if cleaned:
                    base["achievements"] = cleaned
        merged.append(base)
    return merged


class CVOptimisationAgent:
    async def generate_documents(
        self,
        *,
        user_id: str,
        profile: CandidateProfile,
        job: Job,
    ) -> dict[str, Document]:
        profile_data = {
            "personal": profile.personal.model_dump(),
            "professional_summary": profile.professional_summary,
            "skills": profile.skills,
            "employment_history": [e.model_dump() for e in profile.employment_history],
            "education": [e.model_dump() for e in profile.education],
            "certifications": [c.model_dump() for c in profile.certifications],
            "projects": [p.model_dump() for p in profile.projects],
        }

        tailored = await openrouter_service.complete_structured(
            user_id=user_id,
            task_type="cv_writing",
            system_prompt=CV_TAILORING_SYSTEM,
            user_prompt=(
                f"Verified candidate profile (DO NOT invent beyond this):\n{profile_data}\n\n"
                f"Target role: {job.title} at {job.employer_name}\n"
                f"Job description:\n{job.description[:6000]}\n\n"
                "Return a tailored summary, highlighted skills from the profile, "
                "and employment_history. You MUST include EVERY single role from "
                "employment_history (including current jobs and roles from other "
                "industries) — NEVER omit, merge, or remove any job, and NEVER "
                "change job titles, company names, or dates. Only rephrase or "
                "reorder descriptions and achievement bullets for relevance."
            ),
            response_model=TailoredCVContent,
            prompt_version=PROMPT_VERSION,
        )

        verified_history = [e.model_dump() for e in profile.employment_history]
        # Merge tailored content with verified facts — never drop any verified role or education
        cv_content = {
            "personal": profile.personal.model_dump(),
            "professional_summary": tailored.professional_summary or profile.professional_summary,
            "skills": tailored.highlighted_skills or profile.skills,
            "employment_history": _merge_employment_history(
                verified_history, tailored.employment_history
            ),
            "education": [e.model_dump() for e in profile.education],
            "certifications": [c.model_dump() for c in profile.certifications],
        }

        cover = await openrouter_service.complete_structured(
            user_id=user_id,
            task_type="cover_letter",
            system_prompt=COVER_LETTER_SYSTEM,
            user_prompt=(
                f"Candidate: {profile.personal.full_name}\n"
                f"Summary: {cv_content['professional_summary']}\n"
                f"Key skills: {', '.join(cv_content['skills'][:15])}\n"
                f"Target: {job.title} at {job.employer_name}\n"
                f"Job description excerpt:\n{job.description[:4000]}\n"
            ),
            response_model=CoverLetterContent,
            prompt_version=PROMPT_VERSION,
        )

        # Version numbers
        existing_cvs = await Document.find(
            Document.user_id == user_id,
            Document.job_id == str(job.id),
            Document.document_type == DocumentType.TAILORED_CV,
        ).to_list()
        version = max((d.version for d in existing_cvs), default=0) + 1

        pdf_bytes = generate_cv_pdf(cv_content)
        docx_bytes = generate_cv_docx(cv_content)
        cl_pdf = generate_cover_letter_pdf(
            cover.cover_letter, profile.personal.full_name
        )
        cl_docx = generate_cover_letter_docx(
            cover.cover_letter, profile.personal.full_name
        )

        cv_key, cv_checksum, cv_size = storage_service.upload(
            data=pdf_bytes,
            user_id=user_id,
            category="tailored_cv",
            filename=f"cv_{job.external_job_id}_v{version}.pdf",
            content_type="application/pdf",
        )
        # Also store DOCX
        storage_service.upload(
            data=docx_bytes,
            user_id=user_id,
            category="tailored_cv",
            filename=f"cv_{job.external_job_id}_v{version}.docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

        cl_key, cl_checksum, cl_size = storage_service.upload(
            data=cl_pdf,
            user_id=user_id,
            category="cover_letter",
            filename=f"cover_{job.external_job_id}_v{version}.pdf",
            content_type="application/pdf",
        )
        storage_service.upload(
            data=cl_docx,
            user_id=user_id,
            category="cover_letter",
            filename=f"cover_{job.external_job_id}_v{version}.docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

        cv_doc = Document(
            user_id=user_id,
            job_id=str(job.id),
            document_type=DocumentType.TAILORED_CV,
            filename=f"cv_{job.external_job_id}_v{version}.pdf",
            content_type="application/pdf",
            r2_storage_key=cv_key,
            version=version,
            file_size_bytes=cv_size,
            checksum=cv_checksum,
            generation_notes="; ".join(tailored.notes),
        )
        await cv_doc.insert()

        cl_doc = Document(
            user_id=user_id,
            job_id=str(job.id),
            document_type=DocumentType.COVER_LETTER,
            filename=f"cover_{job.external_job_id}_v{version}.pdf",
            content_type="application/pdf",
            r2_storage_key=cl_key,
            version=version,
            file_size_bytes=cl_size,
            checksum=cl_checksum,
        )
        await cl_doc.insert()

        return {"cv": cv_doc, "cover_letter": cl_doc, "cover_letter_text": cover.cover_letter}


cv_optimisation_agent = CVOptimisationAgent()
