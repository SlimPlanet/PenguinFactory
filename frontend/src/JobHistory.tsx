import { useEffect, useState } from "react";
import type { Card } from "./contracts";

function Logs({ id }: { id: string }) {
  const [lines, setLines] = useState<string[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    let stream: EventSource | undefined;
    async function open() {
      const read = async (path: string) => {
        const response = await fetch(path, {signal: controller.signal});
        if (!response.ok) throw new Error("Cannot fetch logs");
        return response.json();
      };
      const jobs: {Id: string; Name: string}[] = await read("/job/penguin-developer");
      const job = jobs.find(entry => entry.Id === id);
      if (!job) throw new Error("Job unavailable");
      const params = new URLSearchParams({kind:"job", name:"penguin-developer", replica:job.Name});
      const data: {Sources: {Id: string}[]} = await read("/status-log-sources?" + params);
      const source = data.Sources?.[0]?.Id;
      if (!source || controller.signal.aborted) throw new Error("No logs");
      stream = new EventSource("/status-logs-stream?" + new URLSearchParams({source, tail:"100"}));
      stream.addEventListener("log_batch", event => {
        const batch = JSON.parse(event.data) as {Lines:{Text:string}[]};
        setLines(previous => [...previous, ...batch.Lines.map(line => line.Text)].slice(-200));
      });
      stream.onerror = () => {stream?.close(); setLines(prev => [...prev, "Fin du flux."]);};
    }
    void open().catch(() => { if (!controller.signal.aborted) setLines(["Logs indisponibles ou expirés."]); });
    return () => {controller.abort(); stream?.close();};
  }, [id]);
  return <pre>{lines.length ? lines.join("\n") : "Connexion…"}</pre>;
}

type Props = {
  card: Card;
  busy: boolean;
  onControl: (action: "retry" | "stop", run: string | null) => void;
};

export function JobHistory({card, busy, onControl}: Props) {
  const [logs, setLogs] = useState<string | null>(null);
  const latest = card.runs[0];
  const retry = card.execution?.state === "Failed" && !card.execution.head_sha && card.execution.reviewed_hash;
  return <div className="jobs">
    {latest && <p>Job · <strong>{latest.status}</strong></p>}
    {latest && !latest.finished_at && latest.status !== "publishing" &&
      <button disabled={busy} onClick={() => onControl("stop", latest.id)}>Arrêter</button>}
    {retry && <button disabled={busy} onClick={() => onControl("retry", latest?.id ?? null)}>Relancer</button>}
    {card.runs.length > 0 && <details onToggle={event => { if (!event.currentTarget.open) setLogs(null); }}>
      <summary>Tentatives ({card.runs.length})</summary>
      {card.runs.map(run => <section key={run.id}>
        <strong>{run.status}</strong> · {new Date(run.created_at).toLocaleString()}
        {run.job_id && <>
          <code>{run.job_id}</code>
          <button onClick={() => setLogs(logs === run.job_id ? null : run.job_id)}>
            {logs === run.job_id ? "Masquer les logs" : "Voir les logs"}
          </button>
          {logs === run.job_id && <Logs id={run.job_id}/>}
        </>}
        {run.diagnostic && <p>{run.diagnostic}</p>}
      </section>)}
    </details>}
  </div>;
}
