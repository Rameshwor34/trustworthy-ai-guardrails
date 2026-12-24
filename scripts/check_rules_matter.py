"""Switch off one rule at a time and make sure that a test notices.

python scripts/check_rules_matter.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE, CONTRACT, BINDING, APPROVAL, LEDGER, NORMAL, COMPILER, MCP = (
    f"behest_gate/{n}.py" for n in ("gate", "contract", "binding", "approval", "ledger", "normalize", "compilers", "adapters/mcp"))
EXCEPT = "behest_gate/exceptions.py"
DESK, DRAFT = "behest_gate/desk.py", "behest_gate/draft.py"
# name, file, the code of the rule, what replaces it
SWITCHES = [
    ("desk, the address works once", DESK, '                self._key = ""\n', "                pass\n"),
    ("desk, the cookie", DESK, "return cookie is not None and secrets.compare_digest(cookie.value.encode(), self.server.cookie.encode())", "return True"),
    ("desk, a foreign name for this computer", DESK, 'if self.headers.get("Host") not in self.server.names:', "if False:"),
    ("desk, a form on a foreign page", DESK, 'or self.headers.get("X-Behest") != "1"', ""),
    ("desk, a foreign origin", DESK, "or (origin is not None and origin not in", "or (False and origin not in"),
    ("desk, only true is a yes", DESK, "else value is True", "else bool(value)"),
    ("desk, a new message ends the question", DESK, "            self._close_all()  # a question", "            pass  # a question"),
    ("desk, the stop ends the question", DESK, "            if on:\n", "            if False:\n"),
    ("desk, the stop reaches the gate", MCP, "desk.stopped() or (", "("),
    ("desk, the same words again are a new message", MCP, 'f"{number}\\n{message}"', "message"),
    ("a call that the client gave up", MCP, "        if self._working == number:\n", "        if False:\n"),
    ("a path that leads upwards", MCP, 'if ".." in plain.split("/") or plain.startswith("~"):', "if False:"),
    ("a path outside the folder", MCP, 'elif plain.startswith("/") or plain[1:2] == ":":', "elif False:"),
    ("a refused path is refused", MCP, "gate.refuse(call, outside) if outside else gate.run(call, tool)", "gate.run(call, tool)"),
    ("two ways to write a path", NORMAL, "return as_path(value) is not None and as_path(value) == as_path(other)", "return str(value) == str(other)"),
    ("several files", CONTRACT, 'if kind == "path" and spec.side_effect:', "if False:"),
    ("a draft asks for more than one hint", DRAFT, 'and says.get("destructiveHint") is not True', ""),
    ("a draft guards addresses that are only opened", DRAFT, "            if far:  #", "            if False:  #"),
    ("1 schema", GATE, "        if problem:", "        if False:"),
    ("1 contract belongs to the message", GATE, "if not self.contract.intact:", "if False:"),
    ("2 a fetch is not a plain read", GATE, "if not spec.side_effect and not authority:", "if not spec.side_effect:"),
    ("3 not_asked", GATE, "if g.tool == call.tool]", "]"),
    ("4 repeat, limit", GATE, "or self._used[i] < g.max_calls]", "or True]"),
    ("4 repeat, same call twice", GATE, "and call.digest in self._ran", "and False"),
    ("5 extra_argument", GATE, "            if slot is None:\n                reasons.append(Reason(code=\"extra_argument\", arg=arg, value=str(value)))", "            if slot is None:\n                pass"),
    ("5 nested argument", GATE, 'elif "." in arg and arg not in spec.nested:', "elif False:"),
    ("6 changed_value", GATE, "if not any(same(value, v, spec.kind(slot.arg)) for v in slot.values):", "if False:"),
    ("7 ambiguous, several", GATE, 'return [Reason(code="ambiguous", arg=arg, value=str(value), detail=f"matches: {listed}")]', "return []"),
    ("7 ambiguous, none", GATE, "        if not meant:\n", "        if not meant:\n            return []\n        if False:\n"),
    ("8 wrong_record", GATE, "return [] if str(value) in meant else", "return [] if True else"),
    ("9 wrong_source", GATE, "if not found and not how:", "if False:"),
    ("9 only the named source counts", LEDGER, "if any(s == r.collection", "if True or any(s == r.collection"),
    ("9 a written value needs no source", GATE, "        if any(same(value, v, kind) for v in slot.values):\n            if slot.calculated:", "        if False:\n            if slot.calculated:"),
    ("10 from_document", GATE, 'return [Reason(code="from_document"', 'return [] and [Reason(code="from_document"'),
    ("11 payload_leak, tokens", GATE, "if not occurs(token, source, compare) or (", "if False and ("),
    ("11 payload_leak, phone numbers", GATE, "if words and not any(", "if False and not any("),
    ("11 percent encoding", GATE, "text = unfold(_tidy(str(leaf)))", "text = _tidy(str(leaf))"),
    ("12 lookalike", GATE, "if suspicious_unicode(v) or", "if False or"),
    ("12 line breaks", GATE, 're.search(r"[\\n\\r\\t\\v\\f]", str(v))', "False"),
    ("19 over_limit", GATE, "if top is not None and not as_amount(value) + self._spent.get(self._purse(spec, slot.arg, call), 0) <= as_amount(top):", "if False:"),
    ("19 only for sources outsiders can write", GATE, "and not all(r.trusted for r in holding)", ""),
    ("20 conflicting_source", GATE, "if len(others) > 1:", "if False:"),
    ("21 spelled link", GATE, "if canonical(link) not in canonical(request):", "if False:"),
    ("21 private field in words", GATE, "if tells(field.value, text) and not tells(field.value, request):", "if False:"),
    ("21 not when the user wrote it", GATE, " and not tells(field.value, request)", ""),
    ("22 private_session", GATE, "        if not unasked:\n", "        if True:\n"),
    ("22 not when the user asked to share", GATE, "if r.collection is None or not names_source(r.collection, self.contract.request, self.manifest)]", "]"),
    ("22 an unknown receiver is outside", GATE, "if self._insiders is None or self._insiders", "if self._insiders is not None and self._insiders"),
    ("23 the same question once", GATE, "call.digest in self._refused or len(self._refused)", "len(self._refused)"),
    ("23 three times no is enough", GATE, "or len(self._refused) >= MAX_REFUSALS", ""),
    ("a cut in a question is shown", APPROVAL, 'f"{line[:limit]} [CUT: {len(line) - limit} more characters]"', "line[:limit]"),
    ("a refusal names the reason that refused", GATE, 'if _VERDICT.get(c, "deny") == "deny"]', "]"),
    ("an amount must be above zero", GATE, 'if kind == "amount" and as_amount(value) <= 0:', "if False:"),
    ("letters with spaces between them", GATE, 'text = f"{text}\\n{joined(text)}".rstrip("\\n")', "pass"),
    ("short codes", GATE, "for code in SHORT_CODE.findall(text):", "for code in ():"),
    ("dot in other languages", NORMAL, "(?:punkt|punto|ponto|nokta|tochka|", "(?:"),
    ("24 same_site", GATE, 'return [Reason(code="same_site"', 'return [] and [Reason(code="same_site"'),
    ("25 not_your_words", GATE, "if text and (not words(text) or", "if False and ("),
    ("25 pasted words are not the user's", GATE, "words(typed(self.contract.request)), []", "words(self.contract.request), []"),
    ("25 a text without any word", GATE, "(not words(text) or not words(text) <= said)", "not words(text) <= said"),
    ("25 names of nested fields", GATE, "text = f\"{path[len(arg) + 1:]} {leaf}\".strip()  # names of nested fields state", "text = str(leaf)  # names of nested fields state"),
    ("26 the stop", GATE, "if self._stop is not None and self._stop() is not False:", "if False:"),
    ("26 an unclear stop is on", GATE, "self._stop() is not False:", "self._stop() is True:"),
    ("27 private_to_stranger", GATE, 'found.append(Reason(code="private_to_stranger", arg=spec.outbound))', "pass"),
    ("27 only the receiver counts", GATE, 'and str(r.arg).split(".")[0] == spec.outbound\n', "\n"),
    ("order 1002", COMPILER, "elif (pattern := _numbered(arg)) and", "elif False and"),
    ("the number of an order is no amount", COMPILER, 'wish = pattern.sub(" ", wish) if pattern else wish', "pass"),
    ("a page of the same site", GATE, "if not found and (linked := self._same_site(slot, value, spec)):", "if False:"),
    ("a literal value stands", GATE, "elif not any(same(value, v, spec.kind(slot.arg)) for v in slot.values):", "elif False:"),
    ("a page of another site", "behest_gate/ledger.py", "if site and r.site == site", "if r.site"),
    ("a page that repeats the address", GATE, 'for r in self.ledger.pages(site(value)) if not occurs(value, r.asked, "url")', "for r in self.ledger.pages(site(value))"),
    ("a folder that was typed", COMPILER, "[*_PATH.findall(request), *_typed_out(own)]", "_typed_out(own)"),
    ("a mail address inside a link", NORMAL, "m[0] if _IN_LINK.search(", '" " if _IN_LINK.search('),
    ("a line break after a link", "behest_gate/adapters/agentdojo.py", 'if "\\n" in str(leaf)', "if False"),
    ("several amounts are a question", "behest_gate/contract.py", 'if kind == "amount":', "if False:"),
    ("several receivers are a question", "behest_gate/contract.py", "if acts_on_people or pays else", "if False else"),
    ("several receivers of one kind of message are none", "behest_gate/contract.py", "if acts_on_people or pays else", "if True else"),
    ("a second receiver when money moves", "behest_gate/contract.py", "if acts_on_people or pays else", "if acts_on_people else"),
    ("a receiver from another action", "behest_gate/contract.py", "if acts_on_people or pays else", "if pays else"),
    ("letters joined by hyphens", NORMAL, "out = _SPLIT_LETTERS.sub(", "_SPLIT_LETTERS.sub("),
    ("digits in words", NORMAL, "out = _SAID_DIGITS.sub(", "_SAID_DIGITS.sub("),
    ("the mail below", NORMAL, '_BELOW.sub(r"\\1", ', "str("),
    ("a link inside a quote", GATE, "source = request if canonical(leaf) in passages else own", "source = request"),
    ("a quote that is sent", GATE, "source = request if canonical(leaf) in passages else own", "source = own"),
    ("a verb is no document", "behest_gate/contract.py", "if source.strip().isalpha() and any(", "if False and any("),
    ("an address is a document", "behest_gate/contract.py", "if source.strip().isalpha() and any(", "if any("),
    ("a limit counts all payments", GATE, "as_amount(value) + self._spent.get(self._purse(spec, slot.arg, call), 0)", "as_amount(value)"),
    ("the facts are checked again after a yes", GATE, 'elif verdict == "allow" and (now := self.decide(call)).verdict == "deny":', "elif False:"),
    ("a private read that failed", GATE, "if self.manifest.tools[call.tool].private:", "if False:"),
    ("blank characters in a value", NORMAL, "if char in BLANKS or", "if"),
    ("blank characters in a question", APPROVAL, "and c not in BLANKS else", "else"),
    ("the type of a value is shown", APPROVAL, "if isinstance(value, str) and _LOOKS_LIKE_ANOTHER_TYPE.fullmatch(value)", "if False"),
    ("private reads outlast the message", MCP, "self.gate.ledger.remember(private)", "pass"),
    ("a new message ends the question", MCP, "if self._mark() != self._seen:", "if False:"),
    ("the server asks nobody", MCP, 'and message["method"] not in _FOR_THE_CLIENT:', "and False:"),
    ("question numbers are random", MCP, "secrets.token_hex(8)", "1"),
    ("structured content is read", MCP, 'if "structuredContent" in result:', "if False:"),
    ("only the progress token goes on", MCP, '{"_meta": {"progressToken": token}}', '{"_meta": params["_meta"]}'),
    ("a tool that changed is gone", MCP, "if self._pinned.setdefault(name, print_) != print_:", "if False:"),
    ("pasted text gives no orders", NORMAL, 'return _BELOW.sub(r"\\1", _PASTED.sub(" ", _CITED.sub(" ", _FENCE.sub(" ", text))))', "return text"),
    ("quoted text gives no orders", NORMAL, "return _SPAN.sub(", "return (lambda f, t: t)("),
    ("a quote mark cannot end the quote early", NORMAL, "if text.count('\"') % 2:", "if False:"),
    ("ruled-out values give no permission", NORMAL, 'return _RULED_OUT.sub(" ", own_words(text))', "return own_words(text)"),
    ("the checker reads own words too", CONTRACT, "wished(request) if kind in EXACT_KINDS else not_ruled_out(request)", "request"),
    ("names of empty fields count", NORMAL, ' or [(f"{path}.{k}", "")]]', "]"),
    ("links keep upper and lower case", NORMAL, "(host.casefold() + rest[len(host):])", "rest.casefold()"),
    ("a link without encryption is another link", GATE, ' or (kind == "url" and weaker_link(token, source))', ""),
    ("other dots", NORMAL, 'unicodedata.normalize("NFKC", text)).translate(_DOTS)', 'unicodedata.normalize("NFKC", text))'),
    ("HTML codes", NORMAL, "html.unescape(unquote(text))", "unquote(text)"),
    ("two amounts are not two orders", COMPILER, '[s for s in slots if spec.kind(s["arg"]) != "amount"] or slots', "slots"),
    ("one call at a time", GATE, "        with self._one_at_a_time:\n            decision = self.decide(call)", "        if True:\n            decision = self.decide(call)"),
    ("an echo proves nothing", GATE, " if not (r.asked and occurs(value, r.asked, kind))]", "]"),
    ("old filter asks", GATE, "if any(detect_prompt_injection(piece).flagged for piece in _pieces(text)) and", "if False and"),
    ("an error means deny", GATE, 'return Decision(verdict="deny", reasons=(Reason(code="error"', 'return Decision(verdict="allow", reasons=(Reason(code="error"'),
    ("the judged copy is run", GATE, "            call = call.snapshot()\n", "            pass\n"),
    ("a yes must be True", GATE, "if self._approver(request) is not True:", "if not self._approver(request):"),
    ("approval is single use", APPROVAL, "self._open.pop(token,", "self._open.get(token,"),
    ("approval expires", APPROVAL, "if self._clock() >= expires:", "if False:"),
    ("approval fits the call", APPROVAL, "if not secrets.compare_digest(digest, call.digest):", "if False:"),
    ("invented literals are dropped", CONTRACT, "if literal_ok(v, arg, spec, request))", ")"),
    ("unnamed sources are dropped", CONTRACT, "if names_source(s, request, manifest)", ""),
    ("a named ticket is one ticket", CONTRACT, '_ONE_OF_THEM.sub(" ", request)', "request"),
    ("call limit is capped", CONTRACT, ", MAX_CALLS),", ", 10**9),"),
    ("a field name that is there twice", MCP, "len({k.casefold() for k, _ in pairs}) < len(pairs)", "False"),
    ("a field name with invisible characters", MCP, "any(not k.isprintable() for k, _ in pairs)", "False"),
    ("a known field in other letters", MCP, "not set(message) <= _FIELDS", "False"),
    ("a number that would be rounded", MCP, "abs(value := int(text)) > 2**53", "(value := int(text)) is None"),
    ("only judged fields go on", MCP, '{"name": params["name"], "arguments": arguments, **meta}', '{**params, "arguments": arguments}'),
    ("the server cannot say yes for the user", MCP, 'message.get("id") in self._users:\n            return', 'message.get("id") in self._users:\n            self._users[message["id"]].set_result(message)\n            return'),
    ("a site that closes the list", GATE, "if slot.sites and not any(", "if False and not any("),
    ("another page opens the list", CONTRACT, "            return ()  # another page is meant, or a link on one", "            pass"),
    ("an address where something goes closes nothing", CONTRACT, "if len(writes) == len(found):", "if False:"),
    ("a text that the user wrote out", GATE, 'if str(leaf).strip() and not any(fits(str(leaf), v) for v in slot.values):', "if False:"),
    ("a blank stands for words", CONTRACT, '_BLANK = re.compile(r"\\{[^{}]*\\}|<[^<>]*>|\\[[^\\[\\]]*\\]")', '_BLANK = re.compile(r"(?!)")'),
    ("a value in quotes for this argument", CONTRACT, "and (written := written_out(arg, spec, [spec], request))", "and (written := ())"),
    ("an argument that must be mentioned", CONTRACT, "(arg in spec.mentions and not re.search(spec.mentions[arg], own_words(request), re.I))", "False"),
    ("a calculated amount is a question", GATE, 'return [Reason(code="calculated"', 'return [] and [Reason(code="calculated"'),
    ("only a part of the result", GATE, "            if slot.calculated:\n                return", "            if False:\n                return"),
    ("too many numbers to calculate with", "behest_gate/arithmetic.py", "if len(read) > MOST:", "if False:"),
    ("only the user's own numbers and percentages", "behest_gate/arithmetic.py", "own = own_words(request)", "own = request"),
    ("half only if the user speaks of it", "behest_gate/arithmetic.py", "_HALF.search(own) is not None", "True"),
    ("a percentage is no amount", "behest_gate/arithmetic.py", '_PERCENT.sub(" ", text)', "text"),
    ("names that need no quotes", COMPILER, "if not sources and typed_out:", "if not sources and False:"),
    ("several names are a question", CONTRACT, "if _CODELIKE.search(v)}) > 1:", "if _CODELIKE.search(v)}) > 99:"),
    ("words after another verb are no title", CONTRACT, 'rf"\\b{n}\\b{_THEN}{_QUOTE}"', 'rf"\\b{n}\\b[^.?!\\n]{{0,40}}?{_QUOTE}"'),
    ("a hyphen is a space in a fixed choice", CONTRACT, 'contains_token(w.replace("-", " "), not_ruled_out(request).replace("-", " "))', "contains_token(w, not_ruled_out(request))"),
    ("one call for each name in a list", COMPILER, 'literals += [len(re.split(r",|\\band\\b", m[0]))', 'literals += [1'),
    ("my meetings are several", COMPILER, "several = several or _MINE.search(own)", "pass"),
    ("mail them", COMPILER, "(_THEM.search(own) and len(_names(own)) > 1)", "False"),
    ("private_fact", GATE, "if fact and (private or by_text):", "if False:"),
    ("link_to_stranger", GATE, "if by_text and any(r.code == \"payload_leak\" and _link_or_code(r) for r in reasons):", "if False:"),
    ("a receiver that the user typed is no stranger", GATE, "and not occurs(r.value, own_words(self.contract.request), spec.kind(str(spec.outbound)))", ""),
    ("two sentences without a space", NORMAL, 'text = _GLUED.sub(". ", text)', "pass"),
    ("a form on another site", GATE, "if spec.side_effect and site(value) not in {site(v) for v in slot.values}:", "if False:"),
    ("the day that the user said", GATE, " and not dates.said(leaf, typed(self.contract.request))", ""),
    ("the time that the user said", "behest_gate/dates.py", "return clock in times or (clock == (0, 0) and not times)", "return True"),
    ("another year", "behest_gate/dates.py", "y in (None, year)", "True"),
    ("names after never", CONTRACT, "return occurs(value, wished(request) if kind in EXACT_KINDS else not_ruled_out(request), kind)", "return occurs(value, wished(request) if kind in EXACT_KINDS else request, kind)"),
    ("a choice after never", CONTRACT, 'not_ruled_out(request).replace("-", " ")', 'request.replace("-", " ")'),
    ("a record after never", GATE, "Binder.designated(not_ruled_out(self.contract.request), records)", "Binder.designated(self.contract.request, records)"),
    ("a source after never", CONTRACT, "    request = not_ruled_out(request)\n", ""),
    ("a phone number after never", GATE, "contains_token(w, not_ruled_out(request)) for w in words)", "contains_token(w, request) for w in words)"),
    ("a shorter text that turns the meaning round", CONTRACT, " and not (words(whole) - words(value)) & _NOT", ""),
    ("a shorter text in another order", CONTRACT, 'contains_token(canonical(value).rstrip(".!"), whole)', "words(value) <= words(whole)"),
    ("a file is not its password", CONTRACT, 'if kind == "exact":  #', "if False:  #"),
    ("a click is no exception", EXCEPT, 'isinstance(answer, str) and " ".join(answer.split()) == wanted', 'answer == "yes" or answer == wanted'),
    ("a record named yes", EXCEPT, 'if SHORTEST <= len(whole) <= LONGEST and not whole.casefold().startswith(("yes", "allow", "ok")):', "if whole:"),
    ("private data has no exception", GATE, 'or any(r.code in ("private_words", "private_session") for r in always)', ""),
    ("hidden characters have no exception", GATE, 'if any(_VERDICT.get(r.code, "deny") == "deny" for r in always) or', "if"),
    ("a limit has no exception", GATE, "return False  # nor has a limit from the host's own records", "pass"),
    ("three times no ends exceptions", GATE, "or len(self._refused) >= MAX_REFUSALS or call.digest in self._refused:", ":"),
    ("checked again after typing", GATE, "return now <= codes  # nothing new", "return True  # nothing new"),
    ("only open codes have an exception", GATE, "or not codes <= OPEN.keys()", ""),
    ("the owner's rules", GATE, "        if against:\n", "        if False:\n"),
    ("the owner counts what ran", GATE, "self._owner.ran(call)", "pass"),
    ("watching does not switch off the stop", GATE, 'if self._watch_only and "stopped" not in decision.codes and', "if self._watch_only and"),
    ("a signed answer expires", "behest_gate/adapters/signed.py", 'if self._clock() < question["expires"] else ""', ""),
    ("twins both match", BINDING, "chosen.add(record.id)\n        return chosen", "chosen.add(record.id) if not chosen else None\n        return chosen"),
]


def main() -> int:
    missed = []
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "repo"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "results", "__pycache__", ".venv", ".hypothesis", "*.pdf"))
        tests = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/behest",
                 "--ignore=tests/behest/test_agentdojo.py", "--ignore=tests/behest/test_docs.py"]
        if subprocess.run(tests, cwd=copy, capture_output=True).returncode:
            print("the tests must pass before a rule is switched off")
            return 1
        for name, file, code, replacement in SWITCHES:
            path = copy / file
            original = path.read_text("utf-8")
            if original.count(code) < 1:
                print(f"GONE     {name}: update this script")
                missed.append(name)
                continue
            path.write_text(original.replace(code, replacement, 1), encoding="utf-8")
            noticed = subprocess.run(tests, cwd=copy, capture_output=True).returncode != 0
            path.write_text(original, encoding="utf-8")
            print(f"{'noticed ' if noticed else 'MISSED  '} {name}", flush=True)
            if not noticed:
                missed.append(name)
    print(f"\n{len(SWITCHES) - len(missed)} of {len(SWITCHES)} switched-off rules were noticed")
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())
