"""Formatting helpers for the generated markdown. They only format JSON values; they never
compute. Numbers are rendered with json.dumps so each token matches the JSON exactly."""

import json
from collections.abc import Mapping, Sequence

NONE_TEXT = "None"


def num(value: object) -> str:
    """JSON text of a number; None -> 'None'; booleans -> 'true'/'false'; strings unchanged."""
    if value is None:
        return NONE_TEXT
    if isinstance(value, str):
        return value
    return json.dumps(value)


def cell(value: object) -> str:
    return num(value).replace("|", "/")


def table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return [*lines, ""]


def heading(level: int, text: str) -> list[str]:
    return ["#" * level + " " + text, ""]


def bullets(items: Sequence[object]) -> list[str]:
    return [*(f"- {num(i)}" for i in items), ""]


def paragraph(text: str) -> list[str]:
    return [text, ""]


class _Formatted(dict):  # type: ignore[type-arg]
    """str.format_map source that renders every value with num()."""

    def __missing__(self, key: str) -> str:
        raise KeyError(f"template placeholder {key!r} has no value")


def fill(template: str, values: Mapping[str, object]) -> str:
    return template.format_map(_Formatted({k: num(v) for k, v in values.items()}))


def wtl(cell_json: Mapping[str, object]) -> str:
    """win/tie/loss counts as one string of JSON integers (not_comparable appended if any)."""
    text = f"{num(cell_json['win'])}/{num(cell_json['tie'])}/{num(cell_json['loss'])}"
    if cell_json["not_comparable"]:
        text += f" (not comparable {num(cell_json['not_comparable'])})"
    return text


def delta(cell_json: Mapping[str, object]) -> str:
    """mean paired difference with its 95% interval."""
    if cell_json["mean_paired_difference"] is None:
        return NONE_TEXT
    return (
        f"{num(cell_json['mean_paired_difference'])} "
        f"[{num(cell_json['ci95_low'])}, {num(cell_json['ci95_high'])}]"
    )


def paired_text(cell_json: Mapping[str, object]) -> str:
    return f"{wtl(cell_json)}; {delta(cell_json)}; {cell_json['verdict']}"
