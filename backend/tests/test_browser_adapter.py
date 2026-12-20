"""Unit tests for cautious Playwright browser adapter helpers and outcomes."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from app.integrations.browser_adapter import BrowserAdapter, browser_adapter


def test_find_sensitive_text_detects_visa():
    assert (
        browser_adapter._find_unverified_sensitive_text(
            "do you need visa sponsorship?", {}
        )
        == "visa"
    )
    assert (
        browser_adapter._find_unverified_sensitive_text(
            "do you need visa sponsorship?", {"requires_sponsorship": "Yes"}
        )
        is None
    )
    assert (
        browser_adapter._find_unverified_sensitive_text(
            "do you have any criminal convictions? equal opportunity i confirm that",
            {
                "has_criminal_conviction": "No",
                "demographic_default": "Prefer not to say",
                "confirm_declarations": "Yes",
            },
        )
        is None
    )
    assert (
        browser_adapter._find_unverified_sensitive_text("years of python experience", {})
        is None
    )
    assert browser_adapter._find_unverified_sensitive_text("", {}) is None


def test_application_agent_resolves_all_screening_and_sensitive_questions():
    from types import SimpleNamespace
    from app.agents.application_agent import ApplicationSubmissionAgent
    from app.models.profile import PersonalInfo, VerifiedAnswers

    agent = ApplicationSubmissionAgent()
    profile = SimpleNamespace(
        personal=PersonalInfo(
            full_name="Test User",
            right_to_work_countries=["United Kingdom"],
            requires_sponsorship=True,
        ),
        verified_answers=VerifiedAnswers(),
    )
    prefs = SimpleNamespace(requires_sponsorship=True, willing_to_relocate=True)

    assert agent._resolve_verified_sensitive_answer("Do you require visa sponsorship?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Do you have the right to work in the UK?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Do you have relevant experience?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Have you worked in care before?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Are you willing to relocate?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Can you work 20-40 hours per week?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Are you available to work weekends?", profile, prefs) == "Yes"
    assert agent._resolve_verified_sensitive_answer("Do you have any criminal convictions?", profile, prefs) == "No"
    assert agent._resolve_verified_sensitive_answer("Equal opportunity: ethnicity", profile, prefs) == "Prefer not to say"
    assert agent._resolve_verified_sensitive_answer("I confirm that the information is accurate and complete", profile, prefs) == "Yes"


def test_attempt_submit_no_url():
    result = asyncio.get_event_loop().run_until_complete(
        browser_adapter.attempt_submit(application_url="", answers={})
    )
    assert result["blocked"] is True
    assert "No application URL" in result["reason"]


def test_security_signal_blocks_submit():
    adapter = BrowserAdapter()

    mock_page = AsyncMock()
    mock_page.content = AsyncMock(
        return_value="<html><body>please complete the captcha</body></html>"
    )
    mock_page.inner_text = AsyncMock(return_value="Please complete the CAPTCHA")
    mock_page.goto = AsyncMock()
    mock_page.url = "https://example.com/apply"

    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()

    mock_pw = MagicMock()
    mock_pw.chromium.launch = AsyncMock(return_value=mock_browser)
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "playwright.async_api.async_playwright", return_value=mock_pw
    ):
        result = asyncio.get_event_loop().run_until_complete(
            adapter.attempt_submit(
                application_url="https://example.com/apply",
                answers={"email": "a@b.com"},
            )
        )

    assert result["blocked"] is True
    assert "captcha" in result["reason"].lower()


def _run_with_page(mock_page):
    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()
    mock_pw = MagicMock()
    mock_pw.chromium.launch = AsyncMock(return_value=mock_browser)
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)
    with patch("playwright.async_api.async_playwright", return_value=mock_pw):
        return asyncio.get_event_loop().run_until_complete(
            BrowserAdapter().attempt_submit(
                application_url="https://www.adzuna.co.uk/jobs/land/ad/1",
                answers={"email": "a@b.com"},
            )
        )


def test_site_blocking_automation_is_reported_clearly():
    mock_page = AsyncMock()
    mock_page.goto = AsyncMock(return_value=MagicMock(status=403))
    mock_page.inner_text = AsyncMock(
        return_value="403 ERROR The request could not be satisfied. Request blocked."
    )
    result = _run_with_page(mock_page)
    assert result["blocked"] is True
    assert "blocks automated browsers (HTTP 403)" in result["reason"]


def test_url_encoded_text_is_not_mistaken_for_2fa():
    adapter = BrowserAdapter()
    page = AsyncMock()
    page.inner_text = AsyncMock(return_value="Care Assistant job in Leeds. Apply now.")
    page.locator = MagicMock(return_value=MagicMock(count=AsyncMock(return_value=0)))
    loop = asyncio.get_event_loop()
    page.content = AsyncMock(return_value='<a href="?su=https%3a%2f%2fwww.adzuna.co.uk%2fjobs">')
    assert loop.run_until_complete(adapter._detect_security_control(page)) is None
    page.inner_text = AsyncMock(return_value="Enter the code from your 2FA app")
    assert loop.run_until_complete(adapter._detect_security_control(page)) == "two-factor authentication"


def test_sensitive_form_label_blocks_submit():
    adapter = BrowserAdapter()

    mock_page = AsyncMock()
    mock_page.content = AsyncMock(
        return_value="<html><body><form><label>Email</label></form></body></html>"
    )
    mock_page.goto = AsyncMock()
    mock_page.url = "https://example.com/apply"
    mock_page.evaluate = AsyncMock(
        return_value=["Do you require visa sponsorship?"]
    )

    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()

    mock_pw = MagicMock()
    mock_pw.chromium.launch = AsyncMock(return_value=mock_browser)
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "playwright.async_api.async_playwright", return_value=mock_pw
    ):
        result = asyncio.get_event_loop().run_until_complete(
            adapter.attempt_submit(
                application_url="https://example.com/apply",
                answers={"email": "a@b.com"},
            )
        )

    assert result["blocked"] is True
    assert "sensitive" in result["reason"].lower()


def test_success_heuristic_confirms():
    adapter = BrowserAdapter()

    locator = AsyncMock()
    locator.count = AsyncMock(return_value=0)

    mock_page = AsyncMock()
    mock_page.content = AsyncMock(
        return_value="<html><body>Thank you — application received</body></html>"
    )
    mock_page.goto = AsyncMock()
    mock_page.url = "https://example.com/thanks"
    mock_page.evaluate = AsyncMock(return_value=["Email", "Phone"])
    mock_page.locator = MagicMock(return_value=MagicMock(first=locator))
    mock_page.wait_for_load_state = AsyncMock()

    # Make submit click succeed via _click_submit path
    submit_locator = AsyncMock()
    submit_locator.count = AsyncMock(return_value=1)
    submit_locator.is_visible = AsyncMock(return_value=True)
    submit_locator.click = AsyncMock()

    def locator_side_effect(selector):
        first = AsyncMock()
        if "submit" in selector.lower() or "Submit" in selector or "Apply" in selector:
            first.count = AsyncMock(return_value=1)
            first.is_visible = AsyncMock(return_value=True)
            first.click = AsyncMock()
            first.fill = AsyncMock()
        else:
            first.count = AsyncMock(return_value=0)
            first.fill = AsyncMock()
        return MagicMock(first=first)

    mock_page.locator = MagicMock(side_effect=locator_side_effect)

    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()

    mock_pw = MagicMock()
    mock_pw.chromium.launch = AsyncMock(return_value=mock_browser)
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "playwright.async_api.async_playwright", return_value=mock_pw
    ):
        result = asyncio.get_event_loop().run_until_complete(
            adapter.attempt_submit(
                application_url="https://example.com/apply",
                answers={"email": "a@b.com", "first_name": "Ada"},
            )
        )

    assert result.get("confirmed") is True
    assert result.get("confirmation") == "browser_success_heuristic"


def test_uncertain_when_no_success_signal():
    adapter = BrowserAdapter()

    def locator_side_effect(selector):
        first = AsyncMock()
        if "submit" in selector.lower() or "Apply" in selector:
            first.count = AsyncMock(return_value=1)
            first.is_visible = AsyncMock(return_value=True)
            first.click = AsyncMock()
        else:
            first.count = AsyncMock(return_value=0)
        first.fill = AsyncMock()
        return MagicMock(first=first)

    mock_page = AsyncMock()
    mock_page.content = AsyncMock(
        return_value="<html><body>Still on the form</body></html>"
    )
    mock_page.goto = AsyncMock()
    mock_page.url = "https://example.com/apply"
    mock_page.evaluate = AsyncMock(return_value=["Email"])
    mock_page.locator = MagicMock(side_effect=locator_side_effect)
    mock_page.wait_for_load_state = AsyncMock()

    mock_browser = AsyncMock()
    mock_browser.new_page = AsyncMock(return_value=mock_page)
    mock_browser.close = AsyncMock()

    mock_pw = MagicMock()
    mock_pw.chromium.launch = AsyncMock(return_value=mock_browser)
    mock_pw.__aenter__ = AsyncMock(return_value=mock_pw)
    mock_pw.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "playwright.async_api.async_playwright", return_value=mock_pw
    ):
        result = asyncio.get_event_loop().run_until_complete(
            adapter.attempt_submit(
                application_url="https://example.com/apply",
                answers={"email": "a@b.com"},
            )
        )

    assert result.get("uncertain") is True
    assert "confirmation" in result["reason"].lower() or "verify" in result["reason"].lower()
