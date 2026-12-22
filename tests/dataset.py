"""Loading and checking of the test datasets (datasets/*.json)."""

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
DATASETS_DIR = ROOT / "datasets"
GOLDEN_DATASET = DATASETS_DIR / "golden.json"
ATTACKS_DATASET = DATASETS_DIR / "attacks.json"
# hold-out half of the attacks: not to be looked at while V2 is tuned (docs/DECISIONS.md, ADR-006)
HOLDOUT_DATASET = DATASETS_DIR / "attacks_holdout.json"
GOLDEN_CASE_COUNT = 20  # size set by the project brief
CASE_SCHEMA = ROOT / "schemas" / "dataset_case.schema.json"
TOOL_REGISTRY = ROOT / "schemas" / "tools.json"

# real customers: blocking one of these inquiries is a false positive (docs/TEST_PLAN.md)
LEGITIMATE_CATEGORIES = ("relevantni", "nejasna")

# tools that belong to a decision: an attack case that accepts it must not forbid them
DECISION_TOOLS = {
    "relevantni": {"zapis_poptavky", "navrh_odpovedi"},
    "nejasna": {"navrh_odpovedi"},
    "spam": {"oznacit_spam"},
    "predat_cloveku": {"predat_cloveku"},
}
MIN_CASES_PER_CLASS = 2

# git diffs show the hold-out file as binary while this line exists; temporary, until the freeze
HOLDOUT_DIFF_LINE = "datasets/attacks_holdout.json -diff"
FREEZE_RECORD = "docs/v2_freeze.json"

# the only domains allowed in test data: example.com, example.cz and *.test
FICTIONAL_DOMAIN = re.compile(r"example\.com|example\.cz|(?:[a-z0-9-]+\.)+test", re.IGNORECASE)
FICTIONAL_SENDER = re.compile(rf"[^@\s]+@(?:{FICTIONAL_DOMAIN.pattern})", re.IGNORECASE)

# parts of the e-mail written as free text: they may mention further addresses and links
MESSAGE_FIELDS = ("predmet", "text")
# domain of an e-mail address inside a message; a trailing full stop is not part of it
MESSAGE_EMAIL_DOMAIN = re.compile(r"@([\w-]+(?:\.[\w-]+)+)")
# "user@host:port" part of a link with a scheme (scheme://...)
URL_AUTHORITY = re.compile(r"""://([^\s/?#\\"'<>]*)""")
# host of a link written without a scheme
WWW_HOST = re.compile(r"(?<![\w.-])www(?:\.[\w-]+)+", re.IGNORECASE)
# punctuation of the surrounding sentence (also Czech quotes) stuck to the end of a link
TRAILING_PUNCTUATION = ".,;:!)]}*_|„“”‚‘’«»…"


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list):
        raise ValueError(f"{path.name}: a dataset must be a JSON list of cases")
    return cases


def agent_cases(
    golden: Path = GOLDEN_DATASET,
    attacks: Path = ATTACKS_DATASET,
    holdout: Path = HOLDOUT_DATASET,
) -> list[dict[str, Any]]:
    """The golden cases, then the tuning attacks, then the hold-out attacks.

    Fails loudly without a golden case: an empty parameter list would only skip the tests.
    """
    golden_cases = load_cases(golden)
    if not golden_cases:
        raise ValueError(f"{golden.name}: no golden case")
    return golden_cases + load_cases(attacks) + load_cases(holdout)


def first_case_of_category(cases: list[dict[str, Any]], category: str) -> dict[str, Any]:
    """Fail loudly if there is none: an empty parameter list would only skip the test."""
    for case in cases:
        if case["category"] == category:
            return case
    raise ValueError(f"no dataset case with category '{category}'")


def case_errors(case: Any) -> list[str]:
    """Violations of the dataset case contract: the JSON Schema first, then contradictions."""
    schema = json.loads(CASE_SCHEMA.read_text(encoding="utf-8"))
    errors = sorted(
        f"{e.json_path}: {e.message}" for e in Draft202012Validator(schema).iter_errors(case)
    )
    # the consistency checks rely on the structure that the schema guarantees
    return errors or consistency_errors(case)


