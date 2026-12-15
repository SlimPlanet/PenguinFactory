import hashlib
import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1, max_length=1200)]
Operand = Annotated[str, Field(max_length=62, description="A signed decimal or invalid input example")]
DECIMAL_OPERAND = re.compile(r"-?\d{1,40}(\.\d{1,20})?")


class State(StrEnum):
    BACKLOG = "Backlog"
    SPECIFICATION = "Specification"
    TO_REVIEW = "To Review"
    READY = "Ready"
    QUEUED = "Queued"
    CODING = "Coding"
    TESTING = "Testing"
    REVIEW = "Review"
    DONE = "Done"
    BLOCKED = "Blocked"
    FAILED = "Failed"


TRANSITIONS: dict[State, frozenset[State]] = {
    State.BACKLOG: frozenset({State.SPECIFICATION, State.BLOCKED}),
    State.SPECIFICATION: frozenset({State.TO_REVIEW, State.BLOCKED, State.FAILED}),
    State.TO_REVIEW: frozenset({State.READY, State.SPECIFICATION, State.BLOCKED}),
    State.READY: frozenset({State.QUEUED, State.BLOCKED}),
    State.QUEUED: frozenset({State.CODING, State.BLOCKED, State.FAILED}),
    State.CODING: frozenset({State.TESTING, State.BLOCKED, State.FAILED}),
    State.TESTING: frozenset({State.TESTING, State.REVIEW, State.BLOCKED, State.FAILED}),
    State.REVIEW: frozenset({State.TESTING, State.DONE, State.FAILED}),
    State.DONE: frozenset(),
    State.BLOCKED: frozenset({State.BACKLOG}),
    State.FAILED: frozenset(),
}

STATE_MESSAGES: dict[State, str] = {
    State.BACKLOG: "L’issue est inscrite dans le projet. Le PO va analyser le besoin.",
    State.SPECIFICATION: "Le PO recherche les règles du projet et prépare les critères d’acceptation.",
    State.TO_REVIEW: "Le PO a publié la spécification. Une validation humaine est attendue.",
    State.READY: "La spécification publiée a été approuvée. Le développement peut démarrer.",
    State.QUEUED: "Le gestionnaire a mis le développement en file d’attente.",
    State.CODING: "Le développeur ouvre une copie de travail et lance le SDK avec le modèle local.",
    State.TESTING: "Le candidat a passé la vérification isolée. La CI analyse le commit de la PR.",
    State.REVIEW: "Les contrôles CI requis sont passés. La PR attend une revue humaine.",
    State.DONE: "Le QA a constaté la fusion de la PR.",
    State.BLOCKED: "Le workflow attend une clarification ou une validation.",
    State.FAILED: "Le workflow s’est arrêté après un échec. Consultez le dernier diagnostic.",
}


class CalculatorExample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["add", "subtract", "multiply", "divide"]
    left: Operand
    right: Operand
    result: Annotated[str, Field(pattern=r"^-?\d{1,80}(\.\d{1,40})?$")] | None
    error: Literal["division_by_zero", "invalid_decimal"] | None

    @model_validator(mode="after")
    def check_expected_outcome(self) -> CalculatorExample:
        if (self.result is None) == (self.error is None):
            raise ValueError("An example must have exactly one expected outcome")
        invalid_operand = any(DECIMAL_OPERAND.fullmatch(value) is None for value in (self.left, self.right))
        if invalid_operand != (self.error == "invalid_decimal"):
            raise ValueError("An invalid_decimal example must use at least one invalid operand")
        return self


class Specification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    functional_need: Text
    architecture: list[Text]
    non_functional: list[Text]
    acceptance: list[Text]
    unit_tests: list[Text]
    integration_tests: list[Text]
    e2e_scenarios: list[Text]
    success_conditions: list[Text]
    questions: list[Text] = Field(
        description=(
            "Use [] for a complete brief. Only include unresolved product decisions blocking the API."
        ),
    )
    references: list[Text]
    calculator_examples: list[CalculatorExample] = Field(
        default_factory=lambda: list[CalculatorExample](), max_length=12,
    )

    def ready(self) -> bool:
        required = (
            self.architecture, self.non_functional, self.acceptance, self.unit_tests,
            self.integration_tests, self.e2e_scenarios, self.success_conditions, self.references,
        )
        return (bool(self.functional_need.strip()) and not self.questions
                and all(group and all(item.strip() for item in group) for group in required))

    def fingerprint(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def issue_body(self, original: str) -> str:
        content = [original, f"<!-- penguin-spec:{self.fingerprint()} -->", "## Specification",
                   self.functional_need]
        for name, entries in self.model_dump(exclude={"functional_need", "calculator_examples"}).items():
            content.append("### " + name.replace("_", " ").capitalize())
            content.extend(f"- {entry}" for entry in entries)
        if self.calculator_examples:
            content.append("### Independent calculator examples")
            content.extend(f"- `{example.model_dump_json()}`" for example in self.calculator_examples)
        return "\n\n".join(content)


class Check(BaseModel):
    name: str
    status: str
    conclusion: str | None
    app: dict[str, object] | None = None
    details_url: str | None = None


def verdict(checks: list[Check], required: tuple[str, ...]) -> Literal["waiting", "failed", "passed"]:
    groups: dict[str, list[Check]] = {}
    for check in checks:
        if check.app and check.app.get("slug") == "github-actions":
            groups.setdefault(check.name, []).append(check)
    if not required or any(name not in groups for name in required):
        return "waiting"
    selected = [check for name in required for check in groups[name]]
    if any(check.status != "completed" for check in selected):
        return "waiting"
    if all(check.conclusion == "success" for check in selected):
        return "passed"
    return "failed"
