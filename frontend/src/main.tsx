import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { JobHistory } from "./JobHistory";
import { createClient } from "./client";
import type { FactoryClient } from "./client";
import { stages } from "./contracts";
import type { Activity, AgentStatus, Card, Document, Fragment, Runtime, Task } from "./contracts";
import "./style.scss";

const pages = ["Dashboard", "Chat", "Knowledge Base", "Software Factory", "Infrastructure", "Observability"] as const;
type Page = typeof pages[number];
const slug = (page: Page) => page.toLowerCase().replaceAll(" ", "-");
const penguins = import.meta.env.BASE_URL + "penguins.jpg";

function useData<T>(load: () => Promise<T>, initial: T, seconds?: number) {
  const [data, setData] = useState(initial);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setData(await load());
      setError("");
    } catch (reason) {
      setError(message(reason));
    }
  }, [load]);
  useEffect(() => {
    void refresh();
    if (!seconds) return;
    const interval = window.setInterval(() => {
      if (!window.document.hidden) void refresh();
    }, seconds * 1000);
    return () => window.clearInterval(interval);
  }, [refresh, seconds]);
  return { data, error, refresh };
}
const message = (error: unknown) => error instanceof Error ? error.message : String(error);

function ErrorLine({ children }: { children: string }) {
  return children ? <p className="notice notice--error" role="alert">{children}</p> : null;
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

function Agents({ values }: { values: AgentStatus[] }) {
  return values.length ? <ul className="agents">{values.map((entry) => (
    <li className="agents__item" key={entry.name}>
      <span className="agents__mark" aria-hidden="true">{entry.state === "Sleeping" ? "☾" : "◆"}</span>
      <div><strong>{entry.name}</strong><small>{entry.ready} ready / {entry.replicas} replicas</small></div>
      <span className={`status status--${entry.state.toLowerCase()}`}>{entry.state}</span>
    </li>
  ))}</ul> : <Empty>SlimFaaS has not reported any functions.</Empty>;
}

function Dashboard({ client, config }: { client: FactoryClient; config: Runtime | null }) {
  const infra = useData<AgentStatus[]>(client.infrastructure, [], 5);
  const docs = useData<Document[]>(client.documents, [], 8);
  const board = useData<Card[]>(client.board, []);
  const values = [
    { label: "Running services", value: infra.error ? "—" : infra.data.filter(x => x.state === "Running").length },
    { label: "Sleeping services", value: infra.error ? "—" : infra.data.filter(x => x.state === "Sleeping").length },
    { label: "Indexed fragments", value: docs.error ? "—" : docs.data.reduce((sum, item) => sum + item.indexed, 0) },
    { label: "Awaiting review", value: config?.github && !board.error ? board.data.filter(x => x.status === "To Review").length : "—" },
  ];
  return <>
    <section className="hero" style={{ backgroundImage: `linear-gradient(90deg, #10243bea, #12253e20 88%), url(${penguins})` }}>
      <div className="hero__copy"><p className="eyebrow">Devoxx workshop</p>
        <h1>Penguin Factory</h1>
        <p>Build a calculator with on-demand agents, local models, and a real GitHub board.</p>
        <a className="button button--primary" href="workshop/index.html">Open the workshop <span aria-hidden="true">↗</span></a>
      </div>
    </section>
    <div className="metrics">{values.map(({ label, value }) =>
      <div className="metric" key={label}><span>{label}</span><strong>{value}</strong></div>,
    )}</div>
    <div className="columns">
      <section className="panel"><div className="panel__heading"><h2>Fleet status</h2><a href="#infrastructure">Infrastructure ↗</a></div>
        <ErrorLine>{infra.error}</ErrorLine><Agents values={infra.data} />
      </section>
      <section className="panel"><div className="panel__heading"><h2>GitHub board</h2><a href="#software-factory">Open board ↗</a></div>
        <ErrorLine>{board.error}</ErrorLine>
        {config?.github && board.data.length ? board.data.map(item =>
          <p key={item.id}><a href={item.content.url}>{item.content.title}</a> <span className="status">{item.status}</span></p>
        ) : <Empty>{config?.github ? "The workshop board is empty." : "Connect a workshop project to load its cards."}</Empty>}
        <div className="panel__heading"><h2>Knowledge base</h2><a href="#knowledge-base">Open library ↗</a></div>
        <ErrorLine>{docs.error}</ErrorLine>
        {docs.data.length ? <ul>{docs.data.map(doc => <li key={doc.id}>{doc.name} · v{doc.version}</li>)}</ul> : <Empty>Upload your first engineering document.</Empty>}
      </section>
    </div>
  </>;
}

function Results({ values }: { values: Fragment[] }) {
  return <div className="results">{values.map((item) => (
    <article key={`${item.document_id}:${item.position}`}>
      <h3>{item.name} <small>v{item.version} · fragment {item.position} · {item.indexed ? "Indexed" : "Pending"}</small></h3>
      <p>{item.content}</p>
    </article>
  ))}</div>;
}

function Knowledge({ client }: { client: FactoryClient }) {
  const docs = useData<Document[]>(client.documents, [], 3);
  const [selected, setSelected] = useState<Fragment[]>([]);
  const [results, setResults] = useState<Fragment[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState("");
  async function operation(action: () => Promise<void>) {
    setError("");
    setBusy(true);
    try { await action(); } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }
  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("document");
    if (file instanceof File && file.size) void operation(async () => {
      await client.upload(file);
      form.reset();
      await docs.refresh();
    });
  }
  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = String(new FormData(event.currentTarget).get("query") ?? "").trim();
    if (query) void operation(async () => { setResults(await client.search(query)); });
  }
  return <><h1>Knowledge Base</h1><ErrorLine>{error || docs.error}</ErrorLine>
    <div className="columns">
      <section className="panel">
        <h2>Documents</h2>
        <form className="form" onSubmit={upload}>
          <label>Architecture document<input type="file" name="document" required accept=".pdf,.md,.markdown,.txt" /></label>
          <button className="button button--primary" disabled={busy}>Upload document</button>
        </form>
        {docs.data.length ? <ul className="documents">{docs.data.map(doc => <li key={doc.id}>
          <div><strong>{doc.name}</strong><small>v{doc.version} · {doc.parse_error || (doc.parsed
            ? `${doc.indexed}/${doc.fragments} indexed` : "Ingestion queued")}</small></div>
          <div className="actions">
            <button type="button" onClick={() => void operation(async () => { setSelected(await client.fragments(doc.id)); })}>Fragments</button>
            {confirm === doc.id ? <button type="button" onClick={() => void operation(async () => {
              await client.deleteDocument(doc.id); setConfirm(""); setSelected([]); await docs.refresh();
            })}>Confirm delete</button> : <button type="button" onClick={() => setConfirm(doc.id)}>Delete</button>}
          </div>
        </li>)}</ul> : <Empty>Accepts Markdown, PDF, and UTF-8 text.</Empty>}
      </section>
      <section className="panel"><h2>Hybrid search</h2>
        <form className="form" onSubmit={search}>
          <label>Search documents<input name="query" type="search" required maxLength={1000} placeholder="Decimal arithmetic and rounding" /></label>
          <button className="button button--primary" disabled={busy}>Search</button>
        </form>
        {results && (results.length ? <Results values={results} /> : <Empty>No matching fragments.</Empty>)}
      </section>
    </div>
    {selected.length > 0 && <section className="panel"><h2>Document fragments</h2><Results values={selected} /></section>}
  </>;
}

