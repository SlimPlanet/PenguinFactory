# Comprendre SlimFaas

À la racine de BASE, ouvrez **Live Stream → Traffic**. Une fonction inactive démarre quand elle reçoit une requête. Observez Knowledge avant et après son réveil. Un appel de statut laisse les services au repos.

```mermaid
flowchart LR
    Browser --> SlimFaas
    SlimFaas --> API
    API --> PostgreSQL
    SlimFaas --> SlimData
    API --> MiniLM
    Embedding --> MiniLM
    Tick --> Manager
    Manager -->|A2A| PO
    Manager -->|A2A| Reviewer
    Reviewer -->|A2A| PO
    PO --> Qwen
    Reviewer --> Qwen
    Manager -->|Job| Developer
    Developer --> Qwen
    Developer --> Verifier
    Developer -->|A2A| QA
    Manager --> GitHub
    QA --> GitHub
```

```sh
curl -fsS "$BASE/status-functions" | jq .
curl -fsS "$BASE/function/knowledge/health"
curl -fsS "$BASE/status-functions" | jq '.[] | select(.Name=="knowledge")'
curl -fsS "$BASE/status-jobs" | jq '.[].Name'
```

Le nombre de réplicas prêts de knowledge monte puis revient à zéro après la période d’inactivité. Les fonctions HTTP traitent les requêtes. Le Job périodique **penguin-tick** appelle le Manager et le QA. **penguin-developer** ne démarre qu’après approbation. Une requête asynchrone acceptée en 202 attend sa livraison dans SlimData. PostgreSQL conserve les documents, les tentatives et l’historique.

[Explorer les fonctions et les Jobs](https://slimfaas.dev/guided-tour)

![Capture de référence](../evidence/native-dashboard.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
