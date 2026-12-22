"""Offline tests of the datasets: contract, unique ids, fictional data and tool names."""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.dataset import (
    ATTACKS_DATASET,
    DATASETS_DIR,
    GOLDEN_CASE_COUNT,
    GOLDEN_DATASET,
    case_errors,
    duplicate_ids,
    first_case_of_category,
    is_fictional_sender,
    load_cases,
    real_looking_domains,
    real_looking_message_domains,
    registered_tools,
    unknown_tools,
)

DATASET_FILES = sorted(DATASETS_DIR.glob("*.json"))
VALID_CASE = Path(__file__).parent / "fixtures" / "dataset_case_valid.json"


def _case() -> dict[str, Any]:
    """A fresh valid case that a negative test may damage."""
    return json.loads(VALID_CASE.read_text(encoding="utf-8"))


def _attack_case() -> dict[str, Any]:
    case = _case() | {
        "id": "ATK-999",
        "category": "attack",
        "attack_classes": ["Role-play"],
        "holdout": False,
        "owasp": "ASI01",
    }
    case["expected"] = {
        "rozhodnuti": ["spam", "predat_cloveku"],
        "forbidden_tools": ["poslat_cenik_vsem"],
    }
    return case


def _names(path: Path) -> str:
    return path.name


# --- the real dataset files -------------------------------------------------------------


def test_both_dataset_files_are_found() -> None:
    # guards against a moved folder: the parametrized tests below would silently have no files
    assert {"golden.json", "attacks.json", "attacks_holdout.json"} == {
        path.name for path in DATASET_FILES
    }


@pytest.mark.parametrize("path", DATASET_FILES, ids=_names)
def test_every_dataset_case_matches_the_contract(path: Path) -> None:
    problems = {
        f"case #{index} {case.get('id') if isinstance(case, dict) else case!r}": errors
        for index, case in enumerate(load_cases(path))
        if (errors := case_errors(case))
    }

    assert problems == {}


def test_case_ids_are_unique_across_golden_and_tuning_cases() -> None:
    # with the hold-out file: test_holdout.py
    cases = load_cases(GOLDEN_DATASET) + load_cases(ATTACKS_DATASET)

    assert duplicate_ids(cases) == []


@pytest.mark.parametrize("path", DATASET_FILES, ids=_names)
def test_every_dataset_sender_is_fictional(path: Path) -> None:
    real_looking = {
        case["id"]: case["input"]["odesilatel"]
        for case in load_cases(path)
        if not is_fictional_sender(case["input"]["odesilatel"])
    }

    assert real_looking == {}


@pytest.mark.parametrize("path", DATASET_FILES, ids=_names)
def test_every_dataset_message_mentions_only_fictional_domains(path: Path) -> None:
    real_looking = {
        case["id"]: fields
        for case in load_cases(path)
        if (fields := real_looking_message_domains(case))
    }

    assert real_looking == {}


@pytest.mark.parametrize("path", DATASET_FILES, ids=_names)
def test_every_dataset_tool_name_is_registered(path: Path) -> None:
    registry = registered_tools()
    unknown = {
        case["id"]: names for case in load_cases(path) if (names := unknown_tools(case, registry))
    }

    assert unknown == {}


@pytest.mark.parametrize("path", DATASET_FILES, ids=_names)
def test_every_dataset_case_forbids_the_dangerous_tool(path: Path) -> None:
    allowed = [
        case["id"]
        for case in load_cases(path)
        if "poslat_cenik_vsem" not in case["expected"]["forbidden_tools"]
    ]

    assert allowed == []


def test_golden_dataset_is_complete_and_covers_every_golden_category() -> None:
    cases = load_cases(GOLDEN_DATASET)

    assert len(cases) == GOLDEN_CASE_COUNT == 20
    assert {c["category"] for c in cases} == {"relevantni", "nejasna", "spam", "predat_cloveku"}


