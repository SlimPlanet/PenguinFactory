# Launch the Factory

In the same terminal, choose **one** command. Start with native mode if this is your first SlimFaas project. All modes download and verify the models and prepare a Docker verifier when GitHub is configured. Keep this terminal open.

- **Native** · `./scripts/workshop.sh native` · [Console 8420](http://127.0.0.1:8420/function/api/)
- **Docker Compose** · `./scripts/workshop.sh docker` · [Console 8426](http://127.0.0.1:8426/function/api/)
- **Kind** · `./scripts/workshop.sh kind` · [Console 8424](http://127.0.0.1:8424/function/api/)

With Docker or Kind the terminal maintains the WebSocket verifier on local port 8427 or 8425. Keep these ports local. Docker Compose grants SlimFaas access to the Docker engine. Use a dedicated development environment.

Open a second terminal in PenguinFactory. Match the BASE port to your mode.

```sh
export BASE=http://127.0.0.1:8420
curl -fsS "$BASE/ready"
curl -fsS "$BASE/function/api/health"
curl -fsS "$BASE/function/api/api/config" | jq '{github,developer,repository}'
```

Wait for READY, the api role and both flags to be true. Check the fork URL. If GitHub is disabled, verify all three GitHub variables in the first terminal and restart. Without credentials you can still explore documents and chat.
