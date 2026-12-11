# Progress and evidence

This file records the tested scope as of 11 December 2026.

## Published

- [PenguinFactory](https://github.com/SlimPlanet/PenguinFactory) and
  [PenguinCalculator](https://github.com/SlimPlanet/PenguinCalculator) are public.
- [The workshop](https://slimplanet.github.io/PenguinFactory/) is live on GitHub Pages.
  The six chapters allocate 180 minutes. A timed participant rehearsal is pending.
- [Calculator CI on the starter](https://github.com/SlimPlanet/PenguinCalculator/actions/runs/48778821957)
  passed. The starter repository has a health endpoint and a React shell.

## Observed locally

- Native SlimFaaS 0.89.2, PostgreSQL/pgvector, Python 3.14.10, FastEmbed
  and ONNX Runtime ran the document pipeline. Playwright verified
  upload, deduplication, source retrieval, and the embedding lifecycle.
- The [reference ingestion run](docs/evidence/native-ingestion-summary.json)
  processed 1,804,000 bytes and 2,432 fragments in 37.7 seconds. SlimFaaS
  reported three ready embedding replicas at peak with the queue-metric profile.
- SlimFaaS Jobs, Data Files, Data Sets, Streams and the dead-letter queue
  were exercised. The data checks validated API receipts and watched a
  real rejected request arrive in the dead-letter queue.
- The [Qwen model run](docs/evidence/native-qwen-summary.json) covered a cold request,
  streaming, two concurrent structured requests, three tool-call trials and
  the idle transition. The first run exposed thinking text in short answers.
  The verified replay explicitly disables thinking in the Qwen chat template.
- MCP discovery and the real search tool returned engineering provenance.
  Playwright observed the assistant calling that tool and streaming its
  answer. A2A discovery returned the Product Owner's specification skill.
- The [Copilot SDK file edit](docs/evidence/native-copilot-sdk.json) ran against the
  same local Qwen endpoint. The in-process runtime confirmed `allow-all`.
  The code tool process uses no GitHub identity and only its checkout tools.
- OpenTelemetry Collector forwarded Python spans to Jaeger. Jaeger returned
  service and API trace IDs. The staged MLflow profile uses PostgreSQL.
- ARM64 Kind booted in an isolated Lima VM. SlimFaaS, PostgreSQL, the app image,
  and embedding image ran in the cluster. Playwright verified the dashboard,
  workshop, real browser upload, and retrieval against that deployment.
- [Screenshots](frontend/public/evidence) came from the live browser checks.

## Open qualifications

- [GitHub Project #2](https://github.com/orgs/SlimPlanet/projects/2) exists and is linked to
  PenguinCalculator. The refreshed GitHub OAuth credential has the `project`
  scope. The proxy blocked the Status-field mutation with HTTP 403. The project
  must have its workshop Status options and Board view before the live campaign.
  No Calculator feature has been published via an agent-generated pull request.
- [Factory CI](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48783180922)
  passed the lint, type, unit and build checks on that commit. Earlier deployed
  jobs exposed unreliable idle transitions with the queue-metric profile.
  The default deployments use the native wake/idle policy. Autoscaling remains
  an explicit overlay that was exercised in the native large-file run.
- The native code runner qualifies arithmetic acceptance examples inside a
  network-disabled container. UI-only cards need a separately approved acceptance adapter.
  Kubernetes Developer execution needs its own isolated verifier integration.
- The first local model image build reached the layer export and ran out of disk
  in the dedicated Lima VM. Verified runnable model assets are available for
  both the native demo and the Kubernetes image preparation step.
- Multi-architecture publication, the full dashboard profile, the full isolated
  GitHub campaign, and the repeatability rehearsal remain separate gates.

No paid model provider was configured. The Apple Silicon reference
workstation had 48 GiB RAM. Lower-memory boundaries and an always-on resource
comparison require additional measurements.
