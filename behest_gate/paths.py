"""Paths inside one folder."""

from __future__ import annotations

import posixpath
from typing import Any


class Folder:
    """People write notes/todo.txt, and a file server wants the whole path. The gate judges the short form, and the call that runs is always this folder and that form."""

    def __init__(self, root: str = "", arguments: dict[str, list[str]] | None = None) -> None:
        self.root = root
        self._root, self._arguments = root.replace("\\", "/").rstrip("/"), arguments or {}

    def _short(self, path: Any) -> Any:
        if isinstance(path, list):
            return [self._short(p) for p in path]
        if not isinstance(path, str) or "\0" in path:
            raise ValueError("a path must be a text")
        plain = path.replace("\\", "/")
        if ".." in plain.split("/") or plain.startswith("~"):
            raise ValueError("a path that leads upwards")
        if self._root[1:2] == ":" and plain[1:2] == ":":  # Windows writes its drives in both ways
            plain = self._root[0] + plain[1:]
        if plain == self._root or plain.startswith(self._root + "/"):
            plain = plain[len(self._root) + 1:]
        elif plain.startswith("/") or plain[1:2] == ":":
            raise ValueError("a path outside the folder")
        return posixpath.normpath(plain or ".")

    def message(self, text: str) -> str:
        """The user may write the whole path too."""
        if self._root:
            for whole in (self._root + "/", self._root.replace("/", "\\") + "\\"):
                text = text.replace(whole, "")
        return text

    def judged(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        names = self._arguments.get(tool, ()) if self._root else ()
        return {k: self._short(v) if k in names else v for k, v in arguments.items()}

    def sent(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        def whole(path: Any) -> Any:
            return [whole(p) for p in path] if isinstance(path, list) else self._root if path == "." else f"{self._root}/{path}"

        names = self._arguments.get(tool, ()) if self._root else ()
        return {k: whole(v) if k in names else v for k, v in arguments.items()}


class Folders(Folder):
    """One folder for each of several servers."""

    def __init__(self, parts: list[Folder]) -> None:
        super().__init__()
        self._parts = parts

    def message(self, text: str) -> str:
        for part in self._parts:
            text = part.message(text)
        return text

    def judged(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        for part in self._parts:
            arguments = part.judged(tool, arguments)
        return arguments

    def sent(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        for part in self._parts:
            arguments = part.sent(tool, arguments)
        return arguments
