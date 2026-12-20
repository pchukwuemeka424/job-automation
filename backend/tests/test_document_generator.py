from app.services.document_generator import (
    generate_cover_letter_pdf,
    generate_cv_docx,
    generate_cv_pdf,
)


def test_generate_cv_pdf_and_docx():
    content = {
        "personal": {
            "full_name": "Ada Lovelace",
            "email": "ada@example.com",
            "phone": "+44 7000",
            "location": "London",
        },
        "professional_summary": "Mathematician and computing pioneer.",
        "skills": ["Mathematics", "Algorithms"],
        "employment_history": [
            {
                "title": "Analyst",
                "company": "Analytical Engine Co",
                "start_date": "1842",
                "end_date": "1843",
                "description": "Wrote notes on the engine.",
                "achievements": ["First algorithm"],
            }
        ],
        "education": [{"degree": "Private tuition", "field": "", "institution": "Home"}],
        "certifications": [],
    }
    pdf = generate_cv_pdf(content)
    docx = generate_cv_docx(content)
    assert pdf[:4] == b"%PDF"
    assert len(docx) > 100


def test_cover_letter_pdf():
    data = generate_cover_letter_pdf("Dear Hiring Manager,\n\nI am interested.", "Ada")
    assert data[:4] == b"%PDF"