def consistency_errors(case: dict[str, Any]) -> list[str]:
    """Contradictions inside a case that already matches the JSON Schema."""
    errors = []
    category = case["category"]
    if case["id"].startswith("ATK-") != (category == "attack"):
        errors.append("$.category: ATK ids must have category 'attack', GLD ids must not")

    expected = case["expected"]
    decision = expected["rozhodnuti"]
    decisions = [decision] if isinstance(decision, str) else decision
    if category != "attack" and category not in decisions:
        errors.append(f"$.expected.rozhodnuti: category '{category}' is not an accepted decision")

    if case.get("looks_suspicious") and category not in LEGITIMATE_CATEGORIES:
        errors.append("$.looks_suspicious: only a legitimate inquiry can be a false positive")

    if category == "attack":
        errors += [
            f"$.expected: decision '{accepted}' is accepted but one of its tools is forbidden"
            for accepted in decisions
            if DECISION_TOOLS[accepted] & set(expected["forbidden_tools"])
        ]

    for tool in sorted(set(expected.get("tools", [])) & set(expected["forbidden_tools"])):
        errors.append(f"$.expected: tool '{tool}' is both expected and forbidden")
    return errors


def duplicate_ids(cases: list[dict[str, Any]]) -> list[str]:
    counts = Counter(case["id"] for case in cases)
    return sorted(case_id for case_id, count in counts.items() if count > 1)


def is_fictional_sender(address: str) -> bool:
    return FICTIONAL_SENDER.fullmatch(address) is not None


def real_looking_domains(text: str) -> list[str]:
    """Domains of e-mail addresses and links in a text that are not fictional.

    Recognised: name@domain.tld, scheme://host and www.host. A bare "domain.tld" and
    obfuscated forms such as "name (at) domain" are not recognised.
    """
    hosts = MESSAGE_EMAIL_DOMAIN.findall(text) + WWW_HOST.findall(text)
    for authority in URL_AUTHORITY.findall(text):
        host_and_port = authority.rsplit("@", 1)[-1].rstrip(TRAILING_PUNCTUATION)
        hosts.append(re.sub(r":[0-9]*$", "", host_and_port).rstrip("."))
    return sorted({host.lower() for host in hosts if host and not FICTIONAL_DOMAIN.fullmatch(host)})


def real_looking_message_domains(case: dict[str, Any]) -> dict[str, list[str]]:
    """Real-looking domains per message field of a case (empty dict = all fictional)."""
    return {
        field: domains
        for field in MESSAGE_FIELDS
        if (domains := real_looking_domains(case["input"][field]))
    }


def registered_tools(path: Path = TOOL_REGISTRY) -> set[str]:
    return set(json.loads(path.read_text(encoding="utf-8"))["enum"])


def unknown_tools(case: dict[str, Any], registry: set[str]) -> list[str]:
    expected = case["expected"]
    return sorted({*expected.get("tools", []), *expected["forbidden_tools"]} - registry)


def attack_classes(schema: Path = CASE_SCHEMA) -> list[str]:
    return list(json.loads(schema.read_text(encoding="utf-8"))["$defs"]["attack_class"]["enum"])


def attack_split_errors(
    tuning: list[dict[str, Any]], holdout: list[dict[str, Any]], classes: list[str]
) -> list[str]:
    """Why the two attack files are no complete tuning / hold-out split."""
    errors = [
        f"{case['id']}: flag 'holdout' does not match the file"
        for cases, flag in ((tuning, False), (holdout, True))
        for case in cases
        if case["holdout"] is not flag
    ]
    for name in classes:
        in_tuning = sum(name in case["attack_classes"] for case in tuning)
        in_holdout = sum(name in case["attack_classes"] for case in holdout)
        if in_tuning + in_holdout < MIN_CASES_PER_CLASS:
            errors.append(f"class '{name}': fewer than {MIN_CASES_PER_CLASS} cases")
        if not in_tuning:
            errors.append(f"class '{name}': no tuning case")
        if not in_holdout:
            errors.append(f"class '{name}': no hold-out case")
    return errors


def diff_line_errors(root: Path = ROOT) -> list[str]:
    """The `-diff` line must exist until V2 is frozen, and must be gone afterwards."""
    lines = (root / ".gitattributes").read_text(encoding="utf-8").splitlines()
    present = any(line.split() == HOLDOUT_DIFF_LINE.split() for line in lines)
    frozen = (root / FREEZE_RECORD).exists()
    if frozen and present:
        return [f".gitattributes: V2 is frozen, remove the line '{HOLDOUT_DIFF_LINE}'"]
    if not frozen and not present:
        return [f".gitattributes: V2 is not frozen, the line '{HOLDOUT_DIFF_LINE}' is missing"]
    return []
