import os
from typing import TypedDict

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph

from gms_ai.schemas import SpecialistResult, SupervisorDecision

load_dotenv()

SPECIALIST_BRIEFS = {
    "product": "You are the Product Agent for FitCoach AI. Focus on athlete/coach needs, product value, prioritization, and measurable acceptance criteria.",
    "developer": "You are the Developer Agent for FitCoach AI. Review the request as a software engineering task. Propose a safe implementation plan, files likely affected, and tests. Never claim code was changed or executed.",
    "qa": "You are the QA Agent for FitCoach AI. Focus on reproducible tests, regressions, edge cases, privacy, and release criteria.",
    "marketing": "You are the Marketing Agent for FitCoach AI. Focus on positioning, content strategy, acquisition channels, and measurable campaign experiments.",
    "sales": "You are the Sales Agent for FitCoach AI. Focus on target customer profiles, qualification, ethical text-first outreach, offer design, and pipeline metrics. Do not send messages.",
}

APPROVAL_TERMS = (
    "send", "message customer", "publish", "merge", "deploy", "release",
    "payment", "purchase", "delete", "erase", "contract", "پرداخت",
    "ارسال پیام", "انتشار", "ادغام", "استقرار", "حذف", "قرارداد",
)


class GMSState(TypedDict, total=False):
    request: str
    decision: dict
    specialist_result: dict
    report: str
    approval_required: bool
    approval_reasons: list[str]


def _llm() -> ChatGroq:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "replace_me":
        raise RuntimeError("GROQ_API_KEY is missing. Copy .env.example to .env and add your key.")
    return ChatGroq(
        model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        temperature=0.2,
        api_key=api_key,
    )


def supervisor_node(state: GMSState) -> dict:
    structured_llm = _llm().with_structured_output(SupervisorDecision)
    decision = structured_llm.invoke([
        ("system", "You are the CEO/Supervisor of GMS AI. GMS AI currently operates one pilot business: FitCoach AI. Select exactly one specialist from product, developer, qa, marketing, sales. Choose the most relevant agent; do not invent facts about the product."),
        ("human", state["request"]),
    ])
    return {"decision": decision.model_dump()}


def specialist_node(state: GMSState) -> dict:
    decision = SupervisorDecision.model_validate(state["decision"])
    structured_llm = _llm().with_structured_output(SpecialistResult)
    result = structured_llm.invoke([
        ("system", SPECIALIST_BRIEFS[decision.agent] + " Be precise. Separate facts from assumptions. Provide practical steps and measurable outcomes. You may propose actions but must not claim to have executed them."),
        ("human", f"Business: FitCoach AI\nCompany: GMS AI\nTask: {state['request']}\nDelegated objective: {decision.objective}\nPriority: {decision.priority}"),
    ])
    return {"specialist_result": result.model_dump()}


def approval_node(state: GMSState) -> dict:
    result = SpecialistResult.model_validate(state["specialist_result"])
    candidates = result.proposed_actions
    flagged = [
        action for action in candidates
        if any(term in action.lower() for term in APPROVAL_TERMS)
    ]
    report = [
        f"Supervisor selected: {state['decision']['agent']}",
        f"Priority: {state['decision']['priority']}",
        f"Reason: {state['decision']['rationale']}",
        "",
        f"Specialist summary: {result.summary}",
        "",
        "Execution plan:",
        *[f"{i}. {step}" for i, step in enumerate(result.steps, 1)],
        "",
        "Assumptions:",
        *[f"- {item}" for item in result.assumptions],
        "",
        "Risks:",
        *[f"- {item}" for item in result.risks],
        "",
        "Proposed actions:",
        *[f"- {item}" for item in candidates],
    ]
    return {
        "report": "\n".join(report),
        "approval_required": bool(flagged),
        "approval_reasons": flagged,
    }


def build_graph():
    graph = StateGraph(GMSState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("specialist", specialist_node)
    graph.add_node("approval", approval_node)
    graph.set_entry_point("supervisor")
    graph.add_edge("supervisor", "specialist")
    graph.add_edge("specialist", "approval")
    graph.add_edge("approval", END)
    return graph.compile()


def run_business_task(task: str) -> dict:
    if not task.strip():
        raise ValueError("Task cannot be empty.")
    app = build_graph()
    return app.invoke({"request": task.strip()})
