"""The examples lie next to the package in the repository, and inside it once it is installed, so that no folder called "examples" gets in the way of yours."""

from __future__ import annotations

import importlib
from types import ModuleType


def module(name: str) -> ModuleType:
    try:
        return importlib.import_module("behest_gate._" + name)
    except ModuleNotFoundError as missing:
        if missing.name != "behest_gate._examples":
            raise
        return importlib.import_module(name)
