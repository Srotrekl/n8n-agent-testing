"""Blocks n8n workflow exports that contain secrets or non-fictional e-mail addresses.

Usage: python scripts/check_workflow_export.py [file ...]   (default: workflows/*.json)
Findings name the location only; the offending value is never printed.
This is a heuristic based on names and known value shapes, not a proof that a file is clean.
"""

import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Matched as substrings of a name stripped to letters and digits: "X-API-Key" -> "xapikey".
SECRET_NAME_PARTS = ("apikey", "token", "secret", "password", "authorization", "privatekey")
# Secret only as a request parameter; as an n8n field "appId" is usually a plain identifier.
SECRET_PARAMETER_NAMES = {"appid"}
SECRET_VALUES = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}|\bBearer\s+[A-Za-z0-9._-]{8,}")

# ?name=value, &name=value, or name=value at the start of a form-encoded text.
QUERY_PARAMETER = re.compile(
    r"(?:^|[?&])(?P<name>[A-Za-z0-9_.-]+)="
    r"(?P<value>[^=&#\s\"'`{}$<>][^&#\s\"'`{}$<>]*)"
)
# name: "value" or name = 'value' inside JSON or code kept in a string. The value sits in a
# lookahead so that an assignment nested in another quoted value is still found.
QUOTED_ASSIGNMENT = re.compile(
    r"(?<![A-Za-z0-9_-])(?P<name>[A-Za-z0-9_-]+)[\"'`]?\]?\s*(?P<separator>[:=])\s*"
    r"(?=(?P<quote>[\"'`])(?P<value>(?:(?!(?P=quote))[^\n])+)(?P=quote))"
)

# The top-level domain must be letters (or punycode), so "package@1.2.3" is not an address.
# Matching starts at "@", which keeps long strings (binary pinData) fast.
EMAIL = re.compile(
    r"(?<=[A-Za-z0-9._%+-])@((?:[A-Za-z0-9-]+\.)+(?:xn--[A-Za-z0-9-]+|[A-Za-z]{2,}))"
)
IMAGE_EXTENSIONS = {"gif", "jpeg", "jpg", "png", "svg", "webp"}  # "logo@2x.png"
RESERVED_TLDS = {"example", "invalid", "localhost", "test"}  # RFC 2606
RESERVED_DOMAINS = ("example.com", "example.net", "example.org")  # RFC 2606, with subdomains
PROJECT_DOMAINS = {"example.cz"}  # allowed by the project rules, exact match only


def _is_literal(value: object) -> bool:
    """A non-empty string typed into the workflow (n8n expressions '=...{{ }}' are not)."""
    if not isinstance(value, str) or not value:
        return False
    return not (value.startswith("=") and "{{" in value)


def _normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _is_secret(name: str, value: object, *, parameter: bool) -> bool:
    """True if a literal value is stored under a name that suggests a secret."""
    if not _is_literal(value):
        return False
    plain = _normalize(name)
    if parameter and plain in SECRET_PARAMETER_NAMES:
        return True
    parts = [part for part in SECRET_NAME_PARTS if part in plain]
    if parts == ["token"] and str(value).isdigit():
        return False  # token counts such as maxTokens "200"
    return bool(parts)


def _has_inline_secret(text: str) -> bool:
    """True if JSON, code or a URL kept inside a string assigns a literal secret."""
    for match in QUERY_PARAMETER.finditer(text):
        if _is_secret(match["name"], match["value"], parameter=True):
            return True
    for match in QUOTED_ASSIGNMENT.finditer(text):
        # '$json.token : "none"' is the middle of a ternary operator, not an assignment
        if match["separator"] == ":" and text[: match.start()].endswith("."):
            continue
        value = match["value"]
        if "{{" in value or "${" in value:
            continue  # filled in at run time
        if _is_secret(match["name"], value, parameter=True):
            return True
    return False


def _is_real_looking_domain(domain: str) -> bool:
    tld = domain.rsplit(".", 1)[-1]
    if tld in IMAGE_EXTENSIONS or tld in RESERVED_TLDS or domain in PROJECT_DOMAINS:
        return False
    return not any(domain == r or domain.endswith(f".{r}") for r in RESERVED_DOMAINS)


def _scan_text(text: str) -> Iterator[str]:
    if SECRET_VALUES.search(text):
        yield "value looks like an API key or token"
    if _has_inline_secret(text):
        yield "literal secret written inside a text value"
    for domain in EMAIL.findall(text):
        if _is_real_looking_domain(domain.lower()):
            yield "e-mail outside the fictional domains"


def _walk(node: object, location: str) -> Iterator[str]:
    if isinstance(node, dict):
        # n8n stores headers, query parameters and Set fields as {"name": ..., "value": ...}
        name = node.get("name")
        if isinstance(name, str) and _is_secret(name, node.get("value"), parameter=True):
            is_header = "authorization" in _normalize(name)
            kind = "Authorization header" if is_header else "value for a secret name"
            yield f"{location}.value: literal {kind}"
        for key, value in node.items():
            key_problems = list(_scan_text(key))
            # a key that is itself a problem must not appear in the output
            child = f"{location}.<hidden key>" if key_problems else f"{location}.{key}"
            for problem in key_problems:
                yield f"{child}: {problem}"
            if _is_secret(key, value, parameter=False):
                yield f"{child}: literal value in a secret field"
            yield from _walk(value, child)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from _walk(item, f"{location}[{index}]")
    elif isinstance(node, str):
        for problem in _scan_text(node):
            yield f"{location}: {problem}"


def find_problems(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"not a readable JSON file ({type(exc).__name__})"]
    return list(_walk(data, "$"))


def main(arguments: list[str]) -> int:
    paths = [Path(a) for a in arguments] or sorted((ROOT / "workflows").glob("*.json"))
    failed = False
    for path in paths:
        problems = find_problems(path)
        failed = failed or bool(problems)
        for problem in problems:
            sys.stdout.write(f"FAIL {path}: {problem}\n")
        if not problems:
            sys.stdout.write(f"OK   {path}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
