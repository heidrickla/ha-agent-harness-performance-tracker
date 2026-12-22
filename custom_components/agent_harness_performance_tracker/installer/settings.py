"""Edits one entry in a program's JSON settings file and leaves every other byte as it was.

Each edit changes only the text of its own entry. The result is then parsed and must equal the old settings
with that one entry changed, so a file laid out in a way the edit does not understand is refused, never damaged.
Runs on the computer being connected, under whatever Python 3.10 or newer is there: standard library only.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import time

BOM = "\ufeff"


class Refused(Exception):
    """The file is left as it is; the message says why, in a sentence for the person running this."""


# ------------------------------------------------------------------------------------------------ files
def read(path: str) -> str | None:
    """The file's text with its own line ends, or None when there is no file."""
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError:
        raise Refused(f"{path} is not UTF-8 text") from None
    except OSError as err:
        raise Refused(f"{path} cannot be read ({err.strerror})") from None


def write(path: str, text: str, mode: int = 0o600) -> None:
    """Replace the file whole, through a file beside it. A symbolic link stays one and its target is replaced."""
    target = os.path.realpath(path)
    fresh = f"{target}.{os.getpid()}.tmp"
    try:
        os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
        fd = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
        os.chmod(fresh, mode)
        os.replace(fresh, target)
    except OSError as err:
        with contextlib.suppress(OSError):
            os.remove(fresh)
        raise Refused(f"{path} cannot be written ({err.strerror})") from None


def mode_of(path: str) -> int | None:
    try:
        return os.stat(path).st_mode & 0o777
    except OSError:
        return None


def back_up(path: str, label: str) -> str:
    """A copy beside the file, readable by its owner only: settings hold keys."""
    copy = f"{path}.before-{label}-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        shutil.copyfile(path, copy)
        os.chmod(copy, 0o600)
    except OSError as err:
        raise Refused(f"{path} cannot be copied to {copy} ({err.strerror})") from None
    return copy


def newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


# ------------------------------------------------------------------------------------------------- JSON
def _constant(name: str):
    raise ValueError(f"{name} is not JSON")


_DECODER = json.JSONDecoder(parse_constant=_constant)
_SPACE = re.compile(r"[ \t\r\n]*")


def json_load(path: str, text: str | None) -> dict:
    body = (text or "").lstrip(BOM)
    if not body.strip():
        return {}
    try:
        doc = json.loads(body, parse_constant=_constant)
    except (ValueError, RecursionError) as err:
        raise Refused(f"{path} is not valid JSON ({err})") from None
    if not isinstance(doc, dict):
        raise Refused(f"{path} does not hold a JSON object")
    return doc


def _members(text: str, at: int) -> tuple[list[tuple[str, int, int, int]], int]:
    """The members of the object whose `{` is at `at`: (name, where the name starts, value start, value end),
    and where its `}` is. The text is already known to parse."""
    found, i = [], _SPACE.match(text, at + 1).end()
    while text[i] != "}":
        name, end = _DECODER.raw_decode(text, i)
        start = _SPACE.match(
            text, _SPACE.match(text, end).end() + 1
        ).end()  # past the colon
        stop = _DECODER.raw_decode(text, start)[1]
        found.append((name, i, start, stop))
        i = _SPACE.match(text, stop).end()
        if text[i] == ",":
            i = _SPACE.match(text, i + 1).end()
    return found, i


def _indent(text: str, at: int) -> str | None:
    """The white space a line starts with when `at` is the first thing on it, else None."""
    line = text.rfind("\n", 0, at) + 1
    lead = text[line:at]
    return lead if line and not lead.strip() else None


def _dump(value: object, indent: str | None, eol: str) -> str:
    """The value as text; half a character pair, which UTF-8 cannot hold, stays an escape."""
    text = json.dumps(value, ensure_ascii=False, indent=indent)
    if any("\ud800" <= c <= "\udfff" for c in text):
        text = json.dumps(value, indent=indent)
    return text.replace("\n", eol)


def _find(
    text: str, keys: list[str]
) -> tuple[int, list[tuple[str, int, int, int]], int, int]:
    """Descend while the keys exist: (the last object's `{`, its members, its `}`, how many keys were found)."""
    at = _SPACE.match(text, len(BOM) if text.startswith(BOM) else 0).end()
    for depth, key in enumerate(keys):
        members, close = _members(text, at)
        same = [m for m in members if m[0] == key]
        if len(same) > 1:
            raise Refused(f"it has {key!r} twice")
        if not same or depth == len(keys) - 1:
            return at, members, close, depth + len(same)
        if text[same[0][2]] != "{":
            raise Refused(f"its {key!r} is not an object")
        at = same[0][2]
    raise AssertionError("no keys")


def _without(doc: dict, keys: list[str], prune: bool) -> dict:
    """`doc` without the entry at `keys`; with `prune`, without the objects that leaves empty."""
    doc = dict(doc)
    if len(keys) == 1:
        doc.pop(keys[0], None)
    elif keys[0] in doc:
        inner = _without(doc[keys[0]], keys[1:], prune)
        if inner or not prune:
            doc[keys[0]] = inner
        else:
            del doc[keys[0]]
    return doc


