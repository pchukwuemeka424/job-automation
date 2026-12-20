from app.agents.application_agent import application_agent


def test_sensitive_question_detection():
    assert application_agent.is_sensitive_question("Do you require visa sponsorship?")
    assert application_agent.is_sensitive_question("Right to work in the UK?")
    assert application_agent.is_sensitive_question("Any criminal convictions?")
    assert application_agent.is_sensitive_question("Please select your ethnicity")
    assert not application_agent.is_sensitive_question("Why do you want this role?")
    assert not application_agent.is_sensitive_question("Years of Python experience")
