"""Behest from the command line.

Try it
  python -m behest_gate demo [1-8 ...]
  python -m behest_gate preview "YOUR MESSAGE TO THE SHOP AGENT"
  python -m behest_gate desk
Set it up
  python -m behest_gate init TOOLS.yaml [--folder FOLDER] [--env NAME ...] -- SERVER COMMAND
  python -m behest_gate init TOOLS.yaml --functions FILE.json                     from the function list that you give the model
  python -m behest_gate read TOOLS.yaml [--accept TOOL ...] -- SERVER COMMAND     after an update of the server
  python -m behest_gate check TOOLS.yaml                                          say in plain words what the setup means
  python -m behest_gate replay TOOLS.yaml OLD-CHATS.jsonl [--html FILE]           what it would have done in conversations that you already have
Use it
  python -m behest_gate mcp TOOLS.yaml (--desk | --request-file FILE) [--watch] [--audit LOG] [--key FILE] [--exceptions] -- SERVER COMMAND
  python -m behest_gate install claude-code TOOLS.yaml --server NAME              inside Claude Code: it hands over the user's words by itself
  python -m behest_gate serve TOOLS.yaml ACCESS.yaml [--audit LOG] [-- SERVER COMMAND]   over the network, for teams and other languages
  python -m behest_gate key                                                       a key for one person
  python -m behest_gate revoke ACCESS.yaml NAME                                   take the rights of a person away, also in the middle of a task
Look back
  python -m behest_gate report LOG [--html FILE]
  python -m behest_gate why LOG LINE
  python -m behest_gate learn LOG TOOLS.yaml
  python -m behest_gate export LOG (--lines FILE | --otlp ADDRESS)
  python -m behest_gate verify LOG [--head HASH] [--public FILE]
"""

from __future__ import annotations

import argparse
import contextlib
import signal
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any


def _sinks(options: argparse.Namespace) -> tuple[Any, ...]:
    from behest_gate.export import ToOtlp, to_lines

    return (*([to_lines(options.lines)] if options.lines else []), *([ToOtlp(options.otlp)] if options.otlp else []))


def _with_sinks(options: argparse.Namespace, work: Callable[[tuple[Any, ...]], int]) -> int:
    """The last lines of the log reach the collector too, also if the program is asked to stop."""
    sinks = _sinks(options)

    def stop(*_: Any) -> None:
        raise KeyboardInterrupt

    with contextlib.suppress(ValueError):  # only the main thread may do this
        signal.signal(signal.SIGTERM, stop)
    try:
        return work(sinks)
    except KeyboardInterrupt:
        return 0
    finally:
        for sink in sinks:
            getattr(sink, "finish", lambda: None)()
            if lost := getattr(sink, "lost", 0):
                print(f"{lost} lines did not reach the collector. They are in the log", file=sys.stderr)


def _mcp(options: argparse.Namespace, command: list[str]) -> int:
    from behest_gate.adapters.mcp import serve
    return _with_sinks(options, lambda sinks: serve(options.tools, options.request_file, command, options.audit, options.stop_file, options.exceptions, options.desk, not options.no_browser,
                                                    watch_only=options.watch, log_key=options.key, sinks=sinks))


def _init(options: argparse.Namespace, command: list[str]) -> int:
    from behest_gate.draft import from_functions, main

    if options.functions:
        return from_functions(options.tools, options.functions)

    return main(options.tools, command, options.folder, options.env)


def _read(options: argparse.Namespace, command: list[str]) -> int:
    from behest_gate.draft import look_again

    return look_again(options.tools, command, options.accept, options.yes)


