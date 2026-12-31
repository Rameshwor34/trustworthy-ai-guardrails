"""The page on PyPI: every link has a full address, and points at something that exists."""

from __future__ import annotations

import re
from pathlib import Path

from scripts.pypi_page import HOME, RAW, page

ROOT = Path(__file__).resolve().parents[2]


def test_links_pictures_and_places() -> None:
    text = "[a](docs/A.md#b) ![p](docs/images/d.gif) [c](#here) [d](examples/shop/) [e](https://x.org)\n```text\n[f](g)\n```\n"
    assert page(text, "v1") == (f"[a]({HOME}/blob/v1/docs/A.md#b) ![p]({RAW}/v1/docs/images/d.gif) [c]({HOME}/blob/v1/README.md#here) "
                                f"[d]({HOME}/tree/v1/examples/shop/) [e](https://x.org)\n```text\n[f](g)\n```\n")


def test_our_readme() -> None:
    done = page((ROOT / "README.md").read_text("utf-8"), "v9")
    assert "```mermaid" not in done
    targets = re.findall(r"\]\(([^)\s]+)", re.sub(r"^```.*?^```", "", done, flags=re.S | re.M))
    assert len(targets) > 50 and all(to.startswith("https://") for to in targets)
    ours = [to.split("/v9/", 1)[1].split("#")[0] for to in targets if "/v9/" in to]
    assert ours and all((ROOT / to).exists() for to in ours)