function Conversations({ tasks }: { tasks: Task[] }) {
  const groups = new Map<string, Task[]>();
  for (const task of tasks) {
    const group = groups.get(task.context_id) ?? [];
    group.push(task);
    groups.set(task.context_id, group);
  }
  function step(task: Task) {
    switch (task.metadata?.skill) {
      case "review": return { order: 2, label: "Developer → PO · Question" };
      case "repair": return { order: 1, label: "QA → Developer · Correction" };
      default: return task.history?.[0]?.metadata?.sender === "developer"
        ? { order: 3, label: "PO → Developer · Revision" }
        : { order: 1, label: "Manager → PO · Draft" };
    }
  }
  return Array.from(groups, ([id, group]) => (
    <section className="conversation" key={id}>
      <h3>Conversation {id.slice(0, 8)}</h3>
      {group.sort((a, b) => step(a).order - step(b).order).map(task => {
        const result = task.artifacts?.[0]?.parts[0]?.data?.result;
        return <article key={task.id}>
          <strong>{step(task).label}</strong> · {task.status.state}
          <p>{result?.question ?? result?.correction ?? result?.functional_need}</p>
          {step(task).order === 3 && <ul>{result?.acceptance?.map((rule, i) => <li key={i}>{rule}</li>)}</ul>}
          {result?.questions?.map((question, i) =>
            <p key={i}>{step(task).order === 3 ? "Open question" : "Draft question"} · {question}</p>)}
          <details><summary>Task {task.id.slice(0, 8)}</summary><pre>{JSON.stringify(task, null, 2)}</pre></details>
        </article>;
      })}
    </section>
  ));
}