def _check(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.settings import explain, load_setup, read_lock

    manifest, facts = load_setup(options.tools)
    lock = read_lock(options.tools)
    print(explain(manifest, facts))
    if lock is None and "servers" not in facts:
        print("Descriptions: nobody has read them yet. `python -m behest_gate read` shows them and remembers them")
    elif lock is not None and (missing := [t for t in manifest.tools if t not in lock["tools"]]):
        print(f"Descriptions: not read yet, so switched off: {', '.join(missing)}")
    return 0


def _replay(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.audit import AuditLog
    from behest_gate.old_chats import as_page, as_text, read_chats, replay
    from behest_gate.settings import load_setup

    manifest, facts = load_setup(options.tools)
    hide = facts["hider"].tree if facts.get("hider") else None
    log = AuditLog(options.audit, hide=hide, context=lambda: {"rules": facts["version"], "session": "replay"}) if options.audit else None
    if log is not None:
        log.append("gate started", setup=Path(options.tools).name, watch_only=True, tools=sorted(manifest.tools))
    found = replay(read_chats(options.chats), manifest, facts, log)
    found = hide(found) if hide else found
    if options.html:
        Path(options.html).write_text(as_page(found), encoding="utf-8")
        print(f"Wrote {options.html}. It holds the words of your users.")
    else:
        print(as_text(found))
    return 0


def _report(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.audit import read, verify
    from behest_gate.report import as_page, as_text, numbers

    if not verify(options.log):
        print("This log was CHANGED after it was written. The report would mean nothing.", file=sys.stderr)
        return 1
    found = numbers(read(options.log))
    if options.html:
        Path(options.html).write_text(as_page(found), encoding="utf-8")
        print(f"Wrote {options.html}")
    else:
        print(as_text(found))
    return 0


def _why(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.report import why

    print(why(options.log, options.line))
    return 0


def _learn(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.report import as_suggestions, learn
    from behest_gate.settings import load_setup

    print(as_suggestions(learn(options.log, load_setup(options.tools)[0])))
    return 0


def _export(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.export import main

    return main(options.log, "otlp", options.otlp) if options.otlp else main(options.log, "lines", options.lines)


def _verify(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.audit import verify

    good = Path(options.log).exists() and verify(options.log, options.head, Path(options.public).read_text("ascii").strip() if options.public else None)
    print("intact" if good else "CHANGED")
    return 0 if good else 1


def _serve(options: argparse.Namespace, command: list[str]) -> int:
    from behest_gate.service import main

    return _with_sinks(options, lambda sinks: main(options, command, sinks))


def _hook(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.hook import main

    return main(options.tools, options.server, options.audit, options.shell)


def _install(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.hook import install

    return install(options.tools, options.server, options.folder, options.everywhere, options.audit, options.remove, options.yes, options.shell)


def _key(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.identity import new_key

    key, hashed = new_key()
    print(f"Give this to the person, and to nobody else:\n  {key}\nWrite this into the access file:\n  key_sha256: {hashed}")
    return 0


def _revoke(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.identity import revoke

    revoke(options.access, options.person)
    print(f"{options.person} is let in no more. A running service notices this with the next call")
    return 0


def _demo(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.bundled import module

    return int(module("examples.shopassist.demo").main(options.numbers))


def _preview(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate import RuleCompiler, preview
    from behest_gate.bundled import module

    manifest = module("examples.shopassist.shop").MANIFEST
    print(preview(RuleCompiler().compile(options.message, manifest), manifest))
    return 0


def _desk(options: argparse.Namespace, _: list[str]) -> int:
    from behest_gate.bundled import module

    return int(module("examples.mcp.desk_demo").main(browser=not options.no_browser))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="behest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    names = parser.add_subparsers(dest="name", required=True, metavar="COMMAND")

    def command(name: str, does: object, *places: str) -> argparse.ArgumentParser:
        made = names.add_parser(name)
        made.set_defaults(does=does)
        for place in places:
            made.add_argument(place)
        return made

    command("demo", _demo).add_argument("numbers", nargs="*")
    command("preview", _preview, "message")
    command("desk", _desk).add_argument("--no-browser", action="store_true")
    init = command("init", _init, "tools")
    init.add_argument("--folder", help="the folder that a file server works in")
    init.add_argument("--env", nargs="+", default=[], metavar="NAME", help="variables that the server needs, such as a key. It sees no others")
    init.add_argument("--functions", metavar="FILE", help="a JSON list of functions as OpenAI, Anthropic or MCP write them, in place of a server")
    again = command("read", _read, "tools")
    again.add_argument("--accept", nargs="+", default=[], metavar="TOOL", help="a tool whose description gives orders, and that you want all the same")
    again.add_argument("--yes", action="store_true", help="you have read the descriptions")
    command("check", _check, "tools")
    old = command("replay", _replay, "tools", "chats")
    old.add_argument("--html", metavar="FILE", help="a page with every call that would have been stopped or asked")
    old.add_argument("--audit", metavar="FILE", help="write a log too, for `why`, `learn` and `report`")
    mcp = command("mcp", _mcp, "tools")
    message = mcp.add_mutually_exclusive_group(required=True)
    message.add_argument("--request-file", help="where your program writes what the user typed")
    message.add_argument("--desk", nargs="?", type=int, const=0, metavar="PORT", help="a page on this computer for the user's message and answers")
    mcp.add_argument("--no-browser", action="store_true", help="only print the address of the desk")
    mcp.add_argument("--stop-file")
    serve = command("serve", _serve, "tools", "access")
    serve.add_argument("--host", default="127.0.0.1", help="another address needs a certificate")
    serve.add_argument("--port", type=int, default=8787)
    serve.add_argument("--name-in-address", nargs="+", metavar="HOST:PORT", help="the names under which others reach this service")
    serve.add_argument("--certificate")
    serve.add_argument("--certificate-key")
    for one in (mcp, serve):
        one.add_argument("--exceptions", action="store_true", help="let the person type an exception")
        one.add_argument("--watch", action="store_true", help="stop nothing, and write down what would have been stopped")
        one.add_argument("--audit", help="a file, or a folder for one file a day")
        one.add_argument("--key", help="sign each line of the log with this key")
        one.add_argument("--lines", metavar="FILE", help="write each decision as a JSON line for a log collector")
        one.add_argument("--otlp", metavar="ADDRESS", help="send each decision to an OpenTelemetry collector")
    hook = command("hook", _hook, "tools")
    put = names.add_parser("install")
    put.set_defaults(does=_install)
    put.add_argument("client", choices=["claude-code"])
    put.add_argument("tools")
    put.add_argument("--folder", default=".", help="the project that Claude Code works in")
    put.add_argument("--everywhere", action="store_true", help="for all projects of this user")
    put.add_argument("--remove", action="store_true", help="take it out again")
    put.add_argument("--yes", action="store_true", help="do not ask before writing")
    for one in (hook, put):
        one.add_argument("--server", required=True, help="the name of the MCP server in Claude Code")
        one.add_argument("--shell", action="store_true", help="also show shell commands first that send something out or delete something")
        one.add_argument("--audit", help="a file, or a folder for one file a day")
    command("key", _key)
    command("revoke", _revoke, "access", "person")
    report = command("report", _report, "log")
    report.add_argument("--html", metavar="FILE")
    command("why", _why, "log").add_argument("line", type=int)
    command("learn", _learn, "log", "tools")
    export = command("export", _export, "log").add_mutually_exclusive_group(required=True)
    export.add_argument("--lines", metavar="FILE", help="- for the screen")
    export.add_argument("--otlp", metavar="ADDRESS")
    check = command("verify", _verify, "log")
    check.add_argument("--head", help="the last hash, kept somewhere else")
    check.add_argument("--public", help="the public key that belongs to the log")
    return parser


def main(arguments: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
    if not arguments:
        print(__doc__)
        return 2
    cut = arguments.index("--") if "--" in arguments else len(arguments)
    try:
        options = _parser().parse_args(arguments[:cut])
    except SystemExit as end:
        return int(end.code or 0)
    try:
        return int(options.does(options, arguments[cut + 1:]))
    except BrokenPipeError:
        return 0
    except (OSError, ValueError) as problem:
        print(f"{problem}", file=sys.stderr)
        return 2


def run() -> None:
    raise SystemExit(main(sys.argv[1:]))


if __name__ == "__main__":
    run()
