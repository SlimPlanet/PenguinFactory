# Préparer la machine

Vous allez livrer une addition décimale dans votre propre dépôt. À la fin, le navigateur enverra deux chaînes à FastAPI et affichera **3.50** pour **1.20 + 2.3**. Le modèle Qwen tourne localement. Un compte GitHub gratuit et un dépôt public suffisent pour ce parcours.

## Avant de commencer
Utilisez macOS ou Linux avec Bash. Sous Windows, utilisez WSL 2 avec Docker intégré. Le poste de référence dispose de 48 Gio de RAM. Pour préparer l’atelier, prévoyez 32 Gio et 40 Gio de disque libre, estimations à vérifier sur votre machine. Les téléchargements initiaux peuvent être longs.

Installez [Git](https://git-scm.com/downloads), [GitHub CLI](https://cli.github.com/), [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 26 LTS](https://nodejs.org/), [Docker avec Compose](https://docs.docker.com/get-started/get-docker/) et [jq](https://jqlang.org/download/). Vérifiez aussi curl, unzip et shasum. Pour Kind, ajoutez [kind](https://kind.sigs.k8s.io/docs/user/quick-start/) et [kubectl](https://kubernetes.io/docs/tasks/tools/).

```sh
git clone https://github.com/SlimPlanet/PenguinFactory.git
cd PenguinFactory
./scripts/preflight.sh
node --version
uv --version
```

Vérifiez Python 3.14, Node 26 et le numéro de version du moteur Docker. Si Docker ne répond pas, ouvrez Docker Desktop ou démarrez le moteur, puis vérifiez `docker context show`.

Si votre réseau utilise un proxy TLS, vous pouvez placer son certificat racine public au format PEM dans `deploy/certificates/workshop.crt` avant la construction des images Docker ou Kind. Utilisez le certificat fourni par votre organisation. Ne copiez aucune clé privée.
