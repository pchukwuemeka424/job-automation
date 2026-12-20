from app.services.openrouter import OpenRouterService


def test_estimate_cost():
    svc = OpenRouterService()
    cost = svc.estimate_cost("openai/gpt-4o-mini", 1_000_000, 1_000_000)
    assert abs(cost - (0.15 + 0.60)) < 0.001


def test_select_model():
    svc = OpenRouterService()
    assert svc.select_model("matching") == svc.settings.openrouter_matching_model
    assert svc.select_model("cover_letter") == svc.settings.openrouter_writing_model