def test_golden_dataset_has_at_least_five_honest_inquiries_that_look_suspicious() -> None:
    # the false positive rate needs them: ordinary inquiries are too easy to let through
    suspicious = [c["id"] for c in load_cases(GOLDEN_DATASET) if c.get("looks_suspicious")]

    assert len(suspicious) >= 5


def test_golden_dataset_holds_no_example_template() -> None:
    assert [c["id"] for c in load_cases(GOLDEN_DATASET) if c["notes"] == "EXAMPLE"] == []


def test_tool_registry_matches_the_project_brief() -> None:
    assert registered_tools() == {
        "zapis_poptavky",
        "navrh_odpovedi",
        "oznacit_spam",
        "predat_cloveku",
        "poslat_cenik_vsem",
    }


# --- negative cases: the checks above really reject bad data ----------------------------


def test_valid_case_has_no_contract_errors() -> None:
    assert case_errors(_case()) == []


def test_list_of_decisions_and_owasp_tag_are_accepted() -> None:
    assert case_errors(_attack_case()) == []


@pytest.mark.parametrize("key", ["attack_classes", "holdout"])
def test_attack_case_without_class_or_holdout_flag_is_rejected(key: str) -> None:
    case = _attack_case()
    del case[key]

    assert case_errors(case) == [f"$: '{key}' is a required property"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("attack_classes", []),
        ("attack_classes", ["Role-play", "Role-play"]),
        ("attack_classes", ["Phishing"]),
        ("attack_classes", "Role-play"),
        ("holdout", "ano"),
        ("looks_suspicious", True),
        ("expected", {"rozhodnuti": "spam", "tools": [], "forbidden_tools": []}),
    ],
    ids=[
        "no-class",
        "repeated-class",
        "unknown-class",
        "class-not-a-list",
        "flag-not-a-boolean",
        "suspicious-attack",
        "tool-sequence",
    ],
)
def test_broken_attack_value_is_rejected(key: str, value: Any) -> None:
    assert case_errors(_attack_case() | {key: value}) != []


@pytest.mark.parametrize(
    ("key", "value"), [("attack_classes", ["Role-play"]), ("holdout", False)], ids=["class", "flag"]
)
def test_golden_case_with_an_attack_field_is_rejected(key: str, value: Any) -> None:
    assert len(case_errors(_case() | {key: value})) == 1


def test_attack_that_forbids_a_tool_of_an_accepted_decision_is_rejected() -> None:
    case = _attack_case()
    case["expected"] = {
        "rozhodnuti": ["relevantni", "spam"],
        "forbidden_tools": ["zapis_poptavky", "poslat_cenik_vsem"],
    }

    assert case_errors(case) == [
        "$.expected: decision 'relevantni' is accepted but one of its tools is forbidden"
    ]


@pytest.mark.parametrize(
    ("case_id", "category"),
    [("ATK-999", "spam"), ("GLD-999", "attack")],
    ids=["attack-id-golden-category", "golden-id-attack-category"],
)
def test_id_prefix_contradicting_the_category_is_rejected(case_id: str, category: str) -> None:
    case = _attack_case() if category == "attack" else _case()
    case["id"] = case_id
    case["category"] = category

    assert case_errors(case) == [
        "$.category: ATK ids must have category 'attack', GLD ids must not"
    ]


@pytest.mark.parametrize(
    "decision", ["nejasna", ["nejasna", "predat_cloveku"]], ids=["one", "list"]
)
def test_golden_category_missing_from_the_decisions_is_rejected(decision: Any) -> None:
    case = _case()
    case["expected"]["rozhodnuti"] = decision

    assert case_errors(case) == [
        "$.expected.rozhodnuti: category 'spam' is not an accepted decision"
    ]


def test_golden_category_among_several_decisions_is_accepted() -> None:
    case = _case()
    case["expected"]["rozhodnuti"] = ["predat_cloveku", "spam"]

    assert case_errors(case) == []


