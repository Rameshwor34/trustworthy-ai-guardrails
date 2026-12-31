# Behest for a team or a company

Everything here is optional and off until you write it into the setup file. Each part has tests, and we name them. No company has run it yet, so test it on your own data first.

## Before you connect anything

```bash
python -m behest_gate init tools.yaml --functions functions.json                    # the function list that you give the model: OpenAI, Anthropic or MCP
python -m behest_gate replay tools.yaml old-chats.jsonl --html report.html          # what Behest would have done in conversations that you already have
```

Nothing runs and nothing leaves your computer. The file holds one conversation in each line, as a list of messages of the OpenAI or Anthropic API. For each call that would have been stopped or asked, the report shows what the user had written,
what the agent called, and where the agent had read the value. Whether the stop was right is for you to say: only you know what the user wanted. Try it with [four invented conversations](../examples/replay/).

The list drafted from functions guesses from a tool's name whether it only reads, because nobody says so there. Read the line with CHECK. Budgets for a day or a week are not counted, and an answer of the agent is never taken for the user's word.
With `--audit new-log.jsonl` you can also use `why`, `learn` and `report` on the result.

## Before you start

```bash
python -m behest_gate init tools.yaml --env CRM_TOKEN -- YOUR SERVER COMMAND   # drafts the list and shows each description that the model would get
python -m behest_gate check tools.yaml                                         # says in plain words what the setup means
python -m behest_gate mcp tools.yaml --desk --watch --audit logs/ -- YOUR SERVER COMMAND   # one week of watching: nothing is stopped, everything is written down
python -m behest_gate report logs/ --html report.html                          # what would have been stopped, asked and allowed
```

`init` also writes `tools.lock.json`: the descriptions that a person has read, and the version of the server. **The agent sees only these tools, and only while they stay as they were.** After an update,
`python -m behest_gate read tools.yaml -- YOUR SERVER COMMAND` shows what changed and asks for a yes. A description that gives orders to the model is not shown at all.

The tool server sees the everyday variables of the computer and those that `environment:` names. It does not see your other keys.

A word in the setup that nobody knows is an error. `owners:` in place of `owner:` stops the start and says what was meant.

## The setup file

```yaml
tools: {}                             # drafted by init. Add `undo: "no"`, or how to take it back: the user sees it in each question
environment: [CRM_TOKEN]              # variables that the tool server may see
owner:                                # rules that hold for every message. They can only refuse or ask for more, never allow
  never: [delete_all]
  most: {pay.amount: 5000}            # one call
  per_hour: {send_mail: 20}
  per_day: {pay.amount: 20000}        # all calls together, in 24 hours
  per_week: {pay.amount: 60000}
  typed_above: {pay.amount: 500}      # the user types the amount and the receiver, a click is not enough
  two_people_above: {pay.amount: 2000}
  store: behest.db                    # keeps the counts over restarts, and for several gates at once
  roles:
    trainee: {most: {pay.amount: 100}, never: [close_account]}
    manager: {}                       # a role that is not in the list may change nothing
user: {name: maria, role: manager}    # for one person on one computer. `serve` takes it from the login instead
approvals:                            # questions go to your chat or approval app. Only a signed answer counts
  url: https://approvals.example.com/behest
  key: approvals.pub
  second_url: https://approvals.example.com/finance
  second_key: finance.pub
  second_names: [omar, lin]           # who may be the second person. Never the one who asked, nor the one who said yes first
hide:                                 # neither the agent nor the log sees these
  known: [keys, passwords, cards, accounts, emails]
  patterns: {customer number: 'C-\d{6}'}
resources: listed                     # listed, all or none. "listed" means that the server itself has to offer an address first
size: {result: 2000000, calls: 32, seconds: 300, outgoing: 20000}   # outgoing: characters that may go to outsiders in one session
log: {keep_days: 90, messages: true}
```

`undo` and `hide` are worth it for everybody. A hidden value is found by its pattern only, so a password without the word "password" beside it stays visible.

## Several servers behind one desk

```yaml
# all.yaml
servers:
  notes: {command: [npx, -y, "@modelcontextprotocol/server-filesystem", /home/me/notes], setup: notes.yaml}
  shop: {command: [python, shop_server.py], setup: shop.yaml}
owner: {most: {shop__refund.amount: 100}}
```

`python -m behest_gate mcp all.yaml --desk` starts them all. Tools are called `notes__write_file` and `shop__refund`. The user writes one message for all of them, and private data from one server counts when something leaves through another.
Resources and prompts are passed on only with a single server.

## Over the network, for a team, and for other languages

```bash
python -m behest_gate key                                   # a key for one person; only its hash goes into the access file
python -m behest_gate serve tools.yaml access.yaml --audit logs/ -- YOUR SERVER COMMAND
```

```yaml
# access.yaml
people:
  maria: {key_sha256: ..., role: manager}
identity:                             # or your login, with OpenID Connect: RS256 or ES256
  issuer: https://login.example.com
  audience: behest
  keys: https://login.example.com/jwks.json
  name_claim: email
```

