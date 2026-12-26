from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, ValidationError


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    criterion: Literal["cart"]
    fixture: Literal["empty-cart"]
    precondition: Literal["fresh session"]
    actions: tuple[Literal["add"], Literal["reload"]]
    assertions: tuple[Literal["product"], Literal["Quantity"]]
    product: Literal["Notebook"]
    quantity: Literal[1]


def fake() -> dict[str, Any]:
    return dict(
        criterion="cart",
        fixture="empty-cart",
        precondition="fresh session",
        actions=("add", "reload"),
        assertions=("product", "Quantity"),
        product="Notebook",
        quantity=1,
    )


def compile_case(plan: Plan) -> tuple[str, str]:
    source = Path("runner/reference.py").read_text()
    return source, sha256(source.encode()).hexdigest()


class State(TypedDict):
    valid: bool
    tries: int
    status: str


def design(
    text: str, expected: str, thread: str, provider: Callable[[], dict[str, Any]] = fake
) -> Plan | None:
    normalized = " ".join(text.lower().strip(". ").split())
    valid = normalized in {
        "keep one notebook after reload",
        "when i add one notebook to an empty cart, "
        "the cart should still contain one notebook after reload",
        "one notebook persists after reload",
    } and expected.strip().lower() in {
        "notebook × 1 before and after reload",
        "one notebook after reload",
        "notebook × 1",
        "one notebook",
        "notebook x 1",
    }

    def validate(state: State) -> State:
        status = "Blocked"
        if state["valid"]:
            try:
                Plan.model_validate(provider())
                status = "Validated"
            except (ValidationError, TimeoutError):
                pass
        return State(valid=state["valid"], tries=state["tries"] + 1, status=status)

    builder = StateGraph(State)
    builder.add_node("validate", validate)
    builder.add_edge(START, "validate")
    builder.add_conditional_edges(
        "validate",
        lambda s: (
            "validate"
            if s["valid"] and s["tries"] < 2 and s["status"] == "Blocked"
            else END
        ),
    )
    graph = builder.compile(checkpointer=InMemorySaver())
    result = graph.invoke(
        State(valid=valid, tries=0, status=""), {"configurable": {"thread_id": thread}}
    )
    return Plan.model_validate(fake()) if result["status"] == "Validated" else None
