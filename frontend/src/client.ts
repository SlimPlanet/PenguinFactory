import { HttpAgent } from "@ag-ui/client";
import type { Activity, AgentStatus, Card, Document, Fragment, Runtime, Task } from "./contracts";

export interface ChatObserver {
  onText(value: string): void;
  onTool(tool: string): void;
  onResult(value: string): void;
}
export interface FactoryClient {
  config(): Promise<Runtime>;
  infrastructure(): Promise<AgentStatus[]>;
  activity(): Promise<Activity>;
  documents(): Promise<Document[]>;
  upload(file: File): Promise<Document>;
  fragments(id: string): Promise<Fragment[]>;
  deleteDocument(id: string): Promise<void>;
  search(text: string): Promise<Fragment[]>;
  board(): Promise<Card[]>;
  newNeed(title: string, body: string, key: string): Promise<{ issue: number }>;
  approve(id: string): Promise<void>;
  control(id: string, action: "stop" | "retry", run: string | null): Promise<void>;
  tasks(): Promise<Task[]>;
  chat(prompt: string, observer: ChatObserver): Promise<void>;
  cancelChat(): void;
}

function statuses(payload: Record<string, unknown>[]): AgentStatus[] {
  return payload.map((item) => {
    const value = Object.fromEntries(Object.entries(item).map(([key, data]) => [key.toLowerCase(), data]));
    const replicas = Number(value.numberready ?? value.readyreplicas ?? value.replicas ?? 0);
    const ready = Number(value.numberready ?? value.readyreplicas ?? (value.ready === true ? replicas : 0));
    const requested = Number(value.numberrequested ?? value.replicas ?? value.numberreplicas ?? replicas);
    const state = value.failed === true ? "Failed" : ready > 0 || value.ready === true ? "Running"
      : requested > 0 || value.starting === true ? "Starting" : "Sleeping";
    return { name: String(value.name ?? value.functionname), ready, replicas: requested, state };
  });
}

export function createClient(base: URL, transport: typeof fetch): FactoryClient {
  const agent = new HttpAgent({ url: new URL("api/chat", base).href, fetch: transport });
  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const result = await transport(new URL(`api/${path}`, base), init);
    if (!result.ok) {
      const body = await result.text();
      let message = body;
      try {
        const json = JSON.parse(body) as { detail?: unknown };
        if (typeof json.detail === "string") message = json.detail;
      } catch {
        // Plain-text responses come from the gateway.
      }
      throw new Error(message || `Request returned HTTP ${result.status}`);
    }
    if (result.status === 204) return undefined as T;
    return result.json() as Promise<T>;
  }
  const post = <T>(path: string, value: unknown) => request<T>(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(value),
  });
  return {
    config: () => request("config"),
    infrastructure: async () => statuses(await request("infrastructure")),
    activity: () => request("activity"),
    documents: () => request("documents"),
    upload: (file) => {
      const data = new FormData();
      data.set("file", file);
      return request("documents", { method: "POST", body: data });
    },
    fragments: (id) => request(`documents/${id}/fragments`),
    deleteDocument: (id) => request(`documents/${id}`, { method: "DELETE" }),
    search: (text) => post("search", { text }),
    board: () => request("board"),
    newNeed: (title, body, key) => post("needs", { title, body, idempotency_key: key }),
    control: (id, action, run) => post(`board/${id}/${action}`, {run_id: run}),
    approve: (id) => post(`board/${id}/approve`, {}),
    tasks: () => request("tasks"),
    async chat(prompt, observer) {
      agent.addMessage({ id: crypto.randomUUID(), role: "user", content: prompt });
      await agent.runAgent({ runId: crypto.randomUUID() }, {
        onTextMessageContentEvent: ({ event }) => observer.onText(event.delta),
        onToolCallStartEvent: ({ event }) => observer.onTool(event.toolCallName),
        onToolCallResultEvent: ({ event }) => observer.onResult(typeof event.content === "string" ? event.content : JSON.stringify(event.content)),
        onRunErrorEvent: ({ event }) => { throw new Error(event.message); },
      });
    },
    cancelChat: () => agent.abortRun(),
  };
}
