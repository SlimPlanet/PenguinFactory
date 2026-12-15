# Examiner la spécification

Dans **Chat**, demandez « Que prévoit notre document en cas de division par zéro ? Cite la source. » Repérez l’appel MCP `search_documents` et la réponse diffusée en continu. Le Manager interroge le Product Owner via A2A pour votre carte. Vérifiez la compétence publiée.

```mermaid
flowchart LR
    Chat -->|AG-UI| Assistant
    Assistant -->|MCP| Library
    Manager -->|A2A| PO
    PO --> Qwen
    Library --> pgvector
```

```sh
curl -fsS "$BASE/function/penguin-po/a2a/.well-known/agent-card.json" | jq .
curl -fsS "$BASE/function/api/api/tasks" | jq .
```

En cas de **Blocked**, complétez le brief de l’issue et replacez-la dans **Backlog**. Quand la carte affiche **To Review**, ouvrez **Read brief and specification**. Contrôlez les quatre exemples et les références. Si tout correspond, cliquez sur **Approve specification**. Cette décision autorise la génération et l’ouverture de la PR. Le Manager compare l’empreinte au texte publié avant de passer de Ready à Queued.

![Capture de référence](../evidence/native-chat.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
