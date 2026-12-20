"""Tests for CV tailoring employment history preservation."""

from app.agents.cv_optimisation_agent import _merge_employment_history


VERIFIED = [
    {
        "title": "Care Assistant",
        "company": "Sunrise Care Ltd",
        "location": "Leeds",
        "start_date": "2024-01",
        "end_date": "",
        "is_current": True,
        "description": "Delivering person-centred care and maintaining compliance logs.",
        "achievements": ["Maintained 100% medication audit accuracy."],
    },
    {
        "title": "IT Support Technician",
        "company": "NorthTech Solutions",
        "location": "Manchester",
        "start_date": "2022-03",
        "end_date": "2023-12",
        "is_current": False,
        "description": "First-line IT support and endpoint security.",
        "achievements": ["Resolved 95% of tickets within SLA."],
    },
    {
        "title": "Retail Supervisor",
        "company": "HighStreet Co",
        "location": "Leeds",
        "start_date": "2020-01",
        "end_date": "2022-02",
        "is_current": False,
        "description": "Managed store operations and staff rotas.",
        "achievements": ["Trained 8 new team members."],
    },
]


def test_preserves_all_roles_when_llm_drops_current_and_other_jobs():
    # LLM only returned the IT role, dropping both the current job and the retail role
    tailored = [
        {
            "title": "IT Support Technician",
            "company": "NorthTech Solutions",
            "description": "Tailored security-focused endpoint support.",
            "achievements": ["Triaged security alerts and resolved 95% of tickets within SLA."],
        }
    ]
    merged = _merge_employment_history(VERIFIED, tailored)
    assert len(merged) == 3
    assert [r["company"] for r in merged] == [
        "Sunrise Care Ltd",
        "NorthTech Solutions",
        "HighStreet Co",
    ]
    # Current job preserved intact
    assert merged[0]["is_current"] is True
    assert merged[0]["description"] == VERIFIED[0]["description"]
    assert merged[0]["achievements"] == VERIFIED[0]["achievements"]
    # Matched IT role received tailored description and achievements
    assert merged[1]["description"] == "Tailored security-focused endpoint support."
    assert merged[1]["achievements"] == [
        "Triaged security alerts and resolved 95% of tickets within SLA."
    ]
    # Retail role preserved intact
    assert merged[2]["description"] == VERIFIED[2]["description"]


def test_preserves_verified_facts_and_discards_hallucinated_roles():
    tailored = [
        {
            "title": "Senior Cyber Lead",  # LLM tried to inflate title
            "company": "Sunrise Care Ltd",
            "start_date": "2021-01",  # LLM tried to alter date
            "is_current": False,  # LLM tried to flip is_current
            "description": "Applied data privacy and incident reporting protocols.",
            "achievements": [],  # Empty achievements should keep verified achievements
        },
        {
            "title": "SOC Analyst",
            "company": "Fabricated Corp",
            "description": "Hallucinated role.",
            "achievements": ["Invented bullet."],
        },
    ]
    merged = _merge_employment_history(VERIFIED, tailored)
    assert len(merged) == 3
    assert all(r["company"] != "Fabricated Corp" for r in merged)
    # Verified facts untouched
    assert merged[0]["title"] == "Care Assistant"
    assert merged[0]["start_date"] == "2024-01"
    assert merged[0]["is_current"] is True
    # Tailored description applied, empty achievements fell back to verified
    assert merged[0]["description"] == "Applied data privacy and incident reporting protocols."
    assert merged[0]["achievements"] == VERIFIED[0]["achievements"]
