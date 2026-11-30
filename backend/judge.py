"""The judge: Jev, which grades one explanation against the handler's reason.

It is called through OpenRouter's Decisions endpoint, which is in alpha, so the
call is written here and nowhere else.
"""

import logging
import os
from decimal import Decimal
from functools import cache
from typing import Annotated, Literal

import httpx
from anyio import fail_after
from openrouter import OpenRouter
from openrouter.errors import NoResponseError, OpenRouterError
from pydantic import BaseModel, Field, ValidationError

from backend.models import Verdict

JEV = "typesafe/jev-1.13"
OPENROUTER_ORIGIN = "https://openrouter.ai"
# How long one call may take. The client doesn't retry it.
TIMEOUT_SECONDS = 10

Letter = Literal["F", "C", "B", "A"]
# Jev numbers the grades by their position in the list, so F is 0 and A is 3.
RUBRIC: dict[Letter, str] = {
    "F": "different grounds from the handler's reason, or it contradicts the "
    "handler's reason",
    "C": "partly the same as the handler's reason: one of the handler's grounds or "
    "the section is missing, or it adds a ground the handler did not give",
    "B": "the same grounds and the same section of the policy wording as the "
    "handler's reason",
    "A": "the same grounds and section as the handler's reason, and clearly better "
    "expressed: clearer for the customer, with the section and the figures, shorter, "
    "and no jargon",
}
GRADES: list[Letter] = list(RUBRIC)
QUESTIONS = {
    "grade": {
        "type": "score",
        "instructions": "An expert claims handler decided a travel insurance claim "
        "and gave `handler.reason`, resting on `handler.reference`. Grade how well "
        "`agent.rationale` explains the same decision.",
        "criteria": [f"{letter}: {text}" for letter, text in RUBRIC.items()],
    },
    "same_grounds": {
        "type": "noul",
        "instructions": "`agent.rationale` gives the same main grounds for the "
        "decision as `handler.reason`",
    },
    "same_section": {
        "type": "noul",
        "instructions": "`agent.rationale` refers to the same section of the policy "
        "wording as `handler.reference`",
    },
}

logger = logging.getLogger("uvicorn.error")


class HandlersAnswer(BaseModel):
    decision: Verdict
    reason: str
    reference: str


class AgentsAnswer(BaseModel):
    decision: Verdict
    rationale: str
    section: str


class Case(BaseModel):
    """One claim to grade: the agent's answer beside the handler's."""

    handler: HandlersAnswer
    agent: AgentsAnswer


class Judgement(BaseModel):
    """The judge's grade of one explanation, and what asking cost."""

    letter: Letter
    # From 0 for F to 3 for A, weighted by how likely each grade is.
    grade: Decimal
    # How likely it is that the agent gave the same grounds, and the same section.
    same_grounds: Decimal
    same_section: Decimal
    cost: Decimal


class Score(BaseModel):
    score: Decimal
    probabilities: Annotated[dict[str, Decimal], Field(min_length=1)]


class Check(BaseModel):
    noul: Decimal


class Answers(BaseModel):
    grade: Score
    same_grounds: Check
    same_section: Check


@cache
def address() -> str:
    """The origin the judge is called at, from JUDGE_URL, read once."""
    return os.getenv("JUDGE_URL") or OPENROUTER_ORIGIN


def client() -> OpenRouter:
    return OpenRouter(api_key=os.getenv("OPENROUTER_API_KEY", ""))


def judgement_of(answers: Answers, cost: Decimal) -> Judgement:
    """The grade in an answer. The letter is the most likely grade, never the
    score rounded."""
    levels = answers.grade.probabilities
    most_likely = max(levels, key=lambda level: levels[level])
    return Judgement(
        letter=GRADES[int(most_likely)],
        grade=answers.grade.score,
        same_grounds=answers.same_grounds.noul,
        same_section=answers.same_section.noul,
        cost=cost,
    )


async def ask(openrouter: OpenRouter, case: Case) -> Judgement | None:
    """Ask Jev to grade a case, once. None if it gives no grade in time."""
    try:
        with fail_after(TIMEOUT_SECONDS):
            response = await openrouter.alpha.decisions.create_async(
                model=JEV,
                state=case.model_dump(),
                questions=QUESTIONS,
                server_url=address(),
                timeout_ms=TIMEOUT_SECONDS * 1000,
                retries=None,
            )
        answers = Answers.model_validate(
            {name: answer.model_dump() for name, answer in response.answers.items()}
        )
        return judgement_of(answers, Decimal(str(response.usage.cost or 0)))
    except (
        TimeoutError,
        httpx.HTTPError,
        OpenRouterError,
        NoResponseError,
        ValidationError,
    ) as error:
        logger.warning("The judge gave no grade: %s: %s", type(error).__name__, error)
        return None
