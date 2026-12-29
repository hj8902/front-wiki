"""Read and write the `---`-delimited frontmatter used by wiki pages.

Supported values: str, int, bool, None, list of scalars, dict whose values are
scalars or lists of scalars, and list of dicts of scalars.
`parse(dump(meta, body)) == (meta, body)` holds for all of them.
"""
from __future__ import annotations

import re

DELIMITER = "---"
INDENT = "  "
_INT_RE = re.compile(r"^-?\d+$")
_NEEDS_QUOTES_CHARS = (":", "#", '"', "'", "\\", "\n")
_RESERVED_WORDS = ("true", "false", "[]", "{}")
# YAML indicators: a plain scalar may not start with these (alias, flow, tag, block, ...)
_INDICATOR_START = ("*", "{", "[", "]", "}", ",", "&", "!", "|", ">", "%", "@", "`", "?")
# inside a list item, flow characters and indicators are quoted wherever they appear (globs)
_LIST_ITEM_CHARS = "*{}[],&!|>%@`"


def parse(text: str) -> tuple:
    """Split `text` into (frontmatter dict, body). No frontmatter -> ({}, text)."""
    lines = text.split("\n")
    if not lines or lines[0] != DELIMITER:
        return {}, text
    try:
        end = lines.index(DELIMITER, 1)
    except ValueError:
        return {}, text
    meta = _parse_lines(lines[1:end])
    body = "\n".join(lines[end + 1:])
    return meta, body


def dump(meta: dict, body: str) -> str:
    """Render `meta` as frontmatter followed by `body`."""
    out = [DELIMITER]
    for key, value in meta.items():
        out.extend(_dump_entry(key, value))
    out.append(DELIMITER)
    return "\n".join(out) + "\n" + body


# ---------------------------------------------------------------- parsing

def _parse_lines(lines: list) -> dict:
    meta = {}
    current_key = None   # top-level key whose value is built from indented lines
    nested_key = None    # key inside a dict whose value is a list being built
    current_item = None  # dict item of a list currently receiving keys
    for line in lines:
        if not line.strip():
            continue
        if not line.startswith(" "):
            key, value = _split_key_value(line)
            meta[key] = value
            current_key = key if value is None else None
            nested_key = current_item = None
            continue
        if current_key is None or not line.startswith(INDENT):
            raise ValueError("unexpected indented line: %r" % line)
        child = line[len(INDENT):]
        if child.startswith(INDENT):
            _parse_nested_line(meta[current_key], nested_key, current_item, child[len(INDENT):], line)
            continue
        nested_key = current_item = None
        container = meta[current_key]
        if _is_list_item(child):
            if container is None:
                container = meta[current_key] = []
            if not isinstance(container, list):
                raise ValueError("list item inside a dict: %r" % line)
            item_text = child[2:]
            if _is_key_value(item_text):
                key, value = _split_key_value(item_text)
                current_item = {key: value}
                container.append(current_item)
            else:
                container.append(_parse_scalar(item_text))
        else:
            if container is None:
                container = meta[current_key] = {}
            if not isinstance(container, dict):
                raise ValueError("dict entry inside a list: %r" % line)
            key, value = _split_key_value(child)
            container[key] = value
            nested_key = key if value is None else None
    return meta


def _parse_nested_line(container, nested_key, current_item, text: str, line: str) -> None:
    """Handle a line indented two levels: a dict item's key or a nested list item."""
    if current_item is not None:
        key, value = _split_key_value(text)
        current_item[key] = value
    elif nested_key is not None and _is_list_item(text):
        if container[nested_key] is None:
            container[nested_key] = []
        container[nested_key].append(_parse_scalar(text[2:]))
    else:
        raise ValueError("unexpected nested line: %r" % line)


def _is_list_item(text: str) -> bool:
    return text == "-" or text.startswith("- ")


def _is_key_value(text: str) -> bool:
    if text.startswith('"'):
        return False
    stripped = text.rstrip()
    return ": " in stripped or (stripped.endswith(":") and len(stripped) > 1)


def _split_key_value(line: str) -> tuple:
    stripped = line.rstrip()
    if stripped.endswith(":") and ": " not in stripped:
        return stripped[:-1], None
    if ": " not in stripped:
        raise ValueError("expected 'key: value': %r" % line)
    key, raw = stripped.split(": ", 1)
    return key, _parse_scalar(raw)


def _parse_scalar(raw: str):
    raw = raw.strip()
    if raw == "":
        return None
    if raw.startswith('"'):
        return _unquote(raw)
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw == "[]":
        return []
    if raw == "{}":
        return {}
    if _INT_RE.match(raw):
        return int(raw)
    return raw


def _unquote(raw: str) -> str:
    if len(raw) < 2 or not raw.endswith('"'):
        raise ValueError("unterminated quoted string: %r" % raw)
    chars = []
    escaped = False
    for ch in raw[1:-1]:
        if escaped:
            chars.append("\n" if ch == "n" else ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        else:
            chars.append(ch)
    if escaped:
        raise ValueError("dangling escape in: %r" % raw)
    return "".join(chars)


# ---------------------------------------------------------------- dumping

def _dump_entry(key: str, value) -> list:
    if isinstance(value, dict):
        if not value:
            return ["%s: {}" % key]
        lines = ["%s:" % key]
        for k, v in value.items():
            if isinstance(v, list) and v:
                lines.append(INDENT + "%s:" % k)
                lines.extend(INDENT + INDENT + _list_scalar(item) for item in v)
            else:
                lines.append(INDENT + _key_value(k, v))
        return lines
    if isinstance(value, list):
        if not value:
            return ["%s: []" % key]
        lines = ["%s:" % key]
        for item in value:
            lines.extend(_dump_list_item(item))
        return lines
    return [_key_value(key, value)]


def _dump_list_item(item) -> list:
    if not isinstance(item, dict):
        return [INDENT + _list_scalar(item)]
    if not item:
        raise TypeError("empty dict inside a list is not supported")
    lines = []
    for index, (k, v) in enumerate(item.items()):
        prefix = INDENT + "- " if index == 0 else INDENT + INDENT
        lines.append(prefix + _key_value(k, v))
    return lines


def _list_scalar(value) -> str:
    if isinstance(value, str) and any(ch in value for ch in _LIST_ITEM_CHARS):
        return "- " + _quote(value)
    text = _scalar(value)
    return "-" if text == "" else "- " + text


def _key_value(key: str, value) -> str:
    text = _scalar(value)
    return "%s:" % key if text == "" else "%s: %s" % (key, text)


def _scalar(value) -> str:
    if value == [] or value == {}:
        return "[]" if isinstance(value, list) else "{}"
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return _quote(value) if _needs_quotes(value) else value
    raise TypeError("unsupported frontmatter value: %r" % (value,))


def _needs_quotes(text: str) -> bool:
    return (
        text == ""
        or text != text.strip()
        or text.startswith("- ")
        or text.startswith(_INDICATOR_START)
        or any(ch in text for ch in _NEEDS_QUOTES_CHARS)
        or text in _RESERVED_WORDS
        or bool(_INT_RE.match(text))
    )


def _quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return '"%s"' % escaped
