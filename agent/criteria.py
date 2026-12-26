"""Keep criterion identities stable across edits when a key is supplied."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    key: str
    action: str
    expected: str


def split(text: str, expected: str) -> list[Line]:
    actions = text.strip().splitlines()
    values = expected.splitlines()
    if not 1 <= len(actions) <= 10 or len(values) > len(actions):
        raise ValueError("Supply one to ten actions with matching expectation lines.")
    result: list[Line] = []
    for i, action in enumerate(actions):
        match = re.fullmatch(
            r"\[([A-Za-z][\w-]{0,39})\]\s*(.+)", action.strip(), re.ASCII
        )
        key = match[1] if match else ("cart" if len(actions) == 1 else f"C{i + 1:02}")
        if any(c.key == key for c in result):
            raise ValueError("Criterion keys must be unique.")
        result.append(
            Line(
                key,
                match[2] if match else action.strip(),
                values[i].strip() if i < len(values) else "",
            )
        )
    return result
