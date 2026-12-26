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
export interface Question {
    id: string;
    text: string;
    typing: boolean;
}
/** Thrown instead of running the tool. The text is safe to show to the model. */
export declare class Blocked extends Error {
    name: string;
}
/** What only the person may do. Keep this object away from the agent. */
export declare class Person {
    #private;
    /** All that the last message can change, in plain words. */
    can: string;
    constructor(base: string, key: string);
    /** Pass on exactly what the user typed, never a text that a model wrote. */
    says(text: string): Promise<Agent>;
    questions(): Promise<Question[]>;
    /** true or false, or for a question with `typing` what the person typed. */
    answer(id: string, value: boolean | string): Promise<void>;
    stopEverything(on?: boolean): Promise<void>;
}
export declare class Agent {
    #private;
    constructor(base: string, key: string);
    /** Wrap a tool. Give the agent only what this returns. If Behest cannot be reached, the tool does not run. */
    guard<A extends Arguments, R>(tool: string, run: (given: A) => R | Promise<R>): (given: A) => Promise<R>;
}
