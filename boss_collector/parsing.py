from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedSalary:
    min_k: float | None
    max_k: float | None
    months: int | None


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_salary_to_k(text: str) -> ParsedSalary:
    salary = clean_text(text).replace("K", "k").replace("－", "-").replace("–", "-")
    if not salary or "面议" in salary:
        return ParsedSalary(None, None, None)

    months = None
    month_match = re.search(r"(\d{1,2})\s*薪", salary)
    if month_match:
        months = int(month_match.group(1))

    main = re.split(r"[·/]", salary, maxsplit=1)[0]
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*(万|千|k|K)?", main)
    if not parts:
        return ParsedSalary(None, None, months)

    global_unit = ""
    for _, unit in reversed(parts):
        if unit:
            global_unit = unit.lower()
            break

    values: list[float] = []
    for number, unit in parts[:2]:
        unit = (unit or global_unit or "k").lower()
        value = float(number)
        if unit == "万":
            value *= 10
        elif unit == "千":
            value *= 1
        values.append(value)

    if len(values) == 1:
        values.append(values[0])
    min_k, max_k = min(values), max(values)
    return ParsedSalary(min_k, max_k, months)


def first_non_empty(*values: str) -> str:
    for value in values:
        cleaned = clean_text(value)
        if cleaned:
            return cleaned
    return ""
