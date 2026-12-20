"""Playwright browser adapter for permitted compatible portals.

Never bypasses CAPTCHA, identity verification, or security controls.
Never submits when visa/EEO/sensitive questions are visible on the page.
"""

from __future__ import annotations

import logging
import re
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Matched against visible page text only: raw HTML contains URL-encoded strings
# such as "%2fadzuna" that falsely look like "2fa".
SECURITY_TEXT_PATTERNS: list[tuple[str, str]] = [
    (r"\bcaptcha\b", "captcha"),
    (r"verify (that )?you are (a )?human", "human verification"),
    (r"are you a robot", "human verification"),
    (r"identity verification", "identity verification"),
    (r"two-factor", "two-factor authentication"),
    (r"\b2fa\b", "two-factor authentication"),
]

SECURITY_WIDGET_SELECTOR = (
    "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], "
    "iframe[src*='challenges.cloudflare.com'], .g-recaptcha, .h-captcha, "
    "#challenge-form, #cf-challenge-running"
)

ACCESS_BLOCKED_PATTERNS = [
    r"request blocked",
    r"the request could not be satisfied",
    r"access denied",
    r"you have been blocked",
]

BLOCKED_HTTP_STATUSES = {401, 403, 429}

SENSITIVE_KEYWORDS = [
    "right to work",
    "visa",
    "sponsor",
    "sponsorship",
    "criminal",
    "conviction",
    "disability",
    "ethnicity",
    "race",
    "gender",
    "sexual orientation",
    "veteran",
    "equal opportunity",
    "eeo",
    "legally binding",
    "certify that",
    "i confirm that",
    "accurate and complete",
]

SUCCESS_SIGNALS = [
    "thank you",
    "application received",
    "application submitted",
    "successfully submitted",
    "we have received your application",
    "your application has been submitted",
    "application complete",
]

SUBMIT_BUTTON_SELECTORS = [
    "button[type='submit']",
    "input[type='submit']",
    "button:has-text('Submit application')",
    "button:has-text('Submit Application')",
    "button:has-text('Submit')",
    "button:has-text('Apply')",
    "a:has-text('Submit application')",
]


