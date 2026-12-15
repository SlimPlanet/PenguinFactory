# Lancer la Factory

Dans le même terminal, choisissez **une** commande. Commencez en natif si vous découvrez SlimFaas. Les trois modes téléchargent et vérifient les modèles et préparent le vérificateur Docker dès que GitHub est configuré. Gardez ce terminal ouvert.

- **Natif** · `./scripts/workshop.sh native` · [Console 8420](http://127.0.0.1:8420/function/api/)
- **Docker Compose** · `./scripts/workshop.sh docker` · [Console 8426](http://127.0.0.1:8426/function/api/)
- **Kind** · `./scripts/workshop.sh kind` · [Console 8424](http://127.0.0.1:8424/function/api/)

Avec Docker et Kind, le terminal maintient le vérificateur WebSocket sur le port local 8427 ou 8425. Gardez ces ports sur votre poste. Docker Compose donne à SlimFaas accès au moteur Docker. Utilisez un environnement de développement dédié.

Ouvrez un second terminal dans PenguinFactory. Adaptez le port dans BASE.

```sh
export BASE=http://127.0.0.1:8420
curl -fsS "$BASE/ready"
curl -fsS "$BASE/function/api/health"
curl -fsS "$BASE/function/api/api/config" | jq '{github,developer,repository}'
```

Attendez READY, le rôle api et les deux valeurs true. Vérifiez l’URL du fork. Si GitHub est désactivé, contrôlez les trois variables du premier terminal et redémarrez. Une session sans jeton permet de tester les documents et le chat.
