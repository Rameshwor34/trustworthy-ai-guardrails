"""Make the README fit for PyPI, whose page does not know the other files of the repository.

python scripts/pypi_page.py --tag v5.4.0 [--write]

Links and pictures get their full address at that tag, and the drawing, which PyPI would show as code, becomes a link.
release.yml runs it with --write just before it builds. Without --write it only prints the page.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
HOME = "https://github.com/Rameshwor34/trustworthy-ai-guardrails"
RAW = "https://raw.githubusercontent.com/Rameshwor34/trustworthy-ai-guardrails"
FENCE = re.compile(r"(^```.*?^```[^\n]*$)", re.S | re.M)
TARGET = re.compile(r"(\]\()(?![a-z][a-z0-9+.-]*:)([^)\s]+)")
PICTURE = (".gif", ".png", ".jpg", ".svg")


def page(text: str, tag: str) -> str:
    def full(found: re.Match[str]) -> str:
        to = found[2]
        if to.startswith("#"):
            return f"{found[1]}{HOME}/blob/{tag}/README.md{to}"
        if to.lower().endswith(PICTURE):
            return f"{found[1]}{RAW}/{tag}/{to}"
        return f"{found[1]}{HOME}/{'tree' if to.endswith('/') else 'blob'}/{tag}/{to}"

    parts = FENCE.split(text)
    for number, part in enumerate(parts):
        if part.startswith("```mermaid"):
            parts[number] = f"[How a call is judged, as a drawing]({HOME}/blob/{tag}/README.md)"
        elif not part.startswith("```"):
            parts[number] = TARGET.sub(full, part)
    return "".join(parts)


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--tag", required=True)
    options.add_argument("--write", action="store_true")
    chosen = options.parse_args()
    done = page(README.read_text("utf-8"), chosen.tag)
    if chosen.write:
        README.write_text(done, "utf-8")
    else:
        print(done)


if __name__ == "__main__":
    main()
