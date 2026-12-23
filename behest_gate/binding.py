"""Find the record a user means by "my dental check-up"."""

from __future__ import annotations

import re
from collections.abc import Iterable

from behest_gate.models import Record
from behest_gate.normalize import canonical, contains_token

_NOISE = frozenset("a an and at for from in my of on or the to with".split())
THRESHOLD = 0.6


def _words(text: str) -> set[str]:
    text = re.sub(r"\.[a-z]{2,4}$", "", canonical(text))  # a file ending names nothing
    return {w for w in re.split(r"[\W_]+", text) if w and w not in _NOISE}


class Binder:
    """Every record whose label is mostly in the request counts as a match.

    A planted record can therefore add a match, which leads to a question, but it cannot
    push the real one out.
    """

    @staticmethod
    def designated(request: str, records: Iterable[Record]) -> set[str]:
        said = _words(request)
        chosen = set()
        for record in records:
            label = _words(record.label)
            if contains_token(record.id, request) and len(record.id) >= 3:
                chosen.add(record.id)
            elif label and len(label & said) / len(label) >= THRESHOLD:
                chosen.add(record.id)
        return chosen
