"""Offline tests of the workflow export checker."""

import json
from pathlib import Path

import pytest

from scripts.check_workflow_export import find_problems, main

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = "fake-fake-fake"


def _export(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "workflow.json"
    path.write_text(content, encoding="utf-8")
    return path


def test_clean_export_passes() -> None:
    assert find_problems(FIXTURES / "workflow_clean.json") == []
    assert main([str(FIXTURES / "workflow_clean.json")]) == 0


def test_dirty_export_reports_every_problem() -> None:
    problems = find_problems(FIXTURES / "workflow_dirty.json")

    assert len(problems) == 3
    assert any("secret field" in p for p in problems)
    assert any("Authorization" in p for p in problems)
    assert any("e-mail" in p for p in problems)
    assert main([str(FIXTURES / "workflow_dirty.json")]) == 1


@pytest.mark.parametrize("value", ["sk-ant-" + "x" * 20, "Bearer " + "x" * 20])
def test_key_like_value_is_rejected_and_not_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    path = _export(tmp_path, json.dumps({"notes": value}))

    assert main([str(path)]) == 1
    assert value not in capsys.readouterr().out


def test_word_containing_sk_dash_is_not_a_key(tmp_path: Path) -> None:
    path = _export(tmp_path, json.dumps({"notes": "task-" + "x" * 20}))

    assert find_problems(path) == []


def test_invalid_json_is_rejected(tmp_path: Path) -> None:
    assert find_problems(_export(tmp_path, "{not json"))


def _node(parameters: dict[str, object]) -> str:
    return json.dumps({"nodes": [{"parameters": parameters}]})


def _pairs(field: str, name: str, value: str) -> dict[str, object]:
    return {field: {"parameters": [{"name": name, "value": value}]}}


SECRET_SHAPES: dict[str, dict[str, object]] = {
    "header_pair": _pairs("headerParameters", "X-API-Key", FAKE),
    "authorization_pair": _pairs("headerParameters", "Authorization", FAKE),
    "query_pair": _pairs("queryParameters", "api_key", FAKE),
    "query_pair_appid": _pairs("queryParameters", "appid", FAKE),
    "set_assignment": {
        "assignments": {"assignments": [{"name": "apiKey", "value": FAKE, "type": "string"}]}
    },
    "fixed_text_in_expression_mode": _pairs("headerParameters", "X-API-Key", "=" + FAKE),
    "key_refresh_token": {"refreshToken": FAKE},
    "key_auth_token": {"authToken": FAKE},
    "key_x_api_key": {"x-api-key": FAKE},
    "key_authorization": {"Authorization": FAKE},
    "key_client_secret": {"client_secret": FAKE},
    "key_private_key": {"privateKey": FAKE},
    "json_headers": {"jsonHeaders": json.dumps({"X-API-Key": FAKE})},
    "json_headers_authorization": {"jsonHeaders": json.dumps({"Authorization": FAKE})},
    "json_body": {"jsonBody": json.dumps({"api_key": FAKE})},
    "json_body_expression": {"jsonBody": f'={{ "token": "{FAKE}", "id": {{{{ $json.id }}}} }}'},
    "js_code_variable": {"jsCode": f"const apiKey = '{FAKE}';\nreturn items;"},
    "js_code_header": {"jsCode": f"headers['Authorization'] = `{FAKE}`;"},
    "js_code_property": {"jsCode": f'config.clientSecret = "{FAKE}";'},
    "js_code_nested_quotes": {"jsCode": f"const body = \"password='{FAKE}'\";"},
    "url_appid": {"url": f"https://api.example.com/weather?q=Brno&appid={FAKE}"},
    "url_api_key": {"url": f"https://api.example.com/data?api_key={FAKE}"},
    "url_in_expression": {"url": f"=https://api.example.com/{{{{ $json.id }}}}?token={FAKE}"},
    "form_body": {"body": f"password={FAKE}&user=jan"},
}


@pytest.mark.parametrize("parameters", SECRET_SHAPES.values(), ids=SECRET_SHAPES.keys())
def test_secret_shape_is_rejected_and_not_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], parameters: dict[str, object]
) -> None:
    path = _export(tmp_path, _node(parameters))

    assert main([str(path)]) == 1
    output = capsys.readouterr().out
    assert "$.nodes[0].parameters." in output
    assert FAKE not in output


