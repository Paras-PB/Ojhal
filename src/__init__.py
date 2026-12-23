"""Ojhal local audit toolkit."""

from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
MARK = "SYNTHETIC VERIFICATION DATA - NOT FIELD EVIDENCE"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
