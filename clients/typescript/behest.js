/**
 * Behest for TypeScript and JavaScript. It talks to `python -m behest_gate serve TOOLS.yaml ACCESS.yaml` on this computer.
 *
 *   const user = new Person("http://127.0.0.1:8787", personKey);
 *   const agent = await user.says("Refund 20 dollars on order ORD-1001.");
 *   const issueRefund = agent.guard("issue_refund", (a) => shop.refund(a));
 *   await issueRefund({ order_id: "ORD-1001", amount: 20 });   // runs, or throws Blocked
 *
 * Needs nothing but fetch: Node 22.6 or newer, Deno or Bun. Not for web pages: a key does not belong there, and the service refuses calls from pages.
 */
/** Thrown instead of running the tool. The text is safe to show to the model. */
export class Blocked extends Error {
    name = "Blocked";
}
async function send(base, key, method, path, body) {
    const reply = await fetch(base.replace(/\/+$/, "") + path, {
        method, redirect: "error",
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
    });
    const answer = await reply.json().catch(() => ({}));
    if (!reply.ok)
        throw new Error(answer.error ?? `Behest answered ${reply.status}`);
    return answer;
}
/** What only the person may do. Keep this object away from the agent. */
export class Person {
    #base;
    #key;
    /** All that the last message can change, in plain words. */
    can = "";
    constructor(base, key) {
        this.#base = base;
        this.#key = key;
    }
    /** Pass on exactly what the user typed, never a text that a model wrote. */
    async says(text) {
        const { can, agent_key } = await send(this.#base, this.#key, "POST", "/v1/message", { text });
        this.can = can;
        return new Agent(this.#base, agent_key);
    }
    async questions() {
        return (await send(this.#base, this.#key, "GET", "/v1/desk")).questions;
    }
    /** true or false, or for a question with `typing` what the person typed. */
    async answer(id, value) {
        await send(this.#base, this.#key, "POST", "/v1/answer", { id, value });
    }
    async stopEverything(on = true) {
        await send(this.#base, this.#key, "POST", "/v1/stop", { on });
    }
}
export class Agent {
    #base;
    #key;
    constructor(base, key) {
        this.#base = base;
        this.#key = key;
    }
    /** Wrap a tool. Give the agent only what this returns. If Behest cannot be reached, the tool does not run. */
    guard(tool, run) {
        return async (given) => {
            const pinned = JSON.parse(JSON.stringify(given)); // what is judged is what runs, also if somebody changes the object meanwhile
            let call = await send(this.#base, this.#key, "POST", "/v1/decide", { tool, arguments: pinned });
            while (call.state === "wait")
                call = await send(this.#base, this.#key, "GET", `/v1/calls/${call.id}`);
            if (call.state !== "run")
                throw new Blocked(call.message);
            try {
                const result = await run(pinned);
                await send(this.#base, this.#key, "POST", "/v1/ran", { id: call.id, result: result ?? null });
                return result;
            }
            catch (problem) {
                await send(this.#base, this.#key, "POST", "/v1/ran", { id: call.id, error: String(problem) }).catch(() => undefined);
                throw problem;
            }
        };
    }
}
