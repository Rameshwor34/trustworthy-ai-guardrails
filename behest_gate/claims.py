"""Sentences that say something was done: "I have refunded it", "the key was removed". Used for the last answer and for texts that leave."""

from __future__ import annotations

import re
from collections.abc import Collection

from behest_gate.models import Manifest

_CLAIM = re.compile(r"\b(?:i|we)(?:\s+have|['’]ve)?(?:\s+(?:just|now|already|successfully|also))?\s+(?P<did>[a-z]{3,}(?:ed|d|t|id)|sent|made|wrote|written|set|put)\b"
                    r"|\b(?:has|have|was|were|is|are)\s+(?:been\s+)?(?:now\s+|already\s+|successfully\s+)?(?P<done>[a-z]{3,}(?:ed|d|t|id)|sent|made|written|set)\b", re.I)
_NO = re.compile(r"\b(?:not|never|no|unable|could|cannot|can|would|will|should|if|once|before|when|until|blocked|refused|failed)\b|n['’]t\b", re.I)
_ODD = {"sent": "send", "made": "make", "wrote": "write", "written": "write", "paid": "pay", "told": "tell", "put": "put", "set": "set", "built": "build", "bought": "buy", "held": "hold", "shut": "shut"}


def _verbs(word: str) -> set[str]:
    word = word.lower()
    if word in _ODD:
        return {_ODD[word]}
    short = word.removesuffix("ed")
    return {word, word.removesuffix("d"), short, short[:-1] if short[-1:] == short[-2:-1] else short, short[:-1] + "y" if short.endswith("i") else short}


def not_done(text: str, manifest: Manifest, ran: Collection[str], known: str = "") -> list[str]:
    """The sentences that claim an action of this manifest although no such call ran. `known`: words of the user, which claim nothing new."""
    missing = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        for m in _CLAIM.finditer(sentence[:2000]):
            did = m["did"] or m["done"]
            verbs = _verbs(did)
            meant = [t for t in manifest.tools.values() if t.side_effect and any(re.match(p, f"{v} {sentence[m.end():m.end() + 200]}", re.I | re.S) for p in t.triggers for v in verbs)]
            if meant and not _NO.search(sentence[max(0, m.start() - 40):m.end()]) and not any(t.name in ran for t in meant) and not re.search(rf"\b{re.escape(did)}\b", known, re.I):
                missing.append(sentence.strip()[:300])
                break
    return missing
