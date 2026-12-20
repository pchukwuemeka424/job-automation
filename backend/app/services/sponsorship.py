"""Read visa-sponsorship signals from a job advert.

Adzuna has no sponsorship field, so this reads the advert text. Only explicit
wording counts. Anything unclear is "unknown", never "offered".
"""

from __future__ import annotations

import re

OFFERED = "offered"
NOT_OFFERED = "not_offered"
UNKNOWN = "unknown"
SPONSORSHIP_VALUES = (OFFERED, NOT_OFFERED, UNKNOWN)

# Checked first: a negative statement always wins over a positive one.
_NOT_OFFERED_PATTERNS = [
    re.compile(r"\bno (visa |work )?sponsor(ship|ing)?\b"),
    re.compile(r"\bwithout (visa |any )?sponsor"),
    re.compile(
        r"\b(unable|not able|cannot|can not|can't|won't|will not|do not|don't|does not|"
        r"doesn't|not in a position|not currently|not offer|not provide|not sponsor)\b"
        r"[^.]{0,30}\bsponsor"
    ),
    re.compile(
        r"\bsponsor(ship|ing)?\b[^.]{0,25}\bnot (be )?(available|offered|provided|possible|considered)\b"
    ),
]

_OFFERED_PATTERNS = [
    re.compile(
        r"\bsponsor(ship|ing)?\b[^.]{0,25}\b(available|offered|provided|considered|supported|"
        r"welcome|on offer|possible)\b"
    ),
    re.compile(
        r"\b(we|the company|the employer|we're|we are)\b[^.]{0,20}"
        r"\b(can|will|do|are able to|are happy to|offer|provide)\b[^.]{0,20}\bsponsor"
    ),
]


def classify_sponsorship(text: str | None) -> str:
    """Return offered, not_offered or unknown for an advert's text."""
    normalised = " ".join((text or "").lower().split())
    if not normalised or "sponsor" not in normalised:
        return UNKNOWN
    if any(p.search(normalised) for p in _NOT_OFFERED_PATTERNS):
        return NOT_OFFERED
    if any(p.search(normalised) for p in _OFFERED_PATTERNS):
        return OFFERED
    return UNKNOWN
