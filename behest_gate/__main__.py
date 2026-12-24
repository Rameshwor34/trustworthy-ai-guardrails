"""python -m behest_gate demo [1-8 ...]
python -m behest_gate preview "YOUR MESSAGE TO THE SHOP AGENT"
python -m behest_gate verify LOG
python -m behest_gate desk
python -m behest_gate init TOOLS.yaml [--folder FOLDER] -- SERVER COMMAND
python -m behest_gate mcp TOOLS.yaml (--desk | --request-file FILE) [--audit LOG] [--stop-file FILE] [--exceptions] -- SERVER COMMAND"""

from __future__ import annotations

import argparse
import sys

from behest_gate.audit import verify


def main(arguments: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
    if arguments[:1] == ["demo"]:
        from examples.shopassist.demo import main as demo

        return demo(arguments[1:])
    if arguments[:1] == ["preview"] and len(arguments) == 2:
        from behest_gate import RuleCompiler, preview
        from examples.shopassist.shop import MANIFEST

        print(preview(RuleCompiler().compile(arguments[1], MANIFEST), MANIFEST))
        return 0
    if arguments[:1] == ["mcp"] and "--" in arguments:
        from behest_gate.adapters.mcp import serve

        cut = arguments.index("--")
        options = argparse.ArgumentParser(prog="python -m behest_gate mcp")
        options.add_argument("tools")
        message = options.add_mutually_exclusive_group(required=True)
        message.add_argument("--request-file", help="where your program writes what the user typed")
        message.add_argument("--desk", nargs="?", type=int, const=0, metavar="PORT", help="a page on this computer for the user's message and answers")
        options.add_argument("--no-browser", action="store_true", help="only print the address of the desk")
        options.add_argument("--audit")
        options.add_argument("--stop-file")
        options.add_argument("--exceptions", action="store_true", help="let the person type an exception")
        chosen = options.parse_args(arguments[1:cut])
        return serve(chosen.tools, chosen.request_file, arguments[cut + 1:], chosen.audit, chosen.stop_file, chosen.exceptions,
                     chosen.desk, not chosen.no_browser)
    if arguments[:1] == ["init"] and "--" in arguments:
        from behest_gate.draft import main as draft

        cut = arguments.index("--")
        options = argparse.ArgumentParser(prog="python -m behest_gate init")
        options.add_argument("tools")
        options.add_argument("--folder", help="the folder that a file server works in")
        chosen = options.parse_args(arguments[1:cut])
        return draft(chosen.tools, arguments[cut + 1:], chosen.folder)
    if arguments[:1] == ["desk"]:
        from examples.mcp.desk_demo import main as desk

        return desk(browser="--no-browser" not in arguments)
    if arguments[:1] == ["verify"] and len(arguments) == 2:
        good = verify(arguments[1])
        print("intact" if good else "CHANGED")
        return 0 if good else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
