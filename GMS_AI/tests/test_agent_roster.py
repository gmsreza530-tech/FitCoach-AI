from gms_ai.agents import AGENTS, specialist_prompt
from gms_ai.schemas import SupervisorDecision


def test_all_v1_specialists_are_registered():
    expected = {"product", "developer", "qa", "marketing", "sales", "customer_success"}
    assert expected == set(AGENTS)


def test_each_specialist_has_a_mission_and_prompt():
    for key, profile in AGENTS.items():
        assert profile["mission"]
        assert specialist_prompt(key)
        assert profile["outputs"]


def test_supervisor_schema_accepts_customer_success():
    decision = SupervisorDecision(
        agent="customer_success",
        objective="Improve coach onboarding",
        priority="normal",
        rationale="The task concerns activation and retention.",
    )
    assert decision.agent == "customer_success"
