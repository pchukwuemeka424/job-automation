"""Visa-sponsorship signal read from job adverts."""

import pytest

from app.services.sponsorship import NOT_OFFERED, OFFERED, UNKNOWN, classify_sponsorship


@pytest.mark.parametrize(
    "text",
    [
        "Visa sponsorship is available for the right candidate.",
        "We can sponsor a Skilled Worker visa for this role.",
        "Sponsorship will be considered for suitable applicants.",
        "We are happy to provide visa sponsorship.",
        "Certified sponsor: sponsorship offered to eligible candidates",
    ],
)
def test_offered_wording(text):
    assert classify_sponsorship(text) == OFFERED


@pytest.mark.parametrize(
    "text",
    [
        "No sponsorship is available for this position.",
        "We do not offer visa sponsorship.",
        "Candidates must have the right to work without sponsorship.",
        "We are unable to sponsor visas for this role.",
        "Sponsorship is not available.",
        "We won't sponsor work permits.",
    ],
)
def test_not_offered_wording(text):
    assert classify_sponsorship(text) == NOT_OFFERED


def test_negative_wins_over_positive():
    text = "Visa sponsorship is available for some roles. No sponsorship for this vacancy."
    assert classify_sponsorship(text) == NOT_OFFERED


def test_no_mention_is_unknown_not_offered():
    assert classify_sponsorship("Care assistant needed in Leeds. Full time, weekends.") == UNKNOWN
    assert classify_sponsorship("") == UNKNOWN
    assert classify_sponsorship(None) == UNKNOWN


def test_word_sponsor_without_a_signal_stays_unknown():
    assert classify_sponsorship("Our sponsor programme supports local charities.") == UNKNOWN
