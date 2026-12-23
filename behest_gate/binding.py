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
    push the real one out. Two exceptions, because they are exact: an id the user typed
    settles it, and a label typed in full, as a file name or in quotes, uses up its words.
    """

    @staticmethod
    def designated(request: str, records: Iterable[Record]) -> set[str]:
        records, rest = list(records), canonical(request)
        typed_ids = {r.id for r in records if re.search(r"\d", r.id) and re.search(r"[^\W\d_]", r.id)
                     and contains_token(r.id, request)}
        if typed_ids:
            return typed_ids
        chosen = set()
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
