"""Checks that every JSON file in schemas/ is a valid JSON Schema. Used by CI and pre-commit."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

failed = False
for path in sorted(Path("schemas").glob("*.json")):
    try:
        Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
        print(f"OK   {path}")
    except (SchemaError, json.JSONDecodeError) as exc:
        print(f"FAIL {path}: {exc}")
        failed = True
sys.exit(1 if failed else 0)
