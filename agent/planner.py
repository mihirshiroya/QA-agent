"""Ground workflows in user expectations, then bind them to observed controls."""

import json
import re
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Blocked(ValueError):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


type Id = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,49}$")]
type Value = Annotated[str, Field(min_length=1, max_length=160)]


class Click(Strict):
    op: Literal["click"] = "click"
    target: Id


class Fill(Strict):
    op: Literal["fill"] = "fill"
    target: Id
    value: Value


class Reload(Strict):
    op: Literal["reload"] = "reload"


class SignIn(Strict):
    op: Literal["sign_in"] = "sign_in"
    target: Literal["login"] = "login"


class Check(Strict):
    op: Literal["text", "value", "visible", "hidden"]
    target: Id
    expected: Value


type Action = Annotated[
    Click | Fill | Reload | SignIn | Check, Field(discriminator="op")
]


class Plan(Strict):
    criterion: Id
    fixture: Literal["empty-cart"] = "empty-cart"
    precondition: Literal["fresh session"] = "fresh session"
    steps: tuple[Action, ...] = Field(min_length=2, max_length=20)


class Legacy(Strict):
    criterion: Literal["cart"]
    fixture: Literal["empty-cart"]
    precondition: Literal["fresh session"]
    actions: tuple[Literal["add"], Literal["reload"]]
    assertions: tuple[Literal["product"], Literal["Quantity"]]
    product: Literal["Notebook"]
    quantity: Literal[1]


def compile_case(plan: Plan | Legacy) -> tuple[str, str]:
    if isinstance(plan, Legacy):
        source = Path("runner/reference.py").read_text()
    else:
        source = Path("runner/workflow.py").read_text()
        payload = json.dumps(
            plan.model_dump(mode="json"), sort_keys=True, ensure_ascii=True
        )
        source = source.replace("PLAN_JSON = None", f"PLAN_JSON = {payload!r}")
    return source, sha256(source.encode()).hexdigest()


WORDS = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}


def normalize(text: str) -> str:
    return " ".join(WORDS.get(w, w) for w in text.lower().strip(" .").split())


type Screens = dict[str, list[dict[str, Any]]]


def resolve(label: str, screens: Screens) -> str:
    label = label.strip()
    if re.fullmatch(r"[A-Za-z][\w-]{0,49}", label) and (
        not screens
        or any(c["id"] == label for items in screens.values() for c in items)
    ):
        return label
    names = {
        c["id"]
        for items in screens.values()
        for c in items
        if c["id"] and c.get("name", "").casefold() == label.strip('"').casefold()
    }
    if len(names) != 1:
        raise Blocked("Supply a unique observed control name or test ID.")
    return str(names.pop())


def explicit_actions(text: str, screens: Screens) -> list[Action]:
    result: list[Action] = []
    for action in re.split(r"\s*->\s*|,?\s+then\s+", text, flags=re.I):
        if action.lower() in ("reload", "refresh", "reload the page"):
            result.append(Reload())
        elif match := re.fullmatch(r"(?:click|open|press) (.+)", action, re.I):
            result.append(Click(target=resolve(match[1], screens)))
        elif match := re.fullmatch(r"fill (.+?)\s*=\s*(.+)", action, re.I):
            result.append(Fill(target=resolve(match[1], screens), value=match[2]))
        elif match := re.fullmatch(r"enter (.+?) into (.+)", action, re.I):
            result.append(Fill(target=resolve(match[2], screens), value=match[1]))
        else:
            raise Blocked("Specify an action such as click cart or fill quantity=2.")
    return result


