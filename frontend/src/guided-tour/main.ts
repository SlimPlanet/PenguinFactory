import "../style.scss";
import "./tour.scss";

if (navigator.clipboard) {
  for (const block of document.querySelectorAll<HTMLPreElement>(".tour pre")) {
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "tour__copy";
    copy.textContent = "Copier";
    copy.setAttribute("aria-label", "Copier les commandes");
    const status = document.createElement("span");
    status.setAttribute("role", "status");
    status.className = "tour__copy-status";
    block.after(copy, status);
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(block.textContent?.trim() ?? "");
        status.textContent = "Copié";
      } catch {
        status.textContent = "Sélectionnez le texte pour le copier.";
      }
    });
  }
}
