"""Adapts SQLite statements to what D1 accepts, without changing what they do.

D1 takes at most 100 parameters and 100 KB of text per statement, and reads every number as a floating point number.
Whole numbers, bytes and NULL are therefore written into the text, where they need no quoting and keep their type.
Text and floating point numbers always stay parameters, so nothing a person typed becomes part of a statement.
"""

import json
import re

MAX_PARAMS, MAX_SQL, CHUNK = 90, 90_000, 500_000
# Quoted parts are matched first, so a question mark inside them is left alone.
TOKEN = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n]*|/\*.*?\*/|\?", re.S)
LONG_LIST = re.compile(r"\((\?(?:, ?\?){49,})\)")
INSERT = re.compile(r'\s*(INSERT INTO (?:"[^"]+"|\w+) \([^()]+\)) VALUES \((\?(?:, ?\?)*)\)\s*', re.I)
CHANGES_DATA = re.compile(r"\s*(?:--[^\n]*\n\s*)*(INSERT|UPDATE|DELETE|REPLACE)\b", re.I)
CHANGES_SCHEMA = re.compile(r"\s*(?:--[^\n]*\n\s*)*(CREATE|ALTER|DROP)\b", re.I)


def _dump(value) -> str:
    return json.dumps(value, separators=(",", ":"), allow_nan=False)


def _literal(value) -> str | None:
    if value is None:
        return "NULL"
    if isinstance(value, int):  # also True and False
        # The smallest number cannot be written as a minus sign and a number.
        return str(int(value)) if value > -(2**63) else "(-9223372036854775807 - 1)"
    if isinstance(value, bytes | bytearray | memoryview):
        return f"X'{bytes(value).hex()}'"
    return None


def adapt(sql: str, values) -> tuple[str, list]:
    """One statement with `?` parameters, ready for D1."""
    values = list(values)
    if not values:
        return sql, []
    params, index = [], 0
    lists: dict[int, tuple[int, int]] = {}  # position of a long list in the text: (its end, its length)
    for match in LONG_LIST.finditer(sql):
        lists[match.start(1)] = (match.end(1), match.group(1).count("?"))

    pieces, last = [], 0
    for match in TOKEN.finditer(sql):
        if match.group() != "?" or match.start() < last:
            continue
        pieces.append(sql[last:match.start()])
        if match.start() in lists:
            end, length = lists[match.start()]
            chosen = values[index:index + length]
            if not any(isinstance(v, bytes | bytearray | memoryview) for v in chosen):
                params.append(_dump(chosen))
                pieces.append("SELECT value FROM json_each(?)")
                index, last = index + length, end
                continue
        value = values[index]
        index, last = index + 1, match.end()
        if (text := _literal(value)) is None:
            params.append(value)
            text = "?"
        pieces.append(text)
    if index != len(values):
        raise ValueError("The number of values does not match the statement")
    pieces.append(sql[last:])
    result = "".join(pieces)
    if len(params) > MAX_PARAMS:  # all of them travel in one parameter
        numbers = iter(range(len(params)))
        result = TOKEN.sub(lambda m: f"json_extract(?1,'$[{next(numbers)}]')" if m.group() == "?" else m.group(), result)
        params = [_dump(params)]
    return result, params


def adapt_many(sql: str, rows: list) -> list[tuple[str, list]]:
    """The same statement for many rows. A plain INSERT becomes one statement for thousands of rows."""
    match = INSERT.fullmatch(sql)
    if len(rows) < 5 or not match or any(isinstance(v, bytes | bytearray | memoryview) for row in rows for v in row):
        return [adapt(sql, row) for row in rows]
    columns = ", ".join(f"json_extract(value,'$[{i}]')" for i in range(match.group(2).count("?")))
    # "WHERE true" is required: without it SQLite could read a following ON CONFLICT as part of a join.
    insert = f"{match.group(1)} SELECT {columns} FROM json_each(?) WHERE true"
    statements, chunk, size = [], [], 0
    for row in rows:
        text = _dump(list(row))
        if chunk and size + len(text) > CHUNK:
            statements.append((insert, [f"[{','.join(chunk)}]"]))
            chunk, size = [], 0
        chunk.append(text)
        size += len(text) + 1
    statements.append((insert, [f"[{','.join(chunk)}]"]))
    return statements


def split_script(script: str) -> list[str]:
    """The statements of a migration file. Triggers, which contain semicolons, stay whole."""
    import sqlite3

    statements, current = [], ""
    for part in re.split(r"(?<=;)", script):
        current += part
        if sqlite3.complete_statement(current):
            statements.append(current.strip())
            current = ""
    if re.sub(r"--[^\n]*|/\*.*?\*/", "", current, flags=re.S).strip():
        raise ValueError("The last statement of the file does not end with a semicolon")
    return statements
