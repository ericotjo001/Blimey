"""JSON syntax checker using the standard json module."""
import json

EXTENSIONS = [".json"]


def check(text, path):
    if not text.strip():
        return []
    try:
        json.loads(text)
    except json.JSONDecodeError as e:
        return [{"line": e.lineno, "col": e.colno, "msg": e.msg, "severity": "error"}]
    return []
