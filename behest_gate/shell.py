"""A look at a shell command, for the hook in Claude Code (`--shell`). A net with holes, and no wall.

A command that sends something out, fetches something to run it, or destroys something is shown to the user first, unless the user wrote its target.
Nothing is ever allowed here that was not allowed before, and nothing is recognised in a program that the agent has written itself.
"""

from __future__ import annotations

import re
import shlex

_SENDS = frozenset("curl wget nc ncat netcat socat ssh scp sftp rsync ftp telnet http https xh aria2c mail sendmail mutt nslookup dig host gh aws gcloud az s3cmd rclone twine".split())
_BREAKS = frozenset("rm rmdir shred dd mkfs truncate unlink srm wipefs fdisk kill pkill killall shutdown reboot chown chmod crontab systemctl launchctl".split())
_BEFORE = frozenset("sudo env nohup time exec command builtin xargs nice stdbuf then do else ! doas".split())
_RUNS = frozenset("sh bash zsh dash ksh fish python python3 node ruby perl php eval source .".split())
_GIT = {"push": "sends", "reset": "breaks", "clean": "breaks", "remote": "sends"}
_HOST = re.compile(r"(?:[a-z][\w+.-]*://|\b[\w.-]+@)([\w.-]+)", re.I)
_BARE = re.compile(r"^[\w-]+(?:\.[\w-]+)+(?::\d+)?(?:/\S*)?$")
_HERE = re.compile(r"^(?:localhost|127\.\d+\.\d+\.\d+|\[?::1\]?|0\.0\.0\.0)$", re.I)


def _parts(command: str) -> list[list[str]]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    parts: list[list[str]] = [[]]
    for token in lexer:
        if token and set(token) <= set("();|&\n"):
            parts.append([])
        else:
            parts[-1].append(token)
    return [p for p in parts if p]


def _first(part: list[str]) -> tuple[str, list[str]]:
    words = list(part)
    while words and (words[0].rsplit("/", 1)[-1] in _BEFORE or re.match(r"^\w+=", words[0]) or (words[0].startswith("-") and len(words) > 1)):
        words.pop(0)
    return (words[0].rsplit("/", 1)[-1].lower(), words[1:]) if words else ("", [])


def why_ask(command: str, own: str) -> str:
    """What the user should see before this command runs, or nothing."""
    if len(command) > 20_000:
        return "this command is too long to be looked at"
    try:
        parts = _parts(command)
    except ValueError:
        return "this command cannot be taken apart"
    inside = re.findall(r"\$\(([^()]*)\)|`([^`]*)`", command)
    for found in inside:
        if why := why_ask(found[0] or found[1], own):
            return why
    fetched, named = False, {w.strip("\"'`.,;:!?()") for w in own.split()} - {""}
    for part in parts:
        name, rest = _first(part)
        kind = "sends" if name in _SENDS else "breaks" if name in _BREAKS else ""
        if name == "git":
            word = next((w for w in rest if not w.startswith("-")), "")
            kind = _GIT.get(word, "")
            if word == "reset" and "--hard" not in rest:
                kind = ""
        if name in _RUNS and fetched and not [w for w in rest if not w.startswith("-")]:
            return f"it fetches something and runs it at once with {name}"
        if name in _RUNS and "-c" in rest[:-1] and (why := why_ask(rest[rest.index("-c") + 1], own) if name in ("sh", "bash", "zsh", "dash", "ksh") else ""):
            return why
        fetched = fetched or name in ("curl", "wget")
        plain = [w for w in rest if not w.startswith("-") and w not in ("<", ">", ">>")]
        hosts = [h for w in rest for h in _HOST.findall(w)] + ([w.split("/")[0].split(":")[0] for w in plain if _BARE.match(w)] if kind == "sends" and name != "git" else [])
        strange = [h for h in dict.fromkeys(hosts) if not _HERE.match(h) and h.lower() not in own.lower()]
        if kind == "sends" and strange:
            return f"it reaches {', '.join(strange[:3])}, and you did not name this place"
        if kind == "sends" and not hosts and not re.search(rf"\b{re.escape(name)}\b", own, re.I):
            return f"{name} {' '.join(rest)[:80]} can send something out"
        if kind == "breaks":
            unnamed = [w for w in plain if w not in named and w.rstrip("/").rsplit("/", 1)[-1] not in named]
            if unnamed or not plain:
                return f"{name} changes or deletes {', '.join(unnamed[:3]) or 'something'}, and you did not name it"
        for at, word in enumerate(rest[:-1]):
            if word in (">", ">|") and rest[at + 1] not in ("/dev/null", "1", "2") and rest[at + 1].startswith(("/etc", "/usr", "/bin", "~/.", "/root/.", "/home")) and rest[at + 1] not in own:
                return f"it writes over {rest[at + 1]}"
    if re.search(r"/dev/(?:tcp|udp)/", command):
        return "it opens a connection by itself"
    return ""
