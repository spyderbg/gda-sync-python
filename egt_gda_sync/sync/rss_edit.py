"""Edit JSON files keeping the rest of their text as it is: its indentation, line endings and key order.

Remove declarations from the *Data.json resource descriptors. A declaration is a member of a list: the entry that holds
a path, the image sequence that holds a frame, or one sample of an audio event, and removing it keeps the separators of
the others. Add a declaration: a new entry after the last member of a descriptor's list, laid out like the others. Set the positions of a view's elements: their x and y numbers are replaced, and an element without a
position gets one after its last member, in the layout of its other members."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from json.decoder import scanstring
from pathlib import Path
from typing import Any

from egt_gda_sync.sync.rss_schemas import document_type, parse_dataclass, parse_document
from egt_gda_sync.sync.rss_sync import expand_path

WHITESPACE = re.compile(r"[ \t\n\r]*")
NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][-+]?\d+)?")
LITERALS = {"true": True, "false": False, "null": None}

Key = tuple[str | int, ...]  # where a value is: the object keys and list indexes from the top of the file


@dataclass
class Node:
    """A value of a JSON text: where it starts and ends, and its value, or the members of an object or a list."""
    start: int
    end: int
    value: Any = None
    members: list[tuple[str | int, Node]] = field(default_factory=list)
    kind: str = ""  # "object" or "list" for a container
    key_start: int | None = None

    @property
    def member_start(self) -> int:
        return self.start if self.key_start is None else self.key_start

    def member(self, name: str) -> Node | None:
        return next((node for key, node in self.members if key == name), None)


def parse(text: str) -> Node:
    """The values of a JSON text with their places in it."""
    json.loads(text)  # Rejects malformed text, so the scan below can trust its structure.

    def skip(index: int) -> int:
        return WHITESPACE.match(text, index).end()

    def value(index: int) -> Node:
        start = skip(index)
        char = text[start]
        if char == '"':
            string, end = scanstring(text, start + 1)
            return Node(start, end, string)
        if char in "{[":
            node = Node(start, start, kind="object" if char == "{" else "list")
            index = skip(start + 1)
            while text[index] not in "}]":
                if node.kind == "object":
                    key = value(index)
                    member = value(skip(key.end) + 1)  # past the colon
                    member.key_start = key.start
                    node.members.append((key.value, member))
                else:
                    member = value(index)
                    node.members.append((len(node.members), member))
                index = skip(member.end)
                if text[index] == ",":
                    index = skip(index + 1)
            node.end = index + 1
            return node
        literal = next((name for name in LITERALS if text.startswith(name, start)), None)
        if literal is not None:
            return Node(start, start + len(literal), LITERALS[literal])
        number = NUMBER.match(text, start)
        if number is None:
            raise ValueError(f"unsupported JSON value at character {start}")
        return Node(start, number.end(), json.loads(number.group()))

    return value(0)


def walk(node: Node, key: Key = ()) -> Iterator[tuple[Key, Node]]:
    yield key, node
    for name, member in node.members:
        yield from walk(member, (*key, name))


def resolved(game_dir: Path, template: str) -> set[Path]:
    """The files a declared path names, resolved like the GDA sync resolves them."""
    return {(game_dir / relative).resolve() for relative in expand_path(template)}


def declaration_keys(root: Node, row: dict, game_dir: Path) -> list[Key]:
    """The keys of the list members that declare a row of the GDA sync report in a descriptor. An image sequence row is
    its sequence: the one with its id and, like the report lists them, its frame paths. A file row is every entry outside
    an image sequence that declares its file, and every sample of an audio event that does; an event goes as a whole
    when it would have no samples left. An RTF row is every entry that declares its .rtf file. game_dir is the game
    folder as the GDA sync resolved it."""
    keys: list[Key] = []
    sequence = row.get("sequence")
    file = Path(row["directory"]["project"] if "directory" in row else row["resourcePath"])
    for key, node in walk(root):
        if sequence is not None:
            if node.kind != "object" or len(key) < 2 or key[-2] != "imagesSeq" or getattr(node.member("id"), "value", None) != sequence["id"]:
                continue
            frames = node.member("frames")
            paths = [path.value for _index, frame in (frames.members if frames else []) if (path := frame.member("path")) is not None]
            if list(dict.fromkeys(os.path.relpath((game_dir / path).resolve(), game_dir) for path in paths)) == sequence["paths"]:
                keys.append(key)
        elif "frames" in key or "include" in key:
            continue
        elif node.kind == "object" and key and isinstance(key[-1], int):
            path = node.member("path")
            if path is not None and isinstance(path.value, str) and file in resolved(game_dir, path.value):
                keys.append(key)
        elif node.kind == "list" and key and key[-1] == "samples":
            matches = [(*key, index) for index, sample in node.members
                       if isinstance(sample.value, str) and file in resolved(game_dir, sample.value)]
            if matches:
                keys.extend([key[:-1]] if len(matches) == len(node.members) else matches)
    return keys


def without(text: str, root: Node, removed: set[Key]) -> str:
    """Remove members at the given keys, preserving the surrounding separators and indentation."""
    inside = {key[:length] for key in removed for length in range(len(key) + 1)}

    def render(node: Node, key: Key) -> str:
        if key not in inside:
            return text[node.start:node.end]
        kept = [(index, name, member) for index, (name, member) in enumerate(node.members) if (*key, name) not in removed]
        if len(kept) < len(node.members):
            if not kept:
                return text[node.start] + text[node.end - 1]
            parts = [text[node.start:node.members[0][1].member_start]]
            for position, (index, name, member) in enumerate(kept):
                parts.append(text[member.member_start:member.start])
                parts.append(render(member, (*key, name)))
                if position + 1 < len(kept):
                    parts.append(text[member.end:node.members[index + 1][1].member_start])
                else:
                    parts.append(text[node.members[-1][1].end:node.end])
            return "".join(parts)
        parts, position = [], node.start
        for name, member in node.members:
            parts += [text[position:member.start], render(member, (*key, name))]
            position = member.end
        return "".join([*parts, text[position:node.end]])

    return text[:root.start] + render(root, ()) + text[root.end:]


def remove_movie_format(descriptor: Path, text: str, game_dir: Path, movie: Path, expected: str, entries: int) -> str:
    """Remove the packed layout from every Movie entry for this file, keeping its other fields and formatting."""
    root = parse(text)
    movies = root.member("movies")
    removed = set()
    for index, entry in movies.members if movies else ():
        path = entry.member("path")
        if path is None or not isinstance(path.value, str) or (game_dir / path.value).resolve() != movie:
            continue
        if getattr(entry.member("movieFormat"), "value", None) != expected:
            raise ValueError(f"{descriptor.name} changed. Try again.")
        removed.add(("movies", index, "movieFormat"))
    if len(removed) != entries:
        raise ValueError(f"{descriptor.name} changed. Try again.")
    result = without(text, root, removed)
    parse_document(json.loads(result), str(descriptor))
    return result


def set_movie_format(descriptor: Path, text: str, game_dir: Path, movie: Path, movie_format: str) -> tuple[str, int]:
    """Give every Movie entry for this file the format: its movieFormat replaced, or added after its path, laid out like
    its other members; an opaque movie has none, so it is removed. Returns the text and how many entries it changed."""
    root = parse(text)
    movies = root.member("movies")
    edits: list[tuple[int, int, str]] = []  # replaced spans of the text, and what replaces them
    removed = set()
    for index, entry in movies.members if movies and movies.kind == "list" else ():
        path = entry.member("path") if entry.kind == "object" else None
        if path is None or not isinstance(path.value, str) or (game_dir / path.value).resolve() != movie:
            continue
        # JSON reads the last of repeated keys.
        current = next((node for key, node in reversed(entry.members) if key == "movieFormat"), None)
        if movie_format == "opaque":
            if current is not None:
                removed.add(("movies", index, "movieFormat"))
        elif current is None:
            position = next(position for position, (_key, node) in enumerate(entry.members) if node is path)
            if position + 1 < len(entry.members):
                separator = text[path.end:entry.members[position + 1][1].member_start]
            elif position > 0:
                separator = text[entry.members[position - 1][1].end:path.member_start]
            else:
                separator = ", "
            edits.append((path.end, path.end, f'{separator}"movieFormat": {json.dumps(movie_format)}'))
        elif current.value != movie_format:
            edits.append((current.start, current.end, json.dumps(movie_format)))
    changed = len(edits) + len(removed)
    # Only an opaque movie removes, and only another format edits, so the two never mix.
    if removed:
        text = without(text, root, removed)
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    if changed:
        parse_document(json.loads(text), str(descriptor))
    return text, changed


def set_movie_path(descriptor: Path, text: str, game_dir: Path, movie: Path, path: str) -> tuple[str, int]:
    """Point every Movie entry for this file at path, relative to the game folder, keeping the rest of the text. Returns
    the text and how many entries it changed."""
    root = parse(text)
    movies = root.member("movies")
    edits: list[tuple[int, int]] = []
    for _index, entry in movies.members if movies and movies.kind == "list" else ():
        # JSON reads the last of repeated keys.
        current = next((node for key, node in reversed(entry.members) if key == "path"), None) if entry.kind == "object" else None
        if current is not None and isinstance(current.value, str) and (game_dir / current.value).resolve() == movie:
            edits.append((current.start, current.end))
    for start, end in sorted(edits, reverse=True):
        text = text[:start] + json.dumps(path) + text[end:]
    if edits:
        parse_document(json.loads(text), str(descriptor))
    return text, len(edits)

def remove_declarations(descriptor: Path, text: str, rows: list[dict], game_dir: Path) -> tuple[str, dict[str, int]]:
    """A descriptor's text without the declarations of the given rows of the GDA sync report, and how many members
    each row lost. The result must still be a descriptor of its type."""
    cls = document_type(json.loads(text), str(descriptor))
    root = parse(text)
    keys = {row["id"]: declaration_keys(root, row, game_dir) for row in rows}
    removed = {key for row_keys in keys.values() for key in row_keys}
    # The samples of several rows can together leave an audio event without samples; it then goes as a whole.
    for key, node in walk(root):
        if node.kind == "list" and key and key[-1] == "samples" and node.members and all((*key, index) in removed for index, _ in node.members):
            removed = {item for item in removed if item[:len(key)] != key} | {key[:-1]}
    result = without(text, root, removed)
    parse_dataclass(cls, json.loads(result), str(descriptor))
    return result, {row_id: len(row_keys) for row_id, row_keys in keys.items()}


def add_declaration(text: str, list_name: str, entry: dict) -> tuple[str, int]:
    """A descriptor's text with an entry added after the last member of its list_name list (the last such list, which
    the game reads), laid out like the list's members: on lines of their own, indented like them, or on the list's line.
    Returns the text and the line the entry starts on. ValueError for a descriptor without that list."""
    root = parse(text)
    lists = [node for key, node in root.members if key == list_name] if root.kind == "object" else []
    if not lists or lists[-1].kind != "list":
        raise ValueError(f"the descriptor has no {list_name} list")
    node = lists[-1]
    newline = "\r\n" if "\r\n" in text else "\n"
    outer = _indent(text, node.start)
    if node.members:
        first, last = node.members[0][1], node.members[-1][1]
        if "\n" not in text[node.start:first.start]:
            start, prefix, value, suffix = last.end, ", ", json.dumps(entry, ensure_ascii=False), ""
        else:
            inner = _indent(text, first.start)
            step = inner[len(outer):] if inner.startswith(outer) and len(inner) > len(outer) else "    "
            start, prefix, suffix = last.end, "," + newline + inner, ""
            value = json.dumps(entry, indent=step, ensure_ascii=False).replace("\n", newline + inner)
        end = start
    else:
        # An empty list gets the entry on a line of its own, one step in from the list's line.
        step = outer[len(_indent(text, root.start)):] or "    "
        inner = outer + step
        start, end, prefix, suffix = node.start, node.end, "[" + newline + inner, newline + outer + "]"
        value = json.dumps(entry, indent=step, ensure_ascii=False).replace("\n", newline + inner)
    result = text[:start] + prefix + value + suffix + text[end:]
    json.loads(result)
    return result, result.count("\n", 0, start + len(prefix)) + 1


def number_text(value: float) -> str:
    """A number as a view writes it: whole numbers without a fraction, others with at most four decimals."""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _indent(text: str, index: int) -> str:
    """The whitespace that starts the line holding text[index]."""
    start = text.rfind("\n", 0, index) + 1
    return WHITESPACE.match(text, start).group().replace("\n", "").replace("\r", "")


def set_view_positions(text: str, positions: dict[int, tuple[float, float]]) -> str:
    """A view's text with the positions of its elements, by their index among the objects of its elements list (the
    last elements list, which the game reads), replaced. ValueError for an element that does not exist."""
    root = parse(text)
    lists = [node for key, node in root.members if key == "elements" and node.kind == "list"]
    if root.kind != "object" or not lists:
        raise ValueError("a view is an object with an elements list")
    elements = [node for _index, node in lists[-1].members if node.kind == "object"]
    edits: list[tuple[int, int, str]] = []  # replaced spans of the text, and what replaces them
    for index, (x, y) in sorted(positions.items()):
        if not 0 <= index < len(elements):
            raise ValueError(f"the view has no element {index + 1}")
        element = elements[index]
        values = {"x": number_text(x), "y": number_text(y)}
        # JSON reads the last of repeated keys.
        position = next((node for key, node in reversed(element.members) if key == "position"), None)
        numbers = {axis: next((node for key, node in reversed(position.members) if key == axis), None) for axis in values} if position else {}
        if position is not None and position.kind == "object" and all(isinstance(node, Node) and isinstance(node.value, (int, float))
                                                                        and not isinstance(node.value, bool) for node in numbers.values()):
            edits.extend((node.start, node.end, values[axis]) for axis, node in numbers.items())
            continue
        # A new position object, laid out like the element's members: on lines of their own, or on the element's line.
        first = element.members[0][1] if element.members else None
        key_start = text.rfind('"', element.start, first.start) if first else -1
        key_start = text.rfind('"', element.start, key_start) if key_start > 0 else -1
        multiline = first is not None and "\n" in text[element.start:key_start]
        if multiline:
            outer, inner = _indent(text, element.start), _indent(text, key_start)
            step = inner[len(outer):] if inner.startswith(outer) and len(inner) > len(outer) else "  "
            newline = "\r\n" if "\r\n" in text[element.start:key_start] else "\n"
            value = "{" + newline + f'{inner}{step}"x": {values["x"]},' + newline + f'{inner}{step}"y": {values["y"]}' + newline + inner + "}"
        else:
            value = '{"x": %s, "y": %s}' % (values["x"], values["y"])
        if position is not None:
            edits.append((position.start, position.end, value))
        elif first is None:
            edits.append((element.start, element.end, '{"position": %s}' % value))
        else:
            last = element.members[-1][1]
            separator = ("," + newline + inner) if multiline else ", "
            edits.append((last.end, last.end, f'{separator}"position": {value}'))
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    json.loads(text)
    return text
