# Arrêter et relancer un Job

Sur la carte, ouvrez **Tentatives** et notez l’identifiant du Job. Dans SlimFaas, recherchez **penguin-developer** dans Jobs. **Voir les logs** montre la sortie du processus pendant sa durée de conservation. Une seule carte génère du code à la fois.

```mermaid
stateDiagram-v2
    Ready --> Queued
    Queued --> Coding
    Coding --> Failed
    Failed --> Ready
    Coding --> Testing
    Testing --> Review
    Review --> Done
```

```sh
curl -fsS "$BASE/job/penguin-developer" | jq '.[] | {Name,Id,Status}'
curl -fsS "$BASE/function/api/api/board" | jq '.[] | {issue:.content.number,runs}'
```

## Examiner une correction

La fonction `penguin-dev` relit le besoin avant votre accord. Le Job `penguin-developer` écrit le code après cet accord. Si la première tentative de génération ou de vérification échoue, ouvrez **Chat → A2A tasks** et repérez **QA → Developer**. Le QA propose une correction. Le SDK reçoit cette proposition et le diagnostic local. Le vérificateur rejoue les mêmes exemples approuvés. Un second échec arrête la publication. La surveillance de la CI après ouverture de la PR reste une étape distincte.

## Exercice de reprise
Avant la publication, cliquez sur **Arrêter** dans la Factory. La tentative passe à **stopped** et la carte à **Failed**. Cliquez sur **Relancer** pour créer une nouvelle tentative sur la même issue. Comparez les identifiants. Le code annulé ne peut plus être publié.

Si le vérificateur est absent sous Docker ou Kind, rétablissez le terminal du lanceur. Si une branche ou une PR existe, inspectez-la avant toute nouvelle tentative. Le bouton de reprise exige une spécification inchangée. Les logs expirent après une heure. L’historique reste dans PostgreSQL.
