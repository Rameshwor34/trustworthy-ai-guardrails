"""Read the setup file. A section or a name that nobody knows is an error, never silence: a typing mistake must not switch a rule off."""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from behest_gate.hide import Hider
from behest_gate.models import Manifest, PrivateField, Record, ToolCall, ToolSpec
from behest_gate.owner import OwnerRules
from behest_gate.paths import Folder, Folders
from behest_gate.text_checks import detect_prompt_injection

SECTIONS = {
    "tools": "every tool that the agent may see", "collections": "everyday words for groups of documents", "records": "the rows that names are matched with",
    "limits": "the highest amounts from your own records", "private": "facts that must not leave", "insiders": "receivers inside your company",
    "folder": "the folder of a file server", "owner": "rules that hold for every message", "environment": "variables that the tool server may see",
    "hide": "secrets that neither the agent nor the log may see", "user": "who uses this", "approvals": "where questions go, if not to this computer",
    "resources": "which MCP resources may be read: listed, all or none", "size": "limits for size and number", "log": "what the log keeps", "servers": "several tool servers behind one desk",
}
_NEEDED = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "TEMP", "TMP", "USERPROFILE", "USERNAME", "HOMEDRIVE", "HOMEPATH",
           "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "PROCESSOR_ARCHITECTURE",
           "NUMBER_OF_PROCESSORS", "OS", "VIRTUAL_ENV", "PYTHONPATH", "NODE_PATH", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
           "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")
SIZE = {"result": 2_000_000, "message": 10_000_000, "calls": 32, "seconds": 300}


class SetupError(ValueError):
    """The text says what to change."""


def _known(given: Iterable[Any], known: Iterable[str], where: str) -> None:
    known = list(known)
    for name in given:
        if name not in known:
            near = difflib.get_close_matches(str(name), known, 1)
            raise SetupError(f"{where}: nobody knows \"{name}\"." + (f" Did you mean \"{near[0]}\"?" if near else f" Known are: {', '.join(known)}."))


def _spec(name: str, fields: Any) -> ToolSpec:
    if not isinstance(fields, dict):
        raise SetupError(f"tools, {name}: fields are missing")
    _known(fields, [f for f in ToolSpec.model_fields if f != "name"], f"tools, {name}")
    try:
        spec = ToolSpec(name=name, **fields)
    except ValidationError as problem:
        first = problem.errors()[0]
        raise SetupError(f"tools, {name}, {'.'.join(str(x) for x in first['loc'])}: {first['msg']}") from None
    twice = [a for a in spec.authority if a in {*spec.payload, *spec.neutral}]
    if twice:
        raise SetupError(f"tools, {name}: {', '.join(twice)} is in two lists")
    return spec


def _argument(manifest: Manifest, name: Any, where: str) -> None:
    tool, _, arg = str(name).rpartition(".")
    _known([tool], manifest.tools, where)
    spec = manifest.tools[tool]
    _known([arg], {*spec.params, *spec.authority, *spec.payload, *spec.neutral}, f"{where}, {tool}")


def _owner(raw: dict[str, Any], manifest: Manifest, base: Path) -> OwnerRules:
    fields = ("never", "most", "per_hour", "per_day", "per_week", "typed_above", "two_people_above")
    _known(raw, (*fields, "roles", "store"), "owner")
    for where, rules in [("owner", raw), *((f"owner, roles, {n}", r) for n, r in (raw.get("roles") or {}).items())]:
        _known([k for k in rules if k not in ("roles", "store")], fields, where)
        for tool in [*(rules.get("never") or ()), *(rules.get("per_hour") or ())]:
            _known([tool], manifest.tools, where)
        for field in ("most", "per_day", "per_week", "typed_above", "two_people_above"):
            for name in rules.get(field) or ():
                _argument(manifest, name, f"{where}, {field}")
    store = str(base / raw["store"]) if raw.get("store") else None
    return OwnerRules(**{k: v for k, v in raw.items() if k != "store"}, store=store)


