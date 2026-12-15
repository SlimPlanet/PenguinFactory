# Examiner la spécification

Dans **Chat**, demandez « Que prévoit notre document en cas de division par zéro ? Cite la source. » Repérez l’appel MCP `search_documents` et la réponse diffusée en continu.

## Suivre une conversation A2A

Dans **Chat → A2A tasks**, ouvrez le groupe de tâches qui correspond à votre besoin. Le Manager demande un brouillon au Product Owner (PO), puis confie sa relecture à `penguin-dev`. Le développeur pose directement une question au PO, qui révise les critères d’acceptation. Ouvrez **Task** sous chaque étape. Les trois tâches ont des identifiants différents et le même `context_id`.

Comparez le brouillon et la révision. Pour `1.20 + 2.3`, la réponse doit conserver le zéro de `3.50`. Repérez la règle qui le justifie. Comparez les questions du brouillon (**Draft question**) aux réponses du PO, y compris les exemples ajoutés. Une contradiction entre deux résultats ou une question encore ouverte dans la révision (**Open question**) bloque la carte.

```mermaid
sequenceDiagram
    Manager->>PO: A2A · specification
    PO-->>Manager: draft_id
    Manager->>Developer: A2A · review
    Developer->>PO: A2A · question
    PO-->>Developer: revision_id
    Developer-->>Manager: draft_id, question, revision_id
    Manager->>GitHub: To Review / Blocked
```

```sh
for agent in penguin-po penguin-dev penguin-qa; do
  curl -fsS "$BASE/function/$agent/a2a/.well-known/agent-card.json" | jq '.skills[].id'
done
curl -fsS "$BASE/function/api/api/tasks" | jq '.[] | [.context_id, .metadata.skill, .status.state]'
```

En cas de **Blocked**, lisez les questions sur la carte. Complétez le texte initial de l’issue GitHub, au-dessus de la spécification si celle-ci apparaît dans le corps. Par exemple, pour une question sur la précision, précisez que chaque opérande accepte au plus 40 chiffres avant le point et 20 après, sans arrondi. Replacez la carte dans **Backlog**. Une nouvelle conversation doit apparaître avec un autre identifiant.

Quand la carte affiche **To Review**, ouvrez **Read brief and specification**. Contrôlez les quatre exemples du brief, chaque cas ajouté pendant la relecture et les références. Si tout correspond, cliquez sur **Approve specification**. Cette décision autorise la génération et l’ouverture de la PR. Le Manager compare l’empreinte au texte publié avant de passer de Ready à Queued.

## Essayer sans GitHub

Depuis la racine de PenguinFactory, lancez cet exercice avec la Factory en marche. Les agents traitent un brief fourni avec l’atelier. L’exercice simule ensuite un résultat `3.5` au lieu de `3.50` et demande une correction au vrai agent QA. Repérez la nouvelle conversation dans **Chat**. Aucune issue ni PR ne sera créée.

```sh
PYTHONPATH=src uv run --locked python scripts/verify-collaboration.py --gateway "$BASE"
```

![Capture de référence](../evidence/native-chat.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