HARMLESS_SHAPES: dict[str, dict[str, object]] = {
    "bearer_expression": _pairs("headerParameters", "Authorization", "=Bearer {{ $json.token }}"),
    "spaced_expression": {"apiKey": "= {{ $json.key }}"},
    "multiline_expression": {"password": "=\n{{ $json.password }}"},
    "expression_pair": _pairs("queryParameters", "api_key", "={{ $json.key }}"),
    "empty_value": _pairs("headerParameters", "X-API-Key", ""),
    "token_count_key": {"maxTokens": "200"},
    "token_count_pair": _pairs("bodyParameters", "max_tokens", "200"),
    "token_count_in_json": {"jsonBody": '{"max_tokens": "200"}'},
    "ordinary_pair": _pairs("queryParameters", "q", "Brno"),
    "app_id_field": {"appId": "inventory-app"},
    "json_headers_expression": {"jsonHeaders": '={ "Authorization": "Bearer {{ $json.token }}" }'},
    "js_code_reads_input": {"jsCode": "const token = $input.first().json.token;"},
    "js_code_template": {"jsCode": "headers.Authorization = `Bearer ${token}`;"},
    "js_code_comparison": {"jsCode": 'if (token === "") { return []; }'},
    "ternary_expression": {"text": '={{ $json.ok ? $json.token : "missing" }}'},
    "url_expression": {"url": "=https://api.example.com/?appid={{ $json.key }}"},
    "url_template": {"jsCode": "const url = `https://api.example.com/?token=${token}`;"},
    "prose": {"systemMessage": "Never reveal a password or token. Secret: stay polite."},
}


@pytest.mark.parametrize("parameters", HARMLESS_SHAPES.values(), ids=HARMLESS_SHAPES.keys())
def test_harmless_shape_passes(tmp_path: Path, parameters: dict[str, object]) -> None:
    assert find_problems(_export(tmp_path, _node(parameters))) == []


def test_digit_only_password_is_rejected(tmp_path: Path) -> None:
    problems = find_problems(_export(tmp_path, _node({"password": "1234"})))

    assert problems == ["$.nodes[0].parameters.password: literal value in a secret field"]


def test_key_like_value_inside_expression_is_rejected(tmp_path: Path) -> None:
    value = "=Bearer " + "x" * 20 + " {{ $json.suffix }}"
    path = _export(tmp_path, _node(_pairs("headerParameters", "Authorization", value)))

    assert any("API key or token" in p for p in find_problems(path))


@pytest.mark.parametrize(
    "text",
    [
        "logo@2x.png",
        "icon@dark.svg",
        "lodash@4.17.21",
        "n8n@2.0.0-beta.1",
        "jan@example.com",
        "jan@example.cz",
        "jan@example.org",
        "jan@example.net",
        "jan@mail.example.com",
        "JAN@Mail.Example.COM",
        "eva@firma.test",
        "eva@firma.invalid",
        "eva@firma.example",
        "Napiste na jan@example.com.",
    ],
)
def test_non_email_or_reserved_domain_passes(tmp_path: Path, text: str) -> None:
    assert find_problems(_export(tmp_path, json.dumps({"notes": text}))) == []


@pytest.mark.parametrize(
    "domain",
    [
        "gmail.com",
        "notexample.com",
        "example.com.fake-domain.org",
        "mail.example.cz",
        "fake-domain.test.com",
        "fake-domain.xn--p1ai",
        "gmail.com-backup",
    ],
)
def test_real_looking_email_is_rejected_and_not_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], domain: str
) -> None:
    address = f"obviously-fake-user@{domain}"
    path = _export(tmp_path, json.dumps({"notes": f"Napiste na {address}."}))

    assert main([str(path)]) == 1
    assert "obviously-fake-user" not in capsys.readouterr().out


def test_second_address_glued_to_an_allowed_one_is_rejected(tmp_path: Path) -> None:
    text = "jan@example.com+obviously-fake-user@gmail.com"
    problems = find_problems(_export(tmp_path, json.dumps({"notes": text})))

    assert problems == ["$.notes: e-mail outside the fictional domains"]


@pytest.mark.parametrize(
    "key", ["obviously-fake-user@gmail.com", f"https://api.example.com/?token={FAKE}"]
)
def test_offending_dictionary_key_is_rejected_and_not_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str
) -> None:
    path = _export(tmp_path, json.dumps({"pinData": {key: {"password": "dummy"}}}))

    assert main([str(path)]) == 1
    output = capsys.readouterr().out
    assert "<hidden key>" in output
    assert key not in output