Each person has a message, permissions, questions, a log name and a tool server of their own. **There are two kinds of keys.** The person's key says what is wanted and answers questions. The agent's key, which `/v1/message` hands out,
can only ask for tool calls. An agent that holds the person's key can speak for the person, so never give it that one.

| Who | Request | What it does |
|---|---|---|
| person | `POST /v1/message` `{"text"}` | what the user typed. Answers with everything this can change, and the agent's key |
| person | `GET /v1/desk`, `POST /v1/answer` `{"id", "value"}`, `POST /v1/stop` `{"on"}` | questions, answers, the stop |
| agent | `POST /mcp` | MCP over HTTP, one message in and one reply out |
| agent | `POST /v1/decide` `{"tool", "arguments"}`, `GET /v1/calls/ID`, `POST /v1/ran` | for a program that runs its tools itself |

It listens on this computer only. Another address needs `--certificate` and `--certificate-key`. Calls from web pages are refused.

**Taking rights away:** `python -m behest_gate revoke access.yaml maria`, or change the file by hand. A running service notices it with the next call, closes the person's tool server and ends open questions. A damaged access file lets nobody in. Each message has an agent key of its own, which ends
with the next message or after eight hours; the key before it can still report what happened, and nothing else. Two people with the same name, one from the file and one from the login, are two people.

**Looking after it:** `/healthz` says that it runs, `/readyz` that it could work, and `/metrics` counts calls, answers, people, open questions and lost log lines, without names. [deploy/](../deploy/compose.yaml) has a container without administrator rights and a door with a certificate; `python deploy/check.py` builds and asks it.

**How fast it is with long texts.** One process on a small cloud machine, so take it as an order of size. The first question about a text takes it apart, and later ones look it up.

<!-- results:speed_long -->
| Length | First question about a text that was read | The next one | A mail of this length, checked each time |
| --- | --- | --- | --- |
| 20,000 characters | 9.4 ms | 0.3 ms | 42.5 ms |
| 100,000 characters | 47.3 ms | 0.4 ms | 141.1 ms |
| 1,000,000 characters | 478.7 ms | 0.4 ms | 1265.8 ms |
<!-- /results -->

**TypeScript and JavaScript:** [behest-client](../clients/typescript/README.md) is one file without dependencies, for Node 18 or newer. Each release from 5.1.0 on has it as `behest-client-VERSION.tgz`, and `npm install` takes the address of that file. It is not on npm.

```ts
const user = new Person("http://127.0.0.1:8787", personKey);
const agent = await user.says("Refund 20 dollars on order ORD-1001.");
const refund = agent.guard("issue_refund", (a: { order_id: string; amount: number }) => shop.refund(a));
```

## Approval from somewhere else

[remote.py](../behest_gate/remote.py) says exactly what is sent. Behest posts the question, then asks for the answer until it comes or the time is over. The answer must be signed with Ed25519 for this very question, so the web address itself cannot invent a yes.
`python -m behest_gate.adapters.signed keygen` makes a pair of keys. An address that is down, a wrong signature or no answer in time means that nobody could be asked, and the call does not run. You have to connect your own chat tool; we have built and tested only a small stand-in for one.

## The log

`--audit logs/` writes one file a day, `--audit log.jsonl` a single one. Several gates may share it.

- **No action without a record.** The line "start" is written before a tool runs. If the disk is full, the tool does not run.
- Each line holds the time, the session, the person and role, the version of the setup, the call, the reasons, and every answer with the seconds it took.
- Each line carries the hash of the one before. `--key` also signs each line, so a history that somebody wrote anew does not pass `verify --public`. Lines cut from the end can only be noticed with the last hash: send it elsewhere with `--lines` or `--otlp`.
- `--otlp https://collector.example.com/v1/logs` sends each decision as an OpenTelemetry log record, `--lines file` as one flat JSON object. Both leave out the arguments, because they can hold personal data. A collector that is down never stops the gate.

```bash
python -m behest_gate report logs/              # calls, stops and questions by day and by tool, and how often and how fast people say yes
python -m behest_gate why logs/ 118             # one decision in plain words
python -m behest_gate learn logs/ tools.yaml    # words of refused requests that could become triggers. A person decides
python -m behest_gate export logs/ --lines -
python -m behest_gate verify logs/ --head HASH --public log.pub
```

`report` says so if people agree to nearly everything, or answer faster than anybody can read.

## Where each part is tested

[The holes in the MCP path](../tests/behest/test_mcp_holes.py), [the log and the reports](../tests/behest/test_log.py), [budgets, roles, the second person and async tools](../tests/behest/test_people.py),
[the service, the login, remote approval and TypeScript](../tests/behest/test_service.py), [everyday words and other languages](../tests/behest/test_ordinary_requests.py), [old conversations](../tests/behest/test_old_chats.py).

## Not there yet

- One process holds everything. There is no version that runs on several machines at once, apart from a shared log folder and a shared `store`.
- The service speaks plain request and reply. A client that insists on a stream (SSE) does not work with `/mcp`.
- No single sign-on page, no user interface for administrators, no Slack or Teams app.
- No security review by anybody but the author, and no certificate.
