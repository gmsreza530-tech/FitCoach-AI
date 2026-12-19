from typing import Literal
from pydantic import BaseModel, Field


AgentName = Literal["product", "developer", "qa", "marketing", "sales", "customer_success"]


class SupervisorDecision(BaseModel):
    agent: AgentName = Field(description="The single best specialist for this task")
    objective: str = Field(description="A concise, concrete objective for the specialist")
    priority: Literal["low", "normal", "high", "critical"]
    rationale: str = Field(description="Why this specialist was selected")


class SpecialistResult(BaseModel):
    summary: str
    steps: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    proposed_actions: list[str] = Field(default_factory=list)
