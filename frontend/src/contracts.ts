export interface Runtime {
  readonly dashboard: string;
  readonly workshop: string;
  readonly jaeger: string;
  readonly mlflow: string;
  readonly grafana: string;
  readonly github: boolean;
  readonly developer: boolean;
  readonly repository: string;
}

export interface AgentStatus {
  readonly name: string;
  readonly ready: number;
  readonly replicas: number;
  readonly state: "Sleeping" | "Starting" | "Running" | "Failed";
}

export interface Document {
  readonly id: string;
  readonly name: string;
  readonly version: number;
  readonly parsed: boolean;
  readonly parse_error: string | null;
  readonly indexed: number;
  readonly fragments: number;
}

export interface Fragment {
  readonly document_id: string;
  readonly name: string;
  readonly version: number;
  readonly position: number;
  readonly content: string;
  readonly indexed: boolean;
  readonly score: number | null;
}

export interface Card {
  readonly id: string;
  readonly status: string | null;
  readonly specification: string | null;
  readonly content: { readonly title: string; readonly body: string; readonly number: number; readonly url: string };
  readonly runs: {
    id: string;
    status: string;
    job_id: string | null;
    diagnostic: string | null;
    created_at: string;
    finished_at: string | null;
  }[];
  readonly execution: {
    readonly reviewed_hash: string | null;
    readonly state: string;
    readonly pull_number: number | null;
    readonly head_sha: string | null;
    readonly detail: string | null;
  } | null;
}

export interface Activity {
  readonly events: {
    readonly id: number;
    readonly item_id: string;
    readonly state: string;
    readonly trace_id: string | null;
    readonly created_at: string;
    readonly previous_state: string | null;
    readonly message: string | null;
  }[];
  readonly queue: {
    readonly worker: string;
    readonly pending: number;
    readonly accepted: number;
    readonly errors: number;
  }[];
}

export interface Task {
  readonly id: string;
  readonly context_id: string;
  readonly status: { readonly state: string; readonly timestamp?: string };
  readonly metadata?: { skill?: string };
  readonly history?: { metadata?: { sender?: string } }[];
  readonly artifacts?: { parts: { data?: { result?: {
    question?: string;
    correction?: string;
    functional_need?: string;
    acceptance?: string[];
    questions?: string[];
  } } }[] }[];
}

export const stages = [
  "Backlog", "Specification", "To Review", "Ready", "Queued", "Coding", "Testing", "Review", "Done",
  "Blocked", "Failed",
] as const;
