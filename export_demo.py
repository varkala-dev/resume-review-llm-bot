"""Render the no-network GitHub Pages demo from the same review engine."""

import json
from pathlib import Path

from fixtures import EXAMPLES
from review_engine import compare

ROOT = Path(__file__).resolve().parent


def render() -> str:
    payload = [
        {**example, "report": compare(example["resume"], example["posting"])}
        for example in EXAMPLES
    ]
    inline_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    template = (ROOT / "ui-template.html").read_text(encoding="utf-8")
    if template.count("RESUME_DEMO_PAYLOAD") != 1:
        raise ValueError("Expected one demo data holder.")
    return template.replace("RESUME_DEMO_PAYLOAD", inline_json)


if __name__ == "__main__":
    (ROOT / "index.html").write_text(render(), encoding="utf-8")
