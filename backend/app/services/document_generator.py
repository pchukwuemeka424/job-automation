"""Generate ATS-readable PDF and DOCX documents."""

from __future__ import annotations

import io
from typing import Any

from docx import Document as DocxDocument
from docx.shared import Pt, Inches
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def generate_cv_pdf(content: dict[str, Any]) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=0.75 * inch, rightMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CVTitle", parent=styles["Heading1"], fontSize=16, spaceAfter=6)
    heading = ParagraphStyle("CVHeading", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("CVBody", parent=styles["Normal"], fontSize=10, leading=13)

    story = []
    personal = content.get("personal", {})
    name = personal.get("full_name") or content.get("name", "Candidate")
    story.append(Paragraph(_escape(name), title_style))
    contact_parts = [
        personal.get("email", ""),
        personal.get("phone", ""),
        personal.get("location", ""),
    ]
    story.append(Paragraph(_escape(" | ".join(p for p in contact_parts if p)), body))
    story.append(Spacer(1, 8))

    if content.get("professional_summary"):
        story.append(Paragraph("Professional Summary", heading))
        story.append(Paragraph(_escape(content["professional_summary"]), body))

    if content.get("skills"):
        story.append(Paragraph("Skills", heading))
        story.append(Paragraph(_escape(", ".join(content["skills"])), body))

    if content.get("employment_history"):
        story.append(Paragraph("Experience", heading))
        for job in content["employment_history"]:
            header = f"<b>{_escape(job.get('title', ''))}</b> — {_escape(job.get('company', ''))}"
            dates = f"{job.get('start_date', '')} – {job.get('end_date') or ('Present' if job.get('is_current') else '')}"
            story.append(Paragraph(header, body))
            story.append(Paragraph(_escape(dates), body))
            if job.get("description"):
                story.append(Paragraph(_escape(job["description"]), body))
            for ach in job.get("achievements") or []:
                story.append(Paragraph(f"• {_escape(ach)}", body))
            story.append(Spacer(1, 4))

    if content.get("education"):
        story.append(Paragraph("Education", heading))
        for edu in content["education"]:
            line = f"{edu.get('degree', '')} {edu.get('field', '')} — {edu.get('institution', '')}"
            story.append(Paragraph(_escape(line.strip(" —")), body))

    if content.get("certifications"):
        story.append(Paragraph("Certifications", heading))
        for cert in content["certifications"]:
            story.append(Paragraph(_escape(f"{cert.get('name', '')} ({cert.get('issuer', '')})"), body))

    doc.build(story)
    return buffer.getvalue()


def generate_cv_docx(content: dict[str, Any]) -> bytes:
    doc = DocxDocument()
    personal = content.get("personal", {})
    name = personal.get("full_name") or content.get("name", "Candidate")
    doc.add_heading(name, level=0)
    contact = " | ".join(
        p for p in [personal.get("email"), personal.get("phone"), personal.get("location")] if p
    )
    if contact:
        doc.add_paragraph(contact)

    if content.get("professional_summary"):
        doc.add_heading("Professional Summary", level=1)
        doc.add_paragraph(content["professional_summary"])

    if content.get("skills"):
        doc.add_heading("Skills", level=1)
        doc.add_paragraph(", ".join(content["skills"]))

    if content.get("employment_history"):
        doc.add_heading("Experience", level=1)
        for job in content["employment_history"]:
            p = doc.add_paragraph()
            run = p.add_run(f"{job.get('title', '')} — {job.get('company', '')}")
            run.bold = True
            dates = f"{job.get('start_date', '')} – {job.get('end_date') or ('Present' if job.get('is_current') else '')}"
            doc.add_paragraph(dates)
            if job.get("description"):
                doc.add_paragraph(job["description"])
            for ach in job.get("achievements") or []:
                doc.add_paragraph(ach, style="List Bullet")

    if content.get("education"):
        doc.add_heading("Education", level=1)
        for edu in content["education"]:
            doc.add_paragraph(
                f"{edu.get('degree', '')} {edu.get('field', '')} — {edu.get('institution', '')}".strip(" —")
            )

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def generate_cover_letter_pdf(text: str, candidate_name: str = "") -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=inch, rightMargin=inch)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("CLBody", parent=styles["Normal"], fontSize=11, leading=16, spaceAfter=8)
    story = []
    if candidate_name:
        story.append(Paragraph(_escape(candidate_name), body))
        story.append(Spacer(1, 12))
    for para in text.split("\n\n"):
        if para.strip():
            story.append(Paragraph(_escape(para.strip().replace("\n", "<br/>")), body))
    doc.build(story)
    return buffer.getvalue()


def generate_cover_letter_docx(text: str, candidate_name: str = "") -> bytes:
    doc = DocxDocument()
    if candidate_name:
        doc.add_paragraph(candidate_name)
        doc.add_paragraph("")
    for para in text.split("\n\n"):
        if para.strip():
            doc.add_paragraph(para.strip())
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
