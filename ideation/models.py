from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime


class Stage(str, Enum):
    CAPTURE = "Capture"
    CLARIFY = "Clarify"
    SCORE = "Score"
    COMPARE = "Compare"
    FINALIZE = "Finalize"


class Scores(BaseModel):
    feasibility: int = Field(ge=1, le=10, description="Can this actually be built/done?")
    impact: int = Field(ge=1, le=10, description="How big is the payoff?")
    effort: int = Field(ge=1, le=10, description="How much work? (10 = low effort = good)")
    excitement: int = Field(ge=1, le=10, description="How fired up are you about this?")
    alignment: int = Field(ge=1, le=10, description="Does this fit your current goals?")

    @property
    def total(self) -> float:
        return (self.feasibility + self.impact + self.effort + self.excitement + self.alignment) / 5


class Idea(BaseModel):
    id: str | None = None
    title: str
    description: str = ""
    stage: Stage = Stage.CAPTURE
    created_at: datetime = Field(default_factory=datetime.now)

    # Clarify stage
    problem_statement: str = ""
    target_audience: str = ""
    key_assumptions: str = ""
    clarified_summary: str = ""

    # Score stage
    scores: Scores | None = None
    score_rationale: str = ""

    # Compare stage
    comparison_notes: str = ""

    # Finalize stage
    action_plan: str = ""
    next_steps: str = ""
    decision: str = ""  # "Selected", "Parked", "Rejected"
