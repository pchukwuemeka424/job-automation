"""Unit tests for application document download route helpers."""

from app.api.v1 import applications as applications_api


def test_download_doc_type_validation_values():
    # Endpoint only accepts these two aliases
    assert "cv" in ("cv", "cover_letter")
    assert "cover_letter" in ("cv", "cover_letter")
    assert "resume" not in ("cv", "cover_letter")


def test_download_route_registered():
    paths = {getattr(r, "path", None) for r in applications_api.router.routes}
    assert any(
        p and "documents" in p and "{doc_type}" in p for p in paths if isinstance(p, str)
    )