def explicit_checks(expected: str, screens: Screens) -> list[Check]:
    checks = []
    for part in expected.split(";"):
        clause = part.strip()
        if match := re.fullmatch(r"(text|value) (.+?)\s*=\s*(.+)", clause):
            checks.append(
                Check(
                    op="text" if match[1] == "text" else "value",
                    target=resolve(match[2], screens),
                    expected=match[3],
                )
            )
        elif match := re.fullmatch(r"(.+?) should (show|equal) (.+)", clause, re.I):
            checks.append(
                Check(
                    op="text" if match[2].lower() == "show" else "value",
                    target=resolve(match[1], screens),
                    expected=match[3],
                )
            )
        elif match := re.fullmatch(r"(visible|hidden) (.+)", clause):
            checks.append(
                Check(
                    op="visible" if match[1] == "visible" else "hidden",
                    target=resolve(match[2], screens),
                    expected=match[1],
                )
            )
        elif match := re.fullmatch(r"(.+?) should be (visible|hidden)", clause):
            checks.append(
                Check(
                    op="visible" if match[2] == "visible" else "hidden",
                    target=resolve(match[1], screens),
                    expected=match[2],
                )
            )
        else:
            raise Blocked("Specify the expected text, value or visibility.")
    return checks


def interpret(
    text: str, expected: str, key: str, screens: Screens | None = None
) -> Plan:
    """The deterministic provider never uses the page as an expectation source."""
    screens = screens or {}
    t = normalize(text)
    if re.search(r"\b(never|do not|must not|should not|don.t)\b", t):
        raise Blocked("Specify positive actions and put negative checks in Expected.")
    e = normalize(expected)
    if not e:
        raise Blocked("Supply an expected value or visibility for this criterion.")
    steps: list[Action] = []
    checks: list[Check] = []
    if (
        re.match(r"^(click|fill|press) ", t)
        or "->" in t
        or " into " in t
        or " then " in t
    ):
        steps = explicit_actions(text.strip(), screens)
        checks = explicit_checks(expected, screens)
    elif re.search(r"\b(sign in|log in|login|sign-in)\b", t):
        if e != "alice":
            raise Blocked("Specify the approved synthetic account name Alice.")
        steps = [SignIn()]
        checks = [Check(op="text", target="account", expected="alice")]
    elif "paper" in t and ("filter" in t or "only" in t):
        if not re.fullmatch(
            r"(pen (is )?(hidden|absent|not visible)|no pen|only paper)", e
        ):
            raise Blocked("Specify whether Pen should be hidden.")
        steps = [Click(target="paper")]
        checks = [Check(op="hidden", target="pen", expected="hidden")]
    elif "details" in t or "description" in t:
        steps = [Click(target="details")]
        checks = [Check(op="text", target="description", expected=expected)]
    elif "remove" in t or "empty cart" in t and "add" not in t:
        steps = (
            [Click(target="add"), Click(target="remove")]
            if "remove" in t
            else [Click(target="cart")]
        )
        if e not in {"empty", "cart empty", "empty cart", "cart is empty", "0 items"}:
            raise Blocked("Specify the expected empty-cart state.")
        checks = [Check(op="text", target="empty", expected="Cart empty")]
    elif re.search(r"\b(checkout|shipping|place order|place an order)\b", t):
        steps = [Click(target="add")]
        if "1 lane" in t:
            steps.append(Fill(target="address", value="1 Lane"))
        elif not re.search(r"blank|without|missing|empty", t):
            raise Blocked("Specify a blank address or the synthetic address 1 Lane.")
        steps.append(Click(target="checkout"))
        checks = [Check(op="text", target="notice", expected=expected)]
    elif re.search(r"\b(quantity|notebooks?|subtotal|total)\b", t):
        if not re.search(
            r"\b(add|set|enter|update|change|keep|reload|refresh|persists?|total|subtotal)\b",
            t,
        ):
            raise Blocked("Specify the notebook action, quantity or total to verify.")
        steps = [Click(target="add")]
        requested = re.search(
            r"(?:quantity(?: to| of)? |set |enter )(-?\d+)\b", t
        ) or re.search(r"(-?\d+) notebooks?\b", t)
        qty = requested[1] if requested else "1"
        if qty != "1" or re.search(r"\b(set|change|update|enter)\b", t):
            if not requested:
                raise Blocked("Specify the quantity to enter.")
            steps.extend([Fill(target="quantity", value=qty), Click(target="update")])
        if re.match(r"(text|value|visible|hidden) ", expected):
            checks = explicit_checks(expected, screens)
        elif re.fullmatch(r"(?:total )?\$\d+", e):
            checks = [
                Check(op="text", target="total", expected="Total " + e.split()[-1])
            ]
        elif e == "enter 1 to 99":
            checks = [Check(op="text", target="notice", expected="Enter 1 to 99")]
        elif match := re.fullmatch(
            r"(?:quantity(?: is)? |notebook [×x] )?(\d+)(?: notebooks?)?"
            r"(?: before and after reload| after reload)?",
            e,
        ):
            if "notebook" in e:
                checks.append(Check(op="text", target="product", expected="Notebook"))
            checks.append(Check(op="value", target="quantity", expected=match[1]))
        else:
            raise Blocked("Specify an expected quantity, total or validation message.")
        if re.search(r"reload|refresh|persist", t):
            steps.extend([*checks, Reload()])
    else:
        raise Blocked("Name the action and target. For example, click cart.")
    return Plan(criterion=key, steps=tuple([*steps, *checks]))