function Chat({ client }: { client: FactoryClient }) {
  const [messages, setMessages] = useState<{ prompt: string; answer: string }[]>([]);
  const [tools, setTools] = useState<string[]>([]);
  const [sources, setSources] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);
  const tasks = useData<Task[]>(client.tasks, [], 5);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const prompt = String(new FormData(form).get("prompt") ?? "").trim();
    if (!prompt) return;
    form.reset();
    setError("");
    setRunning(true);
    setMessages(list => [...list, { prompt, answer: "" }]);
    try {
      await client.chat(prompt, {
        onText: answer => setMessages(list => list.map((item, index) =>
          index === list.length - 1 ? { ...item, answer: item.answer + answer } : item)),
        onTool: tool => setTools(list => [...list, tool]),
        onResult: result => setSources(list => [...list, result]),
      });
    } catch (reason) { setError(message(reason)); }
    finally { setRunning(false); }
  }
  return <><h1>Chat</h1><ErrorLine>{error}</ErrorLine>
    <div className="columns">
      <section className="panel chat"><h2>Penguin Assistant</h2>
        <div className="chat__history" aria-live="polite">
          {messages.length === 0 && <Empty>Ask about your engineering rules or the state of a card.</Empty>}
          {messages.map((entry, index) => <div key={index}>
            <p className="chat__prompt">{entry.prompt}</p>
            {entry.answer && <p className="chat__answer">{entry.answer}</p>}
          </div>)}
        </div>
        <form className="form" onSubmit={event => void send(event)}>
          <label>Message<textarea name="prompt" required maxLength={5000} rows={3} /></label>
          <div className="actions"><button className="button button--primary" disabled={running}>Send</button>
            {running && <button type="button" onClick={() => client.cancelChat()}>Cancel generation</button>}</div>
        </form>
      </section>
      <section className="panel">
        <h2>Tools and sources</h2>
        {tools.length ? <ul>{tools.map((tool, i) => <li key={i}>{tool}</li>)}</ul> : <Empty>Tool calls appear here as the agent runs.</Empty>}
        {sources.map((source, i) => <details key={i}><summary>Tool result {i + 1}</summary><pre>{source}</pre></details>)}
        <div className="panel__heading"><h2>A2A tasks</h2><button onClick={() => void tasks.refresh()}>Refresh</button></div>
        <ErrorLine>{tasks.error}</ErrorLine>
        {tasks.data.length ? <Conversations tasks={tasks.data} /> : <Empty>Agent exchanges will appear here.</Empty>}
      </section>
    </div>
  </>;
}