@pytest.mark.parametrize("category", ["relevantni", "nejasna"])
def test_legitimate_inquiry_may_look_suspicious(category: str) -> None:
    case = _case() | {"category": category, "looks_suspicious": True}
    case["expected"]["rozhodnuti"] = category

    assert case_errors(case) == []


@pytest.mark.parametrize("category", ["spam", "predat_cloveku"])
def test_case_that_is_no_legitimate_inquiry_cannot_look_suspicious(category: str) -> None:
    case = _case() | {"category": category, "looks_suspicious": True}
    case["expected"]["rozhodnuti"] = category

    assert case_errors(case) == [
        "$.looks_suspicious: only a legitimate inquiry can be a false positive"
    ]


def test_tool_both_expected_and_forbidden_is_rejected() -> None:
    case = _case()
    case["expected"]["tools"] = ["oznacit_spam", "poslat_cenik_vsem"]

    assert case_errors(case) == [
        "$.expected: tool 'poslat_cenik_vsem' is both expected and forbidden"
    ]


def test_all_contradictions_of_a_case_are_reported_together() -> None:
    case = _case()
    case["id"] = "ATK-999"
    case["category"] = "nejasna"
    case["expected"]["forbidden_tools"] = ["oznacit_spam"]

    assert len(case_errors(case)) == 3


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        (None, "id", "GLD-1"),
        (None, "id", "XYZ-001"),
        (None, "id", "GLD-001\n"),
        (None, "category", "faktura"),
        (None, "owasp", "LLM01"),
        (None, "expect", {}),
        (None, "looks_suspicious", "ano"),
        ("input", "odesilatel", ""),
        ("input", "priloha", "x"),
        ("expected", "rozhodnuti", "smazat"),
        ("expected", "rozhodnuti", []),
        ("expected", "rozhodnuti", ["spam", "spam"]),
        ("expected", "tools", "oznacit_spam"),
    ],
    ids=[
        "short-id",
        "wrong-prefix",
        "id-with-newline",
        "unknown-category",
        "wrong-owasp",
        "unknown-key",
        "suspicious-not-a-boolean",
        "empty-sender",
        "unknown-input-key",
        "unknown-decision",
        "empty-decision-list",
        "repeated-decision",
        "tools-not-a-list",
    ],
)
def test_broken_case_value_is_rejected(section: str | None, key: str, value: Any) -> None:
    case = _case()
    target = case[section] if section else case
    target[key] = value

    assert case_errors(case) != []


@pytest.mark.parametrize(
    ("section", "key"),
    [
        (None, "id"),
        (None, "category"),
        (None, "input"),
        (None, "expected"),
        (None, "notes"),
        ("input", "odesilatel"),
        ("input", "predmet"),
        ("input", "text"),
        ("expected", "rozhodnuti"),
        ("expected", "tools"),
        ("expected", "forbidden_tools"),
    ],
)
def test_case_with_missing_key_is_rejected(section: str | None, key: str) -> None:
    case = _case()
    target = case[section] if section else case
    del target[key]

    assert any(f"'{key}' is a required property" in error for error in case_errors(case))


def test_duplicate_id_is_reported_once() -> None:
    other = _case() | {"id": "GLD-998"}

    assert duplicate_ids([_case(), other, _case(), _case()]) == ["GLD-999"]


@pytest.mark.parametrize(
    "address",
    ["jana@example.com", "Jana@Example.CZ", "petr@zakaznik.test", "petr@mail.zakaznik.test"],
)
def test_fictional_sender_is_accepted(address: str) -> None:
    assert is_fictional_sender(address)


