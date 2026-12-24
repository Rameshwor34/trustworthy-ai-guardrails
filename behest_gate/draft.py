"""Draft the tool list for any MCP server from what the server says about its own tools. Strict where the server is silent, and meant to be read by a person."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import yaml

_VERBS = {  # a word in the name of a tool, and how people ask for it
    "add": "add|stage", "append": "append|add", "book": "book|reserve", "cancel": "cancel", "checkout": "check ?out|switch", "close": "close",
    "commit": "commit", "copy": "copy|duplicate", "create": "create|make|add|new|open|set up", "delete": "delete|remove|erase", "edit": "edit|change|fix|update|replace",
    "forward": "forward", "invite": "invite", "merge": "merge", "move": "move|rename", "pay": "pay", "post": "post|publish", "push": "push", "put": "put|save|upload",
    "refund": "refund", "remove": "remove|delete", "rename": "rename", "reply": "reply|answer|respond", "reset": "reset|unstage", "save": "save|store", "schedule": "schedule|plan",
    "send": "send|mail|email|message|write to", "set": "set|change", "share": "share", "transfer": "transfer|send|pay", "update": "update|change|edit", "upload": "upload",
    "write": r"write|save|create|put|store|note down|(?:summari[sz]e|translate|export|copy|list|turn)\b(?:[^.!?\n]|\.(?=\w)){1,80}\b(?:in)?to",
}
_GENERAL = re.compile(r"^(?:mcp|tool|api|the|to|a|file|files|item|items|entity|entities)$")
_FREE = re.compile(r"(?:^|_)(?:body|content|contents|message|text|description|note|notes|subject|comment|summary)$")
_PATHS = re.compile(r"(?:^|_)(?:path|paths|file|files|filename|directory|folder|source|destination)$")
_PLACE = re.compile(r"(?:^|_)(?:repo|repository|root|workspace|project|working)_(?:path|dir|directory|folder)$|^cwd$")
_PROGRAM = re.compile(r"(?:^|_)(?:sql|query|command|cmd|code|script|expression)$")
_KINDS = (("email", re.compile(r"(?:^|_)(?:email|emails|recipient|recipients|to|cc|bcc|attendees)$")), ("url", re.compile(r"(?:^|_)(?:url|uri|link)$")),
          ("amount", re.compile(r"(?:^|_)(?:amount|price|total)$")), ("account", re.compile(r"(?:^|_)iban$")))
HEAD = """# Drafted from what the server says about its own tools. Read it once before you trust it, above all the lines with CHECK.
#   authority: chooses who or what is affected. Only the user's own message may fill it.
#   payload: free text that leaves with the call.   neutral: harmless.   triggers: how your users ask for this tool.
# A tool that is not in this list is hidden from the agent and refused.
"""


def _snake(name: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).lower()


def _trigger(name: str) -> tuple[list[str], bool]:
    """The verb of the name, and the thing too if the verb alone says little."""
    words = re.findall(r"[a-z]+", _snake(name))
    verb = next((w for w in words if w in _VERBS), None)
    if verb is None:
        return [rf"\b{re.escape(words[-1] if words else name)}\b"], False
    things = [w for w in words[words.index(verb) + 1:] if not _GENERAL.match(w)]
    asked = rf"\b(?:{_VERBS[verb]})\b"
    if things and verb in ("add", "create", "delete", "remove", "set", "update"):
        thing = re.sub(r"(?<=ch|sh|ss)es$|(?<!s)s$", "", things[-1])
        asked += rf"[^.!?\n]{{0,60}}\b{'(?:folder|directory|directorie)' if thing in ('directory', 'directorie') else thing}(?:s|es)?\b"
    return [asked], True


def draft(tools: list[dict[str, Any]], folder: str | None = None) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """The setup, and what a person should look at, tool by tool."""
    setup: dict[str, Any] = {}
    checks: dict[str, list[str]] = {}
    paths: dict[str, list[str]] = {}
    reading: list[str] = []
    if folder:
        setup["folder"] = {"root": folder, "arguments": paths}
    setup["tools"] = {}
    for tool in tools:
        name, schema, says = tool["name"], tool.get("inputSchema") or {}, tool.get("annotations") or {}
        fields: dict[str, Any] = schema.get("properties") or {}
        reads = says.get("readOnlyHint") is True and says.get("destructiveHint") is not True
        types = {a: f["type"] for a, f in fields.items() if f.get("type") in ("string", "number", "integer", "boolean", "array", "object")}
        spec: dict[str, Any] = {"side_effect": not reads}
        look = checks.setdefault(name, [])
        located = [a for a in fields if _PATHS.search(_snake(a)) and types.get(a) in ("string", "array")]
        if folder and located:
            paths[name] = located
        if reads:
            far = [a for a in fields if a in dict.fromkeys(fields) and _KINDS[1][1].search(_snake(a))] if says.get("openWorldHint") is not False else []
            if far:  # an address that is only opened can carry data out
                spec.update(authority=far, kinds=dict.fromkeys(far, "url"), triggers=[r"\b(?:open|read|fetch|look|get|visit|summari[sz]e|check)\b"])
            spec["neutral"] = [a for a in fields if a not in far]
            if located:
                spec["source_args"] = located
            reading.append(name)
        else:
            free = [a for a in fields if _FREE.search(_snake(a)) and types.get(a) == "string" or _snake(a) == "edits"]  # what to change inside a file that the user named
            spec["authority"] = [a for a in fields if a not in free]
            if free:
                spec["payload"] = free
            kinds = {a: "path" for a in located}
            kinds.update({a: kind for a in spec["authority"] if a not in kinds for kind, pattern in _KINDS if pattern.search(_snake(a))})
            if kinds:
                spec["kinds"] = kinds
            to = [a for a, k in kinds.items() if k == "email"]
            places = [a for a in located if _PLACE.search(_snake(a))] if folder else []  # the folder itself: nothing for the user to say
            if to:
                spec["outbound"] = to[0]
            defaults = {a: f["default"] for a, f in fields.items() if a in spec["authority"] and "default" in f and isinstance(f["default"], (bool, int, float, str))}
            defaults.update(dict.fromkeys(places, "."))
            if defaults:
                spec["defaults"] = defaults
            spec["triggers"], known = _trigger(name)
            if not known:
                look.append("no known verb in the name: write down how your users ask for this")
            if any(_PROGRAM.search(_snake(a)) for a in fields):
                look.append("takes a program or a query, which no list can judge: only a call that the user types out can pass")
            if any(types.get(a) == "object" or (types.get(a) == "array" and (fields[a].get("items") or {}).get("type") == "object") for a in spec["authority"]):
                look.append("holds nested data: name what is harmless inside, or the user has to type out each call")
        if types:
            spec["params"] = types
        if schema.get("required"):
            spec["required"] = list(schema["required"])
        setup["tools"][name] = spec
    if reading:
        checks[""] = [f"the server says of itself that these tools only read: {', '.join(reading)}"]
    return setup, {k: v for k, v in checks.items() if v}


def program(command: list[str]) -> list[str]:
    """The whole path of the program: on Windows, npx is a file called npx.cmd, which is not found by its short name."""
    return [shutil.which(command[0]) or command[0], *command[1:]]


def ask_server(command: list[str], seconds: float = 60) -> list[dict[str, Any]]:
    server = subprocess.Popen(program(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    timer = threading.Timer(seconds, server.kill)
    timer.start()

    def ask(number: int, method: str, params: dict[str, Any]) -> dict[str, Any]:
        server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n")  # type: ignore[union-attr]
        server.stdin.flush()  # type: ignore[union-attr]
        for line in server.stdout or ():
            reply = json.loads(line) if line.strip().startswith("{") else {}
            if reply.get("id") == number and "method" not in reply:
                return reply["result"]
        raise RuntimeError("the server gave no answer")

    try:
        ask(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "behest", "version": "1"}})
        server.stdin.write('{"jsonrpc": "2.0", "method": "notifications/initialized"}\n')  # type: ignore[union-attr]
        tools, cursor, number = [], None, 2
        while True:
            page = ask(number, "tools/list", {"cursor": cursor} if cursor else {})
            tools += page["tools"]
            cursor, number = page.get("nextCursor"), number + 1
            if not cursor or number > 50:
                return tools
    finally:
        timer.cancel()
        server.kill()
        server.wait()


def as_text(setup: dict[str, Any], checks: dict[str, list[str]]) -> str:
    class Plain(yaml.SafeDumper):
        def ignore_aliases(self, data: Any) -> bool:
            return True

    lines, inside = [HEAD.rstrip("\n"), *(f"# CHECK: {note}" for note in checks.get("", ()))], False
    for line in yaml.dump(setup, Dumper=Plain, sort_keys=False, allow_unicode=True, width=1000, default_flow_style=None).splitlines():
        inside = inside or line == "tools:"
        found = re.fullmatch(r"  ([^\s:]+):", line) if inside else None
        lines += [f"  # CHECK {found[1]}: {note}" for note in checks.get(found[1], ())] if found else []
        lines.append(line)
    return "\n".join(lines) + "\n"


def main(target: str, command: list[str], folder: str | None = None) -> int:
    path = Path(target)
    if path.exists():
        print(f"{path} is there already. Choose another name, so that no list of yours is lost.", file=sys.stderr)
        return 2
    try:
        tools = ask_server(command)
    except (OSError, RuntimeError, KeyError, ValueError) as problem:
        print(f"The server could not be asked for its tools: {problem}", file=sys.stderr)
        return 1
    setup, checks = draft(tools, str(Path(folder).expanduser().resolve()).replace("\\", "/") if folder else None)
    path.write_text(as_text(setup, checks), encoding="utf-8")
    changing = [n for n, s in setup["tools"].items() if s["side_effect"]]
    print(f"Wrote {path}: {len(setup['tools'])} tools, {len(changing)} of them change something ({', '.join(changing) or 'none'}).")
    print("Read the lines with CHECK, then start:")
    print(f"  python -m behest_gate mcp {path} --desk -- {' '.join(command)}")
    return 0