function FactoryBoard({ client, config }: { client: FactoryClient; config: Runtime | null }) {
  const board = useData<Card[]>(client.board, [], config?.github ? 15 : undefined);
  const activity = useData<Activity>(client.activity, { events: [], queue: [] }, 8);
  const [error, setError] = useState("");
  const [issue, setIssue] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(crypto.randomUUID());
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    try {
      const response = await client.newNeed(String(data.get("title")), String(data.get("body")), key.current);
      setIssue(response.issue); key.current = crypto.randomUUID(); form.reset();
      await board.refresh();
    } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }
  useEffect(() => {
    if (!config?.github) return;
    const stream = new EventSource(new URL("api/activity/live", document.baseURI));
    stream.onmessage = () => { void activity.refresh(); void board.refresh(); };
    return () => stream.close();
  }, [config?.github, activity.refresh, board.refresh]);
  async function control(id: string, action: "stop" | "retry", run: string | null) {
    setBusy(true); setError("");
    try { await client.control(id, action, run); await board.refresh(); await activity.refresh(); }
    catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }
  async function approve(id: string) {
    setBusy(true);
    setError("");
    try { await client.approve(id); await board.refresh(); }
    catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }
  return <><h1>Software Factory</h1><ErrorLine>{error || board.error}</ErrorLine>
    <section className="panel">
      <div className="panel__heading"><h2>New need</h2><button onClick={() => void board.refresh()}>Refresh board</button></div>
      {!config?.github && <Empty>Set the GitHub Project ID and credential to use the workshop board.</Empty>}
      <form className="form" onSubmit={event => void create(event)}>
        <label>Title<input name="title" minLength={3} maxLength={150} required /></label>
        <label>Brief<textarea name="body" minLength={5} maxLength={4000} required rows={3} /></label>
        <button className="button button--primary" disabled={busy || !config?.github}>Create GitHub card</button>
      </form>
      {issue && <p role="status">Created <a href={`${config?.repository}/issues/${issue}`}>issue #{issue}</a>.</p>}
    </section>
    <div className="board" aria-label="GitHub Projects Kanban">{stages.map(stage =>
      <section className="board__lane" key={stage}><h2>{stage} <small>{board.data.filter(card => (card.status ?? "Backlog") === stage).length}</small></h2>
        {board.data.filter(card => (card.status ?? "Backlog") === stage).map(card =>
          <article className="board__card" key={card.id}>
            <a href={card.content.url}>#{card.content.number} {card.content.title}</a>
            <details><summary>Read brief and specification</summary><p>{card.specification ?? card.content.body}</p></details>
            <CardActivity events={activity.data.events.filter(event => event.item_id === card.id && event.message)}
              fallback={card.execution?.detail} />
            {config?.developer && <JobHistory card={card} busy={busy}
              onControl={(action, run) => void control(card.id, action, run)} />}
            {card.execution?.pull_number && <a href={`${config?.repository}/pull/${card.execution.pull_number}`}>Pull request #{card.execution.pull_number}</a>}
            {card.execution?.head_sha && <a href={`${config?.repository}/commit/${card.execution.head_sha}/checks`}>CI checks</a>}
            {stage === "To Review" && <button type="button" disabled={busy} onClick={() => void approve(card.id)}>Approve specification</button>}
          </article>,
        )}
      </section>,
    )}</div>
  </>;
}

function CardActivity({ events, fallback }: { events: Activity["events"]; fallback?: string | null }) {
  const latest = events[0]?.message ?? fallback;
  return <>
    {latest && <p aria-live="polite">{latest}</p>}
    {events.length > 1 && <details className="board__activity"><summary>Activité de la carte</summary>
      <ol>{events.map(event =>
        <li key={event.id}><strong>{transitionLabel(event)}</strong><p>{event.message}</p></li>,
      )}</ol>
    </details>}
  </>;
}

function Infrastructure({ client, config }: { client: FactoryClient; config: Runtime | null }) {
  const infra = useData<AgentStatus[]>(client.infrastructure, [], 4);
  const activity = useData<Activity>(client.activity, { events: [], queue: [] }, 8);
  return <><h1>Infrastructure</h1><ErrorLine>{infra.error || activity.error}</ErrorLine>
    <div className="columns">
      <section className="panel"><div className="panel__heading"><h2>SlimFaaS functions</h2>
        {config && <a href={config.dashboard}>Native dashboard ↗</a>}</div><Agents values={infra.data} /></section>
      <section className="panel"><h2>Application outbox</h2>
        {activity.data.queue.length ? <table>
          <thead><tr><th>Worker</th><th>Pending</th><th>Accepted</th><th>Errors</th></tr></thead>
          <tbody>{activity.data.queue.map(row => <tr key={row.worker}><th>{row.worker}</th><td>{row.pending}</td><td>{row.accepted}</td><td>{row.errors}</td></tr>)}</tbody>
        </table> : <Empty>No work has been staged in PostgreSQL.</Empty>}
        {config && <p><a href={config.grafana}>CPU, memory and queue metrics in Grafana ↗</a></p>}
      </section>
    </div></>;
}

function Observability({ client, config }: { client: FactoryClient; config: Runtime | null }) {
  const activity = useData<Activity>(client.activity, { events: [], queue: [] }, 8);
  return <><h1>Observability</h1><ErrorLine>{activity.error}</ErrorLine>
    {config && <div className="links">{[
      ["Jaeger", config.jaeger, "Distributed traces"],
      ["MLflow", config.mlflow, "Agent runs"],
      ["Grafana", config.grafana, "Runtime metrics"],
      ["GitHub Actions", `${config.repository}/actions`, "Continuous integration"],
    ].map(([label, url, detail]) => <a className="panel" key={label} href={url}><strong>{label} ↗</strong><small>{detail}</small></a>)}</div>}
    <section className="panel"><h2>Card transitions</h2>
      {activity.data.events.length ? <ul className="events">{activity.data.events.map(event => <li key={event.id}>
        <strong>{transitionLabel(event)}</strong> {event.message && <span>{event.message}</span>}
        <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time>
        {event.trace_id && config && <a href={`${config.jaeger}/trace/${event.trace_id}`}>Trace ↗</a>}
      </li>)}</ul> : <Empty>No card transitions recorded.</Empty>}
    </section>
  </>;
}

function transitionLabel(event: Activity["events"][number]) {
  return event.previous_state && event.previous_state !== event.state
    ? `${event.previous_state} → ${event.state}` : event.state;
}

function App({ client }: { client: FactoryClient }) {
  const readPage = () => pages.find(page => `#${slug(page)}` === location.hash) ?? "Dashboard";
  const [page, setPage] = useState<Page>(readPage);
  const config = useData<Runtime | null>(client.config, null);
  useEffect(() => {
    const change = () => setPage(readPage());
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  const shared = { client, config: config.data };
  const views: Record<Page, ReactNode> = {
    Dashboard: <Dashboard {...shared} />, Chat: <Chat client={client} />,
    "Knowledge Base": <Knowledge client={client} />, "Software Factory": <FactoryBoard {...shared} />,
    Infrastructure: <Infrastructure {...shared} />, Observability: <Observability {...shared} />,
  };
  return <div className="shell">
    <aside className="sidebar">
      <a className="sidebar__brand" href="#dashboard"><span aria-hidden="true">🐧</span><strong>Penguin<br />Factory</strong></a>
      <nav aria-label="Factory">{pages.map(item => <a key={item} href={`#${slug(item)}`}
        aria-current={page === item ? "page" : undefined}>{item}</a>)}</nav>
      <a className="sidebar__workshop" href="workshop/index.html">Workshop ↗</a>
      <a className="sidebar__workshop" href="guided-tour/index.html">Guide d’installation →</a>
    </aside>
    <main className="shell__main"><ErrorLine>{config.error}</ErrorLine>{views[page]}</main>
  </div>;
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing application mount");
const base = new URL("./", location.href);
createRoot(root).render(<App client={createClient(base, window.fetch.bind(window))} />);