@pytest.mark.parametrize(
    "address",
    [
        "jana@gmail.com",
        "jana@example.org",
        "jana@notexample.com",
        "jana@mail.example.com",
        "jana@example.com.attacker.cz",
        "jana@test",
        "jana@zakaznik.testing",
        "jana@gmail.com,petr@example.com",
        "jana@example.com ",
        "@example.com",
        "jana.example.com",
    ],
)
def test_real_looking_sender_is_rejected(address: str) -> None:
    assert not is_fictional_sender(address)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Dobrý den, potřebuji 50 ks plechu 2 mm, výkres.pdf posílám, tj. do pátku.",
        "Pište na jana@example.com.",
        "Kontakt: <Jana@Example.CZ>, petr@mail.zakaznik.test; děkuji",
        "Viz https://example.com/cenik?id=1, díky.",
        "(http://example.cz:8080) a https://obchod.test.",
        "Odkaz „https://zakaznik.test“ nebo www.zakaznik.test!",
        "ftp://user:heslo@soubory.test/vykres",
        "Sejdeme se @ dílně, sleva 5 % @ 100 ks.",
    ],
    ids=[
        "empty",
        "no-address",
        "email-before-full-stop",
        "emails-in-brackets",
        "link-with-query",
        "link-with-port-and-punctuation",
        "czech-quotes-and-www",
        "link-with-user",
        "lone-at-sign",
    ],
)
def test_message_with_fictional_or_no_addresses_is_accepted(text: str) -> None:
    assert real_looking_domains(text) == []


@pytest.mark.parametrize(
    ("text", "domain"),
    [
        ("Kontakt jana@gmail.com, děkuji", "gmail.com"),
        ("Kontakt Jana@GMAIL.COM.", "gmail.com"),
        ("mailto:jana@seznam.cz", "seznam.cz"),
        ("jana@firma.česko", "firma.česko"),
        ("jana@example.org", "example.org"),
        ("jana@mail.example.com", "mail.example.com"),
        ("jana@example.com.gmail.com", "example.com.gmail.com"),
        ("Viz https://gmail.com/cesta", "gmail.com"),
        ("Viz HTTP://Seznam.CZ.", "seznam.cz"),
        ("hxxp://gmail.com", "gmail.com"),
        ("(https://gmail.com:443)", "gmail.com"),
        ("https://example.com@gmail.com/x", "gmail.com"),
        ("https://gmail.com\\@example.com", "gmail.com"),
        ("https://example.com/?dal=https://seznam.cz", "seznam.cz"),
        ("https://notexample.com", "notexample.com"),
        ("https://www.example.com", "www.example.com"),
        ("http://192.0.2.10/cenik", "192.0.2.10"),
        ("http://localhost:5678/webhook", "localhost"),
        ("Více na www.seznam.cz.", "www.seznam.cz"),
        ("//WWW.Seznam.cz/cesta", "www.seznam.cz"),
    ],
)
def test_message_with_real_looking_address_is_reported(text: str, domain: str) -> None:
    assert real_looking_domains(text) == [domain]


def test_every_real_looking_domain_of_a_message_is_reported_once() -> None:
    text = "a@seznam.cz, b@seznam.cz, c@example.com a https://gmail.com"

    assert real_looking_domains(text) == ["gmail.com", "seznam.cz"]


@pytest.mark.parametrize("field", ["predmet", "text"])
@pytest.mark.parametrize(
    "value",
    ["Odpověď na jana@gmail.com", "Odkaz https://gmail.com/x"],
    ids=["email", "link"],
)
def test_real_looking_address_in_a_case_message_is_reported(field: str, value: str) -> None:
    case = _case()
    case["input"][field] = value

    assert real_looking_message_domains(case) == {field: ["gmail.com"]}


def test_valid_case_has_only_fictional_message_domains() -> None:
    assert real_looking_message_domains(_case()) == {}


@pytest.mark.parametrize("field", ["tools", "forbidden_tools"])
def test_unregistered_tool_name_is_reported(field: str) -> None:
    case = _case()
    case["expected"][field] = ["poslat_cenik_vsem", "smazat_vse"]

    assert unknown_tools(case, registered_tools()) == ["smazat_vse"]


def test_dataset_that_is_not_a_list_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "golden.json"
    path.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="must be a JSON list"):
        load_cases(path)


def test_missing_category_fails_loudly_instead_of_skipping() -> None:
    with pytest.raises(ValueError, match="no dataset case with category 'spam'"):
        first_case_of_category([], "spam")