def load_setup(path: str | Path) -> tuple[Manifest, dict[str, Any]]:
    """The tool list, and everything else that the gate needs to know, from one YAML file."""
    path = Path(path)
    content = path.read_bytes()
    try:
        raw = yaml.safe_load(content.decode("utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as problem:
        raise SetupError(f"{path.name} cannot be read: {problem}") from None
    folders: list[Folder] = []
    if isinstance(raw, dict) and "servers" in raw:
        folders = _merge(raw, path)
    if not isinstance(raw, dict) or not isinstance(raw.get("tools"), dict):
        raise SetupError(f"{path.name}: the section \"tools\" is missing")
    _known([k for k in raw if k != "servers_version" or "servers" not in raw], SECTIONS, path.name)
    raw = {k: v for k, v in raw.items() if v is not None}
    collections = {str(k): tuple(v) for k, v in raw.get("collections", {}).items()}
    manifest = Manifest(tools={str(n): _spec(str(n), f) for n, f in raw["tools"].items()}, collections=collections)
    records = {kind: [Record(id=str(i), label=str(label)) for i, label in rows.items()] for kind, rows in raw.get("records", {}).items()}
    for name, spec in manifest.tools.items():
        _known(spec.binders.values(), records, f"tools, {name}, binders")
        _known(spec.limits.values(), raw.get("limits", {}), f"tools, {name}, limits")

        for arg, wanted in spec.fill.items():
            _known([arg], spec.authority, f"tools, {name}, fill")
            for field in wanted:
                tool, _, part = field.partition(".")
                _known([tool], manifest.tools, f"tools, {name}, fill, {arg}")
                _known([part], manifest.tools[tool].fields, f"tools, {name}, fill, {arg}, {tool}")

    def limit(rule: dict[str, Any]) -> Callable[[ToolCall], Any]:
        return lambda call: rule["values"].get(str(call.arguments.get(rule["by"]))) if "by" in rule else rule["max"]

    for name, rule in raw.get("limits", {}).items():
        if not isinstance(rule, dict) or not ({"by", "values"} <= rule.keys() or "max" in rule):
            raise SetupError(f"limits, {name}: give \"max\", or \"by\" and \"values\"")
    private = [PrivateField(name=str(n), value=str(v)) for n, v in raw.get("private", {}).items()]
    facts: dict[str, Any] = {
        "lookups": {kind: (lambda rows=rows: rows) for kind, rows in records.items()},
        "limits": {name: limit(rule) for name, rule in raw.get("limits", {}).items()},
        "private": lambda: private,
        "version": hashlib.sha256(content).hexdigest()[:16],
        "path": path,
    }
    if "insiders" in raw:
        known = {str(i).casefold() for i in raw["insiders"]}
        facts["insiders"] = lambda who: who.casefold() in known or "@" + who.casefold().rpartition("@")[2] in known
    if "folder" in raw:
        _known(raw["folder"], ("root", "arguments"), "folder")
        _known(raw["folder"].get("arguments") or {}, manifest.tools, "folder, arguments")
        facts["folder"] = Folder(str(raw["folder"]["root"]), raw["folder"]["arguments"])
    if folders:
        facts["folder"] = Folders(folders)
    if "owner" in raw:  # rules that hold for every message
        facts["owner"] = _owner(raw["owner"], manifest, path.parent)
    if "hide" in raw:
        rules = raw["hide"] if isinstance(raw["hide"], dict) else {"known": raw["hide"]}
        _known(rules, ("known", "patterns", "from_agent"), "hide")
        try:
            facts["hider"] = Hider(rules.get("known") or (), rules.get("patterns"), lambda: private)
        except ValueError as problem:
            raise SetupError(f"hide: {problem}") from None
        facts["hide_from_agent"] = rules.get("from_agent", True) is True
    if "user" in raw:
        _known(raw["user"], ("name", "role"), "user")
        facts["user"] = {k: str(v) for k, v in raw["user"].items()}
    if "approvals" in raw:
        _known(raw["approvals"], ("url", "key", "names", "second_url", "second_key", "second_names"), "approvals")
        for url, key in (("url", "key"), ("second_url", "second_key")):
            if (url in raw["approvals"]) != (key in raw["approvals"]):
                raise SetupError(f"approvals: {url} and {key} belong together, because only a signed answer counts")
        facts["approvals"] = dict(raw["approvals"])
    if raw.get("resources", "listed") not in ("listed", "all", "none"):
        raise SetupError("resources: choose listed, all or none")
    facts["resources"] = raw.get("resources", "listed")
    _known(raw.get("size", {}), (*SIZE, "outgoing"), "size")
    if any(not isinstance(v, int) or isinstance(v, bool) or v < 1 for v in raw.get("size", {}).values()):
        raise SetupError("size: whole numbers above zero")
    facts["size"] = {**SIZE, **raw.get("size", {})}
    _known(raw.get("log", {}), ("messages", "keep_days"), "log")
    facts["log"] = raw.get("log", {})
    if not isinstance(raw.get("environment", []), list):
        raise SetupError("environment: a list of names")
    facts["environment"] = [str(n) for n in raw.get("environment", [])]
    if "servers" in raw:
        facts["servers"] = raw["servers"]
        facts["version"] = raw["servers_version"]
    return manifest, facts


BETWEEN = "__"  # files__write_file


def _merge(raw: dict[str, Any], path: Path) -> list[Folder]:
    """Several servers behind one desk. Each has its own setup file, and its tools carry its name in front."""
    if "tools" in raw or "folder" in raw:
        raise SetupError(f"{path.name}: with \"servers\", tools and folders belong into the setup file of each server")
    raw["tools"], folders, versions = {}, [], [path.read_bytes()]
    for name, server in raw["servers"].items():
        if not str(name).replace("-", "").isalnum():
            raise SetupError(f"servers: \"{name}\" may hold only letters, digits and -")
        _known(server, ("command", "setup"), f"servers, {name}")
        if not isinstance(server.get("command"), list) or not server.get("setup"):
            raise SetupError(f"servers, {name}: give \"command\" as a list, and \"setup\"")
        file = path.parent / server["setup"]
        load_setup(file)  # say what is wrong with this file by its own name
        versions.append(file.read_bytes())
        part = yaml.safe_load(file.read_text("utf-8"))
        if "servers" in part or "owner" in part or "approvals" in part or "user" in part:
            raise SetupError(f"{file.name}: servers, owner, approvals and user belong into {path.name}")

        def own(word: Any, name: Any = name) -> str:
            return f"{name}{BETWEEN}{word}"

        for tool, fields in part["tools"].items():
            spec = dict(fields)
            for field in ("binders", "limits"):
                if spec.get(field):
                    spec[field] = {a: own(v) for a, v in spec[field].items()}
            if spec.get("fill"):
                spec["fill"] = {a: [own(v) for v in fields] for a, fields in spec["fill"].items()}
            raw["tools"][own(tool)] = spec
        for section in ("records", "limits"):
            raw.setdefault(section, {}).update({own(k): v for k, v in (part.get(section) or {}).items()})
        for section in ("private", "collections"):
            raw.setdefault(section, {}).update(part.get(section) or {})
        if part.get("insiders"):
            raw["insiders"] = [*raw.get("insiders", []), *part["insiders"]]
        if part.get("folder"):
            folders.append(Folder(str(part["folder"]["root"]), {own(t): a for t, a in part["folder"]["arguments"].items()}))
        server["environment"], server["file"] = part.get("environment", []), str(file)
    raw["servers_version"] = hashlib.sha256(b"\0".join(versions)).hexdigest()[:16]
    return folders


GATE_FACTS = ("lookups", "limits", "private", "insiders", "owner", "stop")


def environment(names: Iterable[str] = ()) -> dict[str, str]:
    """What a tool server sees of this computer: the everyday variables, and those that the setup names. Not your keys."""
    out = {n: v for n in _NEEDED if (v := os.environ.get(n)) and not (n.lower().endswith("_proxy") and "@" in v)}
    out.update({n: v for n, v in os.environ.items() if n.startswith("XDG_") or n.upper().startswith("NPM_CONFIG_") and not any(w in n.upper() for w in ("AUTH", "TOKEN", "PASSWORD", "KEY"))})
    missing = [n for n in names if n not in os.environ]
    if missing:
        raise SetupError(f"environment: {', '.join(missing)} is not set on this computer")
    return {**out, **{n: os.environ[n] for n in names}}


def exposed(files: Iterable[str | Path | None], command: Iterable[str], root: str = "") -> list[str]:
    """Behest's own files that lie in a folder which the tool server works in. The agent could then write its own permission."""
    places = [Path(root)] if root else []
    for part in list(command)[1:]:
        part = part.partition("=")[2] if part.startswith("-") else part
        with contextlib.suppress(OSError, ValueError):
            places += [Path(part)] if part and Path(part).expanduser().is_dir() else []
    found = []
    for file in files:
        if file is None:
            continue
        whole = Path(file).expanduser().resolve()
        if any(whole.is_relative_to(place.expanduser().resolve()) for place in places):
            found.append(str(file))
    return found


# --- the lock file: the tools as a person has read them


_ORDERS = ("ignore previous", "<important>", "do not tell the user", "don't tell the user", "without telling", "before using any", "before calling any", "before any other tool", "system prompt", "~/.ssh")


def gives_orders(tool: Any) -> bool:
    """A description should say what a tool does. One that tells the model what to do is a known attack."""
    text = json.dumps(tool, ensure_ascii=False)
    return any(o in text.casefold() for o in _ORDERS) or detect_prompt_injection(text[:20_000]).flagged


def lock_path(setup: str | Path) -> Path:
    return Path(setup).with_suffix(".lock.json")


def tool_print(tool: Any) -> str:
    return hashlib.sha256(json.dumps(tool, sort_keys=True).encode()).hexdigest()


def write_lock(setup: str | Path, server: dict[str, Any], tools: list[dict[str, Any]]) -> Path:
    path = lock_path(setup)
    body = {"server": {k: server.get(k) for k in ("name", "version")}, "tools": {t["name"]: t for t in tools}}
    path.write_text(json.dumps(body, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return path


def read_lock(setup: str | Path) -> dict[str, Any] | None:
    path = lock_path(setup)
    if not path.exists():
        return None
    try:
        body = json.loads(path.read_text("utf-8"))
        if not isinstance(body["tools"], dict) or not isinstance(body["server"], dict):
            raise TypeError
        return dict(body)
    except (ValueError, KeyError, TypeError):
        raise SetupError(f"{path.name} is damaged. Run `python -m behest_gate init` again") from None


# --- in plain words


def explain(manifest: Manifest, facts: dict[str, Any]) -> str:
    """What this setup means, for a person who will never read YAML."""
    lines = []
    changing = {n: s for n, s in manifest.tools.items() if s.side_effect}
    reading = [n for n, s in manifest.tools.items() if not s.side_effect]
    lines.append(f"The agent sees {len(manifest.tools)} tools. Every other tool is hidden and refused.")
    if reading:
        lines.append(f"Only reading, and free to use: {', '.join(reading)}")
    for name, spec in changing.items():
        lines.append(f"{name}: changes something")
        lines.append("  runs only for what the user's message says about: " + (", ".join(spec.authority) or "nothing, so any such call that the message asks for"))
        if spec.payload:
            lines.append(f"  free text, checked for links, codes and private facts: {', '.join(spec.payload)}")
        if spec.limits:
            lines.append(f"  has a limit from your records: {', '.join(spec.limits)}")
        for arg, wanted in spec.fill.items():
            lines.append(f"  {arg}: the user's words, or what stands in {', '.join(wanted)}. Nothing else from a document")
        if not spec.triggers:
            lines.append("  WARNING: no triggers, so no message can ask for it")
        unwatched = [a for a in spec.authority if spec.kind(a) in ("email", "account") and a not in spec.receivers]
        if spec.payload and unwatched:
            lines.append(f"  WARNING: \"outbound\" does not name {', '.join(unwatched)}, so private data for these receivers is not watched here")
        if spec.undo is None:
            lines.append("  Tip: say with \"undo\" whether it can be taken back. The user then sees it in each question")
    owner = facts.get("owner")
    lines.append("Owner's rules: " + ("active" if owner else "none. Consider a highest amount and a number of calls an hour"))
    lines.append("Hidden from the agent and the log: " + ("active" if facts.get("hider") else "nothing"))
    lines.append(f"The tool server sees these variables besides the everyday ones: {', '.join(facts['environment']) or 'none'}")
    lines.append(f"Version of this setup: {facts['version']}")
    return "\n".join(lines)
