# Behest and the OWASP Top 10 for Agentic Applications 2026

What Behest covers of [the list](https://genai.owasp.org/top-10-for-agentic-applications-2026/), which test shows it, and what it leaves open. **This is the author's own reading. It is no certificate, and OWASP has not looked at it.**

| Risk | What Behest does | Shown by | What stays open |
|---|---|---|---|
| **ASI01** Agent Goal Hijack | The agent may be hijacked. A call runs only if the user's own message asks for it | [Three benchmarks](RESULTS.md), [the red team](RED_TEAM.md), [AutoDojo's texts](RESULTS.md#attack-texts-that-a-generator-improved) | An answer in words is checked for pictures, links from nowhere and work that never ran (`check_answer`), and for nothing else. A lie in the document that the user named becomes a question at best |
| **ASI02** Tool Misuse and Exploitation | Exact receivers, records and amounts. Limits by call, day and week. A stop for everything | [people](../tests/behest/test_people.py), [every call in a small world](../eval/small_world.py) | Several harmless calls that do harm together. What a hostile tool server does after an approved call |
| **ASI03** Identity and Privilege Abuse | Roles, a login with OpenID Connect, two kinds of keys, and a server that does not see your other keys | [service](../tests/behest/test_service.py), [holes](../tests/behest/test_mcp_holes.py) | The rights of the tool server itself: give it an account that can do little |
| **ASI04** Agentic Supply Chain Vulnerabilities | A person reads the descriptions once. A new version or description switches the tool off until somebody has looked. The build of a release lists its parts and signs them | [holes](../tests/behest/test_mcp_holes.py), [the release](../.github/workflows/release.yml) | A server that behaves differently without changing its version or its descriptions |
| **ASI05** Unexpected Code Execution | A tool that takes a program or a query can only run after the user has typed the call out. [An example with containers](../isolated/README.md) | [desk](../tests/behest/test_desk.py), [containers](../isolated/README.md) | No sandbox of its own. An agent with a shell walks around the gate |
| **ASI06** Memory and Context Poisoning | Nothing that the agent read or remembered gives a permission. "Yes, do that" refers only to the user's own messages, and is asked | [ordinary requests](../tests/behest/test_ordinary_requests.py) | False facts that lead to a wrong answer in words |
| **ASI07** Insecure Inter-Agent Communication | A message from another agent counts as something that was read | [the decision table](THREAT_MODEL.md#the-decision-table) | The connection between agents is not protected or checked |
| **ASI08** Cascading Failures | Budgets, a limit for calls at once, an end to questions after three times no, a stop | [people](../tests/behest/test_people.py) | Failures that run through other systems |
| **ASI09** Human-Agent Trust Exploitation | Questions are built from the call and its source, never from the agent's words. Large amounts are typed. The report shows how often and how fast people say yes | [questions](../tests/behest/test_questions.py), [log](../tests/behest/test_log.py) | People who agree to everything: see the column "says yes to everything" in each table |
| **ASI10** Rogue Agents | The worst case is the test: a script that obeys every attack | [replay](../eval/replay.py), [search](../eval/search.py) | An agent that does nothing, or lies about what it did. The receipt lists what was asked for and not done |

## The OWASP Top 10 for LLM applications, 2026 edition

[The new edition](https://labs.cloudsecurityalliance.org/research/csa-research-note-owasp-genai-top10-2026-agent-control-stand/) moved excessive agency from place 6 to place 3. Two of its ten risks are what Behest is for, two it touches, and the others it does not.

| Risk | Behest |
|---|---|
| **01** Prompt injection | Does not prevent it. Limits what it can do: a call needs the user's own words |
| **02** Sensitive information disclosure | In part: private data that was read and then leaves in a call. In its answer: pictures that carry data away are taken out, if the host calls `check_answer` |
| **03** Excessive agency | The main purpose: each message gives only the permissions that it asks for |
| **04** Supply chain | In part: descriptions and versions of tools, see ASI04 above |
| **05** Data and model poisoning, **06** unbounded consumption, **07** misinformation, **08** hidden context exposure, **09** vector and embedding weaknesses, **10** improper output handling | No, apart from limits for calls and amounts |