def _with(doc: dict, keys: list[str], value: object) -> dict:
    doc = dict(doc)
    doc[keys[0]] = (
        value if len(keys) == 1 else _with(doc.get(keys[0], {}), keys[1:], value)
    )
    return doc


def json_set(path: str, text: str | None, keys: list[str], value: object) -> str:
    """The text with `value` at `keys`, in the file's own indentation."""
    before = json_load(path, text)
    body = text if text and text.lstrip(BOM).strip() else "{}\n"
    try:
        at, members, close, found = _find(body, keys)
    except Refused as err:
        raise Refused(f"{path} was left alone: {err}") from None
    want = _with(before, keys, value)
    if want == before:
        return text or body
    eol, outer = newline(body), _indent(body, close) or ""
    lead = _indent(body, members[0][1]) if members else outer + "  "
    unit = (
        lead[len(outer) :]
        if lead and lead.startswith(outer) and len(lead) > len(outer)
        else "  "
    )
    for key in reversed(keys[found + 1 :]):  # objects that are not there yet
        value = {key: value}
    dumped = _dump(value, None if lead is None else unit, eol + (lead or ""))
    if found == len(keys):
        start, stop = next((m[2], m[3]) for m in members if m[0] == keys[-1])
        after = body[:start] + dumped + body[stop:]
    else:
        member = json.dumps(keys[found]) + ": " + dumped
        if members:
            last = members[-1][3]
            after = (
                body[:last]
                + ","
                + (" " if lead is None else eol + lead)
                + member
                + body[last:]
            )
        else:
            after = (
                body[: at + 1] + eol + str(lead) + member + eol + outer + body[close:]
            )
    if json_load(path, after) != want:
        raise Refused(f"{path} is laid out in a way this cannot change safely")
    return after


def json_append(path: str, text: str, keys: list[str], item: object) -> str:
    """The text with `item` at the end of the list at `keys`, which holds one or more."""
    before = json_load(path, text)
    start = next(m[2] for m in _find(text, keys)[1] if m[0] == keys[-1])
    first = i = _SPACE.match(text, start + 1).end()
    while True:
        stop = _DECODER.raw_decode(text, i)[1]
        i = _SPACE.match(text, stop).end()
        if text[i] == "]":
            break
        i = _SPACE.match(text, i + 1).end()
    lead, outer = _indent(text, first), _indent(text, i) or ""
    unit = lead[len(outer) :] if lead and lead.startswith(outer) else ""
    eol = newline(text) + (lead or "")
    gap = " " if lead is None else eol
    dumped = _dump(item, None if lead is None else unit or "  ", eol)
    after = f"{text[:stop]},{gap}{dumped}{text[stop:]}"
    if json_load(path, after) != _with(before, keys, [*at(before, keys), item]):
        raise Refused(f"{path} is laid out in a way this cannot change safely")
    return after


def json_raw(path: str, text: str | None, keys: list[str]) -> str | None:
    """The entry's own text, or None when it is not there."""
    if not json_load(path, text):
        return None
    _, members, _, found = _find(text or "", keys)
    return (
        next(((text or "")[m[2] : m[3]] for m in members if m[0] == keys[-1]), None)
        if found == len(keys)
        else None
    )


def json_remove(path: str, text: str, keys: list[str], prune: bool) -> str:
    """The text without the entry at `keys`; `prune` also takes out the object it leaves empty."""
    before = json_load(path, text)
    _, members, close, found = _find(text, keys)
    if found < len(keys):
        return text
    here = next(i for i, m in enumerate(members) if m[0] == keys[-1])
    if len(members) == 1:
        if prune and len(keys) > 1:
            return json_remove(path, text, keys[:-1], prune)
        after = text[: _find(text, keys)[0] + 1] + text[close:]
    elif here:
        after = text[: members[here - 1][3]] + text[members[here][3] :]
    else:
        after = text[: members[0][1]] + text[members[1][1] :]
    if json_load(path, after) != _without(before, keys, False):
        raise Refused(f"{path} is laid out in a way this cannot change safely")
    return after


def json_restore(path: str, text: str, keys: list[str], raw: str) -> str:
    """The text with the entry's earlier text back in its place."""
    _, members, _, found = _find(text, keys)
    if found < len(keys):
        return text
    start, stop = next((m[2], m[3]) for m in members if m[0] == keys[-1])
    after = text[:start] + raw + text[stop:]
    if json_load(path, after) != _with(json_load(path, text), keys, json.loads(raw)):
        raise Refused(f"{path} is laid out in a way this cannot change safely")
    return after


def at(doc: dict, keys: list[str]) -> object:
    """What the parsed settings hold at `keys`; an empty object when nothing is there."""
    for key in keys:
        doc = doc.get(key, {}) if isinstance(doc, dict) else {}
    return doc