class BrowserAdapter:
    async def attempt_submit(
        self,
        *,
        application_url: str,
        answers: dict[str, Any],
        resume_bytes: bytes | None = None,
        resume_filename: str = "resume.pdf",
        cover_letter_bytes: bytes | None = None,
        cover_letter_filename: str = "cover_letter.pdf",
    ) -> dict[str, Any]:
        if not application_url:
            return {"blocked": True, "reason": "No application URL"}

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return {"blocked": True, "reason": "Playwright not installed"}

        temp_paths: list[Path] = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                page = await browser.new_page()
                response = await page.goto(
                    application_url, wait_until="domcontentloaded", timeout=60000
                )

                status = getattr(response, "status", None)
                visible = await self._visible_text(page)
                if (isinstance(status, int) and status in BLOCKED_HTTP_STATUSES) or any(
                    re.search(p, visible) for p in ACCESS_BLOCKED_PATTERNS
                ):
                    code = f" (HTTP {status})" if isinstance(status, int) else ""
                    return {
                        "blocked": True,
                        "reason": (
                            f"The job site blocks automated browsers{code}. "
                            "Open the job link and apply yourself."
                        ),
                    }

                signal = await self._detect_security_control(page, visible)
                if signal:
                    return {
                        "blocked": True,
                        "reason": (
                            f"Security control detected ({signal}) — "
                            "human intervention required"
                        ),
                    }

                # Only scan form labels / legends — full-page HTML often has EEO footers
                form_text = await self._collect_form_question_text(page)
                sensitive_hit = self._find_unverified_sensitive_text(form_text, answers)
                if sensitive_hit:
                    return {
                        "blocked": True,
                        "reason": (
                            f"Sensitive question detected on page ({sensitive_hit}) — "
                            "human review required"
                        ),
                    }

                # Fill verified screening & sensitive select, radio, checkbox, and text controls
                await self._fill_screening_and_sensitive_controls(page, answers)

                # Fill common contact fields
                field_map = {
                    "input[name='email'], input[type='email']": answers.get("email"),
                    "input[name='phone'], input[type='tel']": answers.get("phone"),
                    "input[name='name'], input[name='full_name']": answers.get("name")
                    or f"{answers.get('first_name', '')} {answers.get('last_name', '')}".strip(),
                    "input[name='first_name'], input[name='firstName']": answers.get(
                        "first_name"
                    ),
                    "input[name='last_name'], input[name='lastName']": answers.get(
                        "last_name"
                    ),
                    "input[name='location'], input[name='city']": answers.get("location"),
                    "textarea[name='cover_letter'], textarea[name='coverLetter']": answers.get(
                        "cover_letter_text"
                    ),
                    "textarea[name='comments'], textarea[name='message']": answers.get(
                        "cover_letter_text"
                    ),
                }
                for selector, value in field_map.items():
                    if not value:
                        continue
                    try:
                        el = page.locator(selector).first
                        if await el.count() > 0:
                            await el.fill(str(value))
                    except Exception:
                        continue

                # Upload resume / cover letter when file inputs exist
                if resume_bytes:
                    resume_path = self._write_temp_file(
                        resume_bytes, resume_filename, temp_paths
                    )
                    await self._upload_first_file(page, resume_path)

                if cover_letter_bytes:
                    cover_path = self._write_temp_file(
                        cover_letter_bytes, cover_letter_filename, temp_paths
                    )
                    # Prefer a cover-letter-named input; otherwise skip second upload
                    cover_input = page.locator(
                        "input[type='file'][name*='cover' i], "
                        "input[type='file'][id*='cover' i]"
                    ).first
                    try:
                        if await cover_input.count() > 0:
                            await cover_input.set_input_files(str(cover_path))
                    except Exception:
                        pass

                # Click a clear primary submit control
                clicked = await self._click_submit(page)
                if not clicked:
                    return {
                        "blocked": True,
                        "reason": (
                            "Form fields filled where possible, but no clear submit "
                            "control was found. Manual review required."
                        ),
                        "partial_fill": True,
                    }

                # Wait briefly for navigation / success UI
                try:
                    await page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass

                final_url = (page.url or "").lower()
                final_content = (await page.content()).lower()
                combined = f"{final_url}\n{final_content}"

                signal = await self._detect_security_control(page)
                if signal:
                    return {
                        "blocked": True,
                        "reason": (
                            f"Security control appeared after submit ({signal})"
                        ),
                    }

                if any(sig in combined for sig in SUCCESS_SIGNALS):
                    return {
                        "confirmed": True,
                        "confirmation": "browser_success_heuristic",
                        "url": page.url,
                    }

                return {
                    "uncertain": True,
                    "reason": (
                        "Submit clicked but employer confirmation was not detected. "
                        "Verify status before retrying."
                    ),
                    "url": page.url,
                }
            finally:
                await browser.close()
                for path in temp_paths:
                    try:
                        path.unlink(missing_ok=True)
                    except Exception:
                        pass

    async def _visible_text(self, page: Any) -> str:
        try:
            text = await page.inner_text("body")
        except Exception:
            return ""
        return text.lower() if isinstance(text, str) else ""

    async def _detect_security_control(self, page: Any, visible: str | None = None) -> str | None:
        text = visible if visible is not None else await self._visible_text(page)
        for pattern, label in SECURITY_TEXT_PATTERNS:
            if re.search(pattern, text):
                return label
        try:
            if await page.locator(SECURITY_WIDGET_SELECTOR).count() > 0:
                return "captcha widget"
        except Exception:
            pass
        return None

    async def _collect_form_question_text(self, page: Any) -> str:
        """Gather label/legend/aria text near form controls (not full page chrome)."""
        try:
            texts: list[str] = await page.evaluate(
                """() => {
                  const nodes = [
                    ...document.querySelectorAll('form label, form legend, form [aria-label]'),
                    ...document.querySelectorAll('label, legend'),
                  ];
                  return nodes.map((n) => {
                    const aria = n.getAttribute('aria-label') || '';
                    return `${n.innerText || ''} ${aria}`;
                  });
                }"""
            )
            return " ".join(t for t in texts if t).lower()
        except Exception:
            return ""

    def _find_unverified_sensitive_text(
        self, content: str, answers: dict[str, Any]
    ) -> str | None:
        if not content:
            return None
        has_sponsorship = bool(answers.get("requires_sponsorship"))
        has_rtw = bool(answers.get("right_to_work"))
        has_criminal = bool(answers.get("has_criminal_conviction"))
        has_demographic = bool(answers.get("demographic_default"))
        has_declarations = bool(answers.get("confirm_declarations"))
        for kw in SENSITIVE_KEYWORDS:
            if kw not in content:
                continue
            if kw in ("visa", "sponsor", "sponsorship") and has_sponsorship:
                continue
            if kw == "right to work" and has_rtw:
                continue
            if kw in ("criminal", "conviction") and has_criminal:
                continue
            if (
                kw
                in (
                    "disability",
                    "ethnicity",
                    "race",
                    "gender",
                    "sexual orientation",
                    "veteran",
                    "equal opportunity",
                    "eeo",
                )
                and has_demographic
            ):
                continue
            if (
                kw
                in (
                    "legally binding",
                    "certify that",
                    "i confirm that",
                    "accurate and complete",
                )
                and has_declarations
            ):
                continue
            return kw
        return None

    async def _fill_screening_and_sensitive_controls(
        self, page: Any, answers: dict[str, Any]
    ) -> None:
        """Fill select, radio, checkbox, and text/number controls for verified answers."""
        targets: list[tuple[list[str], str, str]] = []
        if answers.get("requires_sponsorship"):
            targets.append(
                (
                    ["sponsor", "sponsorship", "visa"],
                    str(answers["requires_sponsorship"]),
                    "",
                )
            )
        if answers.get("right_to_work"):
            targets.append(
                (
                    ["right to work", "work authorization", "authorized to work", "eligible to work"],
                    str(answers["right_to_work"]),
                    "",
                )
            )
        if answers.get("has_criminal_conviction"):
            targets.append(
                (
                    ["criminal", "conviction", "convictions", "felony", "offence", "offense"],
                    str(answers["has_criminal_conviction"]),
                    "",
                )
            )
        if answers.get("willing_to_relocate"):
            targets.append(
                (
                    ["relocat", "willing to move", "commute"],
                    str(answers["willing_to_relocate"]),
                    "",
                )
            )
        if answers.get("worked_in_care"):
            targets.append(
                (
                    ["work in care", "worked in care", "care experience", "care sector", "healthcare", "support worker"],
                    str(answers["worked_in_care"]),
                    "",
                )
            )
        if answers.get("has_relevant_experience"):
            targets.append(
                (
                    ["experience", "worked before", "previous role"],
                    str(answers["has_relevant_experience"]),
                    "2",
                )
            )
        if answers.get("available_20_to_40_hours"):
            targets.append(
                (
                    ["20-40", "20 to 40", "hours per week", "weekly hours", "hours a week", "full-time", "full time", "work hours"],
                    str(answers["available_20_to_40_hours"]),
                    "35",
                )
            )
        if answers.get("available_weekends"):
            targets.append(
                (
                    ["weekend", "weekends", "saturday", "sunday", "shift", "shifts", "nights", "flexible hours"],
                    str(answers["available_weekends"]),
                    "",
                )
            )
        if answers.get("demographic_default"):
            targets.append(
                (
                    ["disability", "ethnicity", "race", "gender", "sexual orientation", "veteran", "equal opportunity", "eeo"],
                    str(answers["demographic_default"]),
                    "",
                )
            )
        if answers.get("confirm_declarations"):
            targets.append(
                (
                    ["legally binding", "certify that", "i confirm that", "accurate and complete", "declaration", "agree to"],
                    str(answers["confirm_declarations"]),
                    "",
                )
            )
        if not targets:
            return

        for keywords, desired, numeric_fallback in targets:
            desired_l = desired.strip().lower()
            try:
                await page.evaluate(
                    """({ keywords, desired, numericFallback }) => {
                      const matchesKw = (txt) => keywords.some((k) => (txt || '').toLowerCase().includes(k));
                      const labelFor = (el) => {
                        const aria = el.getAttribute('aria-label') || '';
                        const placeholder = el.getAttribute('placeholder') || '';
                        const lbl = (el.labels && el.labels[0]?.innerText) || '';
                        const parentLbl = el.closest('label')?.innerText || '';
                        const fieldset = el.closest('fieldset')?.querySelector('legend')?.innerText || '';
                        return `${lbl} ${parentLbl} ${fieldset} ${aria} ${placeholder} ${el.name || ''} ${el.id || ''}`;
                      };

                      // 1. <select> controls
                      for (const sel of document.querySelectorAll('select')) {
                        if (!matchesKw(labelFor(sel))) continue;
                        for (const opt of sel.options) {
                          const txt = (opt.text || '').trim().toLowerCase();
                          if (txt.startsWith(desired) || txt === desired) {
                            sel.value = opt.value;
                            sel.dispatchEvent(new Event('change', { bubbles: true }));
                            break;
                          }
                        }
                      }

                      // 2. Radio button groups
                      for (const fieldset of document.querySelectorAll('fieldset, div')) {
                        const heading = fieldset.querySelector('legend, label, p, span')?.innerText || '';
                        if (!matchesKw(heading)) continue;
                        const radios = fieldset.querySelectorAll("input[type='radio']");
                        if (!radios.length) continue;
                        for (const radio of radios) {
                          const rLabel = (radio.labels && radio.labels[0]?.innerText) || radio.closest('label')?.innerText || radio.value || '';
                          const rl = rLabel.trim().toLowerCase();
                          if (rl.startsWith(desired) || rl === desired) {
                            radio.click();
                            break;
                          }
                        }
                      }

                      // 3. Checkboxes (check when desired is 'yes')
                      if (desired === 'yes') {
                        for (const cb of document.querySelectorAll("input[type='checkbox']")) {
                          if (!matchesKw(labelFor(cb))) continue;
                          if (!cb.checked) cb.click();
                        }
                      }

                      // 4. Text / number inputs & textareas that are still empty
                      for (const inp of document.querySelectorAll("input[type='text'], input[type='number'], textarea")) {
                        if (inp.value && inp.value.trim()) continue;
                        if (!matchesKw(labelFor(inp))) continue;
                        const val = inp.type === 'number' && numericFallback ? numericFallback : desired.charAt(0).toUpperCase() + desired.slice(1);
                        inp.value = val;
                        inp.dispatchEvent(new Event('input', { bubbles: true }));
                        inp.dispatchEvent(new Event('change', { bubbles: true }));
                      }
                    }""",
                    {
                        "keywords": keywords,
                        "desired": desired_l,
                        "numericFallback": numeric_fallback,
                    },
                )
            except Exception:
                continue

    def _write_temp_file(
        self, data: bytes, filename: str, tracked: list[Path]
    ) -> Path:
        suffix = Path(filename).suffix or ".pdf"
        fd, name = tempfile.mkstemp(suffix=suffix)
        path = Path(name)
        with open(fd, "wb") as f:
            f.write(data)
        tracked.append(path)
        return path

    async def _upload_first_file(self, page: Any, path: Path) -> None:
        try:
            file_input = page.locator("input[type='file']").first
            if await file_input.count() > 0:
                await file_input.set_input_files(str(path))
        except Exception as exc:
            logger.debug("Resume upload skipped: %s", exc)

    async def _click_submit(self, page: Any) -> bool:
        for selector in SUBMIT_BUTTON_SELECTORS:
            try:
                el = page.locator(selector).first
                if await el.count() == 0:
                    continue
                if not await el.is_visible():
                    continue
                await el.click(timeout=5000)
                return True
            except Exception:
                continue
        return False


browser_adapter = BrowserAdapter()
