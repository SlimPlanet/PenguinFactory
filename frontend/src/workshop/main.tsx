import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { marked } from "marked";
import "../style.scss";
import "./workshop.scss";

const guide = location.pathname.includes("/guided-tour/");
const requested = new URLSearchParams(location.search).get("lang");
const fr = requested ? requested === "fr" : guide;
const lang = fr ? "fr" : "en";
const t = (f: string, e: string) => fr ? f : e;
const documents = import.meta.glob<string>("../guided-tour/*.md", {query: "?raw", import: "default", eager: true});
function step(id: string) {
  const raw = documents[`../guided-tour/${id}.${lang}.md`];
  if (!raw) throw new Error("Missing chapter " + id);
  return {id, title: raw.split("\n")[0].slice(2), content: raw.slice(raw.indexOf("\n")), minutes: 0};
}
const steps = ["prerequis","depot","projet","lancer","architecture","knowledge","exercice","agents","jobs","factory","calculator","logs"].map(step);
function chapter(id: string, title: string, minutes: number, ids: string[]) {
  const content = ids.map(step).map(entry => ids.length === 1 ? entry.content : "## " + entry.title + "\n" + entry.content).join("\n\n");
  return {id, title, minutes, content};
}
const chapters = guide ? steps : [
  chapter("architecture", t("Architecture et SlimFaaS", "Architecture and SlimFaaS"), 25, ["architecture"]),
  chapter("install", t("Installer l’atelier", "Install the workshop"), 30, ["prerequis","depot","projet","lancer"]),
  chapter("knowledge", t("Construire la base documentaire", "Build the knowledge base"), 25, ["knowledge"]),
  chapter("agents", t("Connecter les agents", "Connect the agents"), 25, ["exercice","agents"]),
  chapter("factory", t("Développer Penguin Calculator", "Develop Penguin Calculator"), 45, ["jobs","factory","calculator"]),
  chapter("observability", t("Observer les ressources", "Observe work and sleep"), 30, ["logs"]),
];
document.documentElement.lang = lang;
const pageTitle = guide ? t("Projet guidé", "Guided project") : t("Atelier de 3 heures", "Three-hour workshop");

function Workshop() {
  const current = () => {
    const id = location.hash.slice(1);
    return Math.max(0, chapters.findIndex(ch => ch.id === (id === "jeton" ? "projet" : id)));
  };
  const [index, setIndex] = useState(current);
  const article = useRef<HTMLElement>(null);
  const entry = chapters[index];
  useEffect(() => {
    const navigate = () => {setIndex(current()); window.scrollTo(0, 0);};
    addEventListener("hashchange", navigate);
    return () => removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    document.title = entry.title + " · Penguin Factory";
    const root = article.current!;
    const diagrams: HTMLElement[] = [];
    for (const code of root.querySelectorAll("pre code")) {
      const parent = code.parentElement!;
      if (code.classList.contains("language-mermaid")) {
        const graph = document.createElement("pre");
        graph.className = "mermaid";
        graph.textContent = code.textContent;
        parent.replaceWith(graph);
        diagrams.push(graph);
      } else {
        const copy = document.createElement("button");
        copy.textContent = t("Copier", "Copy");
        copy.onclick = async () => {
          try {
            await navigator.clipboard.writeText(code.textContent?.trim() ?? "");
            copy.textContent = t("Copié", "Copied");
          } catch {copy.textContent = t("Sélectionnez le texte", "Select the text");}
        };
        parent.before(copy);
      }
    }
    if (diagrams.length) void import("mermaid").then(({default: mermaid}) => {
      if (!root.isConnected) return;
      mermaid.initialize({startOnLoad: false, securityLevel: "strict", theme: "neutral"});
      return mermaid.run({nodes: diagrams});
    });
  }, [entry]);
  const next = chapters[index + 1];
  return <div className="shell book">
    <aside className="sidebar">
      <a className="sidebar__brand" href={`?lang=${lang}`}><span aria-hidden="true">🐧</span><strong>Penguin<br/>Factory</strong></a>
      <p className="eyebrow">{pageTitle}</p>
      <nav aria-label={pageTitle}>{chapters.map((item, i) =>
        <a key={item.id} href={`#${item.id}`} aria-current={i === index ? "page" : undefined}>
          <span>{String(i + 1).padStart(2, "0")}</span>{item.title}
        </a>)}</nav>
      <a className="sidebar__workshop" href={`../${guide ? "workshop" : "guided-tour"}/?lang=${lang}`}>
        {guide ? t("Atelier de 3 heures", "Three-hour workshop") : t("Projet guidé", "Guided project")} ↗</a>
      <a className="sidebar__workshop" href="https://github.com/SlimPlanet/PenguinFactory">GitHub ↗</a>
    </aside>
    <main className="shell__main workshop">
      <header><span>SlimFaas 0.91.0 · {t("Étape", "Step")} {index + 1} / {chapters.length}</span>
        <div>{["fr","en"].map(locale => <a key={locale} lang={locale} href={`?lang=${locale}#${entry.id}`}
          aria-current={locale === lang ? "true" : undefined}>{locale.toUpperCase()}</a>)}</div>
      </header>
      <progress value={index + 1} max={chapters.length} aria-label={pageTitle}/>
      <div className="workshop__cover" style={{backgroundImage: "linear-gradient(90deg, #10243bf5, #12253e22), url(../penguins.jpg)"}}>
        <div><p className="eyebrow">{guide ? t("De zéro à ma première application", "From zero to my first app") : entry.minutes + " min"}</p>
        <h1>{entry.title}</h1></div>
      </div>
      {!guide && index === 0 && <p>{t("Avant les commandes, ", "Before running the commands, ")}
        <a href="#install">{t("installez et démarrez la Factory", "install and start the Factory")}</a>
        {t(" puis revenez ici avec BASE configuré.", " and come back here with BASE set.")}</p>}
      <article key={entry.id} ref={article} className="workshop__content panel"
        dangerouslySetInnerHTML={{__html: marked.parse(entry.content, {async:false})}}/>
      <footer>
        {index > 0 && <a href={`#${chapters[index-1].id}`}>← {t("Précédent","Previous")}</a>}
        {next ? <a className="button button--primary" href={`#${next.id}`}>{next.title} →</a>
          : <a href={`#${chapters[0].id}`}>{t("Retour au début","Back to start")} ↑</a>}
      </footer>
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(<Workshop/>);
