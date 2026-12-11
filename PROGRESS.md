# Progress and evidence

This file records the tested scope as of 11 December 2026.

## Published

- [PenguinFactory](https://github.com/SlimPlanet/PenguinFactory) and
  [PenguinCalculator](https://github.com/SlimPlanet/PenguinCalculator) are public.
- [The workshop](https://slimplanet.github.io/PenguinFactory/) is live on GitHub Pages.
  The six chapters allocate 180 minutes. A timed participant rehearsal is pending.
- [Calculator CI on the starter](https://github.com/SlimPlanet/PenguinCalculator/actions/runs/48786669366)
  passed. The starter has a health endpoint, a React shell, and an empty
  FastAPI router for agent-generated operations.
- [Factory CI](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48786134481)
  passed its checks and deployment matrix on native Linux AMD64, native Linux
  ARM64, and Kind on Linux AMD64. The same matrix passed after adding the
  dedicated periodic worker image. [Factory CI with the periodic worker](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48787989625)
- [Multi-architecture publication](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48786376784)
  succeeded for the app, embedding and inference images on Linux AMD64 and ARM64.
  [The next image run](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48788453413)
  also published the periodic worker image. An anonymous pull token request
  for the app package returned HTTP 401. The workshop can build the pinned
  images locally.

## Observed locally

- Native SlimFaaS 0.89.2, PostgreSQL/pgvector, Python 3.14.10, FastEmbed
  and ONNX Runtime ran the document pipeline. Playwright verified
  upload, deduplication, source retrieval, and the embedding lifecycle.
- A separate native smoke check uploaded and indexed a document, checked its
  byte-for-byte copy in SlimFaaS Data Files, deleted it and dispatched the
  cleanup. The document had zero remaining fragments and the temporary file
  returned HTTP 404. A repeated document deletion also returned HTTP 404.
- Eight concurrent uploads of identical bytes used a single document ID and
  version. Five explicitly submitted SlimFaaS parse replays resulted in a
  single indexed fragment. A separate queued document survived a native
  SlimFaaS restart, was delivered once, and still deduplicated after startup.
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
- The [idle comparison](docs/evidence/native-idle-comparison.json) uses the
  same llama.cpp configuration for a standalone process and for SlimFaaS.
  The standalone process retained roughly 5.9 GiB of resident memory after a
  minute. SlimFaaS reported zero ready and requested model processes.
- MCP discovery and the real search tool returned engineering provenance.
  Playwright observed the assistant calling that tool and streaming its
  answer. The PO's A2A skill produced a typed specification. The
  [task](docs/evidence/native-a2a-summary.json) remained blocked because
  two product decisions still required clarification.
- The [Copilot SDK file edit](docs/evidence/native-copilot-sdk.json) ran against the
  same local Qwen endpoint. The in-process runtime confirmed `allow-all`.
  The code tool process uses no GitHub identity and only its checkout tools.
- The SDK produced a decimal addition candidate in a temporary checkout.
  The independent verifier passed [three API examples](docs/evidence/native-calculator-sdk.json).
  Earlier candidates failed startup or route checks. The starter now provides a
  registered, empty FastAPI router.
- After the product owner confirmed scale and invalid input, the SDK passed
  all [four approved examples](docs/evidence/native-calculator-approved.json)
  in an isolated verifier on the second attempt. Concurrent generation of
  subtraction and multiplication candidates ran, and both failed verification.
- OpenTelemetry Collector forwarded traces to Jaeger and to MLflow backed
  by PostgreSQL. Jaeger returned API trace IDs and the MLflow trace table
  contained collected records. Prometheus returned metrics for all nine
  SlimFaaS functions, and Grafana served the dedicated dashboard on Kind.
- ARM64 Kind used an isolated Lima VM. SlimFaaS, PostgreSQL and all model images
  ran in the cluster. All four Playwright scenarios without a GitHub integration
  ran successfully in native mode and on Kind. The
  [Kind model run](docs/evidence/kind-qwen-summary.json) confirmed two structured
  responses, three tool calls, and a return to zero requested and ready replicas.
  SlimFaaS also ran the periodic Kubernetes job successfully with its own image.
- [Screenshots](frontend/public/evidence) came from the live browser checks.

## Live GitHub campaign

- [GitHub Project #2](https://github.com/orgs/SlimPlanet/projects/2) is linked to
  PenguinCalculator and contains all eleven workshop Status options.
- The live Playwright run created and attached
  [issue #10](https://github.com/SlimPlanet/PenguinCalculator/issues/10).
  The manager moved it to `Specification` and the PO returned a typed A2A
  proposal. GitHub accepted the reads and rejected both the issue update and
  the specification reply with HTTP 403. The
  [recorded result](docs/evidence/live-github-summary.json) includes a Jaeger
  trace ID for both denied requests.
- GitHub's official MCP server accepted the same repository credential through
  HTTP POST. Direct MCP tool calls published the clarified, ready specification
  as [an issue comment](https://github.com/SlimPlanet/PenguinCalculator/issues/10#issuecomment-7622202372),
  verified its exact body, and moved the card to `To Review`. The user then
  authorized development, which queued the SDK worker.
- The first live coding attempt hit the model's 4,096-token slot limit. The
  worker retried the same issue and approval after expanding each slot to
  8,192 tokens. Initial candidates failed static or independent HTTP checks.
- The updated worker prepared a typed HTTP adapter for the empty Calculator
  starter and used the local Qwen3-4B model through the Copilot SDK to generate
  the arithmetic function. Ruff, Pyright and the four approved HTTP cases passed.
- The developer persisted the verified sources, published the feature branch
  via MCP, matched its Git tree changes to the verified files and opened
  [PR #11](https://github.com/SlimPlanet/PenguinCalculator/pull/11).
- The authorized DCO sign-off changed the commit message and preserved the Git
  tree and parent. Both Calculator CI runs and DCO passed on signed commit
  `5ec5a045`. An additional network-isolated replay passed eight HTTP cases.
  The QA confirmed the new checks and moved the card to `Review`. The resumed
  live Playwright test passed against the actual signed PR head.
- The Factory records each transition and the agents' attempts in its timeline.
  It publishes [matching comments on the issue](https://github.com/SlimPlanet/PenguinCalculator/issues/10#issuecomment-7623917415).
  The [board capture](frontend/public/evidence/live-review-issue-10.png) shows the QA history.
  PR #11 remains open for human review and merge.

## Open qualifications

- The [subsequent CI run](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48789398919)
  intermittently failed to reawaken embeddings on Kind even though its two
  native jobs passed. The test now waits for both replica counters to reach
  zero and bounds each wake-up request. The revised test passed on both local
  deployments and in the [updated CI matrix](https://github.com/SlimPlanet/PenguinFactory/actions/runs/48792771862).
- Earlier CI deployments exposed unreliable idle transitions with the
  queue-metric profile.
  The default deployments use the native wake/idle policy. Autoscaling remains
  an explicit overlay that was exercised in the native large-file run.
- The native code runner qualifies arithmetic acceptance examples inside a
  network-disabled container. UI-only cards need a separately approved acceptance adapter.
  Kubernetes Developer execution needs its own isolated verifier integration.
- The first local model image build ran out of disk. After extending the
  dedicated Lima disk, the packed ARM64 inference image was loaded and tested on Kind.
  The explicit metrics-based scale profile can retain a replica on some environments.
- The remaining calculator features, UI-only acceptance adapters, sustained
  failure recovery and a timed clean-environment rehearsal remain open.

No paid model provider was configured. The Apple Silicon reference
workstation had 48 GiB RAM. Lower-memory boundaries, platform-wide idle
consumption and electricity use still require measurements.
