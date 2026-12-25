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

export type Arguments = Record<string, unknown>;
export interface Question { id: string; text: string; typing: boolean }

/** Thrown instead of running the tool. The text is safe to show to the model. */
export class Blocked extends Error {
  override name = "Blocked";
}

async function send(base: string, key: string, method: string, path: string, body?: unknown): Promise<any> {
  const reply = await fetch(base.replace(/\/+$/, "") + path, {
    method, redirect: "error",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const answer = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(answer.error ?? `Behest answered ${reply.status}`);
  return answer;
}

/** What only the person may do. Keep this object away from the agent. */
export class Person {
  readonly #base: string;
  readonly #key: string;
  /** All that the last message can change, in plain words. */
  can = "";

  constructor(base: string, key: string) {
    this.#base = base;
    this.#key = key;
  }

  /** Pass on exactly what the user typed, never a text that a model wrote. */
  async says(text: string): Promise<Agent> {
    const { can, agent_key } = await send(this.#base, this.#key, "POST", "/v1/message", { text });
    this.can = can;
    return new Agent(this.#base, agent_key);
  }

  async questions(): Promise<Question[]> {
    return (await send(this.#base, this.#key, "GET", "/v1/desk")).questions;
  }

  /** true or false, or for a question with `typing` what the person typed. */
  async answer(id: string, value: boolean | string): Promise<void> {
    await send(this.#base, this.#key, "POST", "/v1/answer", { id, value });
  }

  async stopEverything(on = true): Promise<void> {
    await send(this.#base, this.#key, "POST", "/v1/stop", { on });
  }
}

export class Agent {
  readonly #base: string;
  readonly #key: string;

  constructor(base: string, key: string) {
    this.#base = base;
    this.#key = key;
  }

  /** Wrap a tool. Give the agent only what this returns. If Behest cannot be reached, the tool does not run. */
  guard<A extends Arguments, R>(tool: string, run: (given: A) => R | Promise<R>): (given: A) => Promise<R> {
    return async (given: A): Promise<R> => {
      const pinned = JSON.parse(JSON.stringify(given)) as A; // what is judged is what runs, also if somebody changes the object meanwhile
      let call = await send(this.#base, this.#key, "POST", "/v1/decide", { tool, arguments: pinned });
      while (call.state === "wait") call = await send(this.#base, this.#key, "GET", `/v1/calls/${call.id}`);
      if (call.state !== "run") throw new Blocked(call.message);
      try {
        const result = await run(pinned);
        await send(this.#base, this.#key, "POST", "/v1/ran", { id: call.id, result: result ?? null });
        return result;
      } catch (problem) {
        await send(this.#base, this.#key, "POST", "/v1/ran", { id: call.id, error: String(problem) }).catch(() => undefined);
        throw problem;
      }
    };
  }
}