def fake() -> dict[str, Any]:
    return interpret(
        "Keep one notebook after reload", "one notebook", "cart"
    ).model_dump(mode="json")


def propose(
    grounded: Plan, provider: Callable[[], dict[str, Any]] | None = None
) -> Plan:
    for _ in range(2):
        try:
            raw = provider() if provider else grounded.model_dump(mode="json")
            candidate = Plan.model_validate_json(json.dumps(raw))
            if candidate == grounded:
                return candidate
        except (ValidationError, TypeError, TimeoutError):
            continue
    raise Blocked("Provider changed required actions or checks after one correction.")


def design(
    text: str,
    expected: str,
    thread: str,
    provider: Callable[[], dict[str, Any]] | None = None,
) -> Plan | None:
    try:
        return propose(interpret(text, expected, "cart"), provider)
    except (Blocked, ValidationError):
        return None


READ = frozenset({"catalog", "cart", "paper", "details", "close"})
WRITES = frozenset(
    {"add", "remove", "checkout", "login", "update", "quantity", "address"}
)


def validate(
    plan: Plan,
    screens: dict[str, list[dict[str, Any]]],
    *,
    writes: frozenset[str] = frozenset(),
    reads: frozenset[str] = READ,
) -> None:
    observed = {
        c["id"]
        for items in screens.values()
        for c in items
        if c["id"] and not c["disabled"] and sum(x["id"] == c["id"] for x in items) == 1
    }
    roles = {c["id"]: c.get("role") for items in screens.values() for c in items}
    if not isinstance(plan.steps[-1], Check):
        raise Blocked("A final assertion is required.")
    for step in plan.steps:
        if isinstance(step, Reload):
            continue
        if step.target not in observed or step.target in {"user", "code"}:
            raise Blocked(f"Unobserved or restricted target: {step.target}")
        if isinstance(step, Fill) and roles[step.target] != "textbox":
            raise Blocked("Fill requires an observed text field.")
        if isinstance(step, Click) and roles[step.target] not in {
            "button",
            "link",
            "tab",
            "checkbox",
        }:
            raise Blocked("Click requires an observed interactive control.")
        if isinstance(step, Check):
            if step.op in {"visible", "hidden"} and step.expected != step.op:
                raise Blocked("Invalid visibility expectation.")
            continue
        if isinstance(step, SignIn):
            if not {"user", "code"} <= observed:
                raise Blocked("Missing synthetic sign-in fields.")
        elif isinstance(step, Fill):
            if step.target == "address" and step.value != "1 Lane":
                raise Blocked("Only synthetic shipping data is permitted.")
            if step.target == "quantity" and not re.fullmatch(r"-?\d{1,3}", step.value):
                raise Blocked("Use a numeric quantity.")
        elif step.target == "login":
            raise Blocked("Use the synthetic sign-in operation.")
        if step.target not in writes and not (
            isinstance(step, Click) and step.target in reads
        ):
            raise Blocked(f"Write not approved: {step.target}")
