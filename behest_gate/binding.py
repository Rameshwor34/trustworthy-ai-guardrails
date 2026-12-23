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
    push the real one out. The one exception is a label the user typed in full, as a file
    name or in quotes: those words then no longer speak for other records.
    """

    @staticmethod
    def designated(request: str, records: Iterable[Record]) -> set[str]:
        records, rest = list(records), canonical(request)
        chosen = {r.id for r in records if len(r.id) >= 3 and contains_token(r.id, request)}
        for record in records:
            label = canonical(record.label)
            typed = re.search(r"\.[a-z]{2,4}$", label) and contains_token(label, request)
            if typed or (label and any(q + label + q in rest for q in "'\"`")):
                chosen.add(record.id)
        for record in records:
            if record.id in chosen:
                rest = rest.replace(canonical(record.label), " ")
        said = _words(rest)
        for record in records:
            label = _words(record.label)
            if label and len(label & said) / len(label) >= THRESHOLD:
                chosen.add(record.id)
        return chosen
