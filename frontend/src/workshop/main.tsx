import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { marked } from "marked";
import mermaid from "mermaid";
import architecture from "./01-architecture.md?raw";
import install from "./02-install.md?raw";
import knowledge from "./03-knowledge.md?raw";
import agents from "./04-agents.md?raw";
import factory from "./05-factory.md?raw";
import telemetry from "./06-observability.md?raw";
import "../style.scss";
import "./workshop.scss";

const chapters = [
  { id: "architecture", title: "Architecture and SlimFaaS", minutes: 25, content: architecture },
  { id: "install", title: "Install the workshop", minutes: 30, content: install },
  { id: "knowledge", title: "Build the knowledge base", minutes: 25, content: knowledge },
  { id: "agents", title: "Connect the agents", minutes: 25, content: agents },
  { id: "factory", title: "Develop Penguin Calculator", minutes: 45, content: factory },
  { id: "observability", title: "Observe work and sleep", minutes: 30, content: telemetry },
];

mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral" });

function Workshop() {
  const readChapter = () => chapters.find(chapter => `#${chapter.id}` === location.hash) ?? chapters[0];
  const [chapter, setChapter] = useState(readChapter);
  useEffect(() => {
    const change = () => { setChapter(readChapter()); window.scrollTo(0, 0); };
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    const diagrams = document.querySelectorAll("pre code.language-mermaid");
    for (const code of diagrams) {
      const graph = document.createElement("pre");
      graph.className = "mermaid";
      graph.textContent = code.textContent;
      code.parentElement?.replaceWith(graph);
    }
    void mermaid.run({ querySelector: ".mermaid", suppressErrors: true });
  }, [chapter]);
  const index = chapters.indexOf(chapter);
  const next = chapters[index + 1];
  return <div className="shell">
    <aside className="sidebar">
      <a className="sidebar__brand" href="./"><span aria-hidden="true">🐧</span><strong>Penguin Factory<br />Workshop</strong></a>
      <nav aria-label="Workshop chapters">{chapters.map(item =>
        <a key={item.id} href={`#${item.id}`} aria-current={item === chapter ? "page" : undefined}>
          {item.title}<small>{item.minutes} min</small>
        </a>)}</nav>
      <a className="sidebar__workshop" href="../guided-tour/">Guide d’installation en français →</a>
      <a className="sidebar__workshop" href="https://github.com/SlimPlanet/PenguinFactory">GitHub repository ↗</a>
    </aside>
    <main className="shell__main workshop">
      <div className="workshop__cover" style={{ backgroundImage: "linear-gradient(90deg, #10243bf0, #12253e18), url(../penguins.jpg)" }}>
        <div><p className="eyebrow">Three-hour hands-on lab</p><h1>{chapter.title}</h1><p>{chapter.minutes} minutes</p></div>
      </div>
      <article className="workshop__content panel" dangerouslySetInnerHTML={{ __html: marked.parse(chapter.content, { async: false }) }} />
      {next && <a className="button button--primary" href={`#${next.id}`}>{next.title} →</a>}
    </main>
  </div>;
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing workshop mount");
createRoot(root).render(<Workshop />);
