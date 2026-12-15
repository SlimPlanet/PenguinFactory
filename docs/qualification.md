# Qualification

See [PROGRESS.md](../PROGRESS.md) for completed runs, evidence and blockers.
The local reference platform is ARM64 macOS, with a CPU-only llama.cpp profile.

| Component | Pin | License |
|---|---|---|
| SlimFaaS native bundle | 0.91.0 with upstream SHA-256 | Apache-2.0 |
| llama.cpp | b13171 with release digest | MIT |
| Qwen3-4B Q4_K_M | `bc640142c66e1fdd12af0bd68f40445458f3869b` GGUF | Apache-2.0 |
| Qdrant multilingual MiniLM ONNX | `faf4aa4225822f3bc6376869cb1164e8e3feedd0` | Apache-2.0 |
| Factory Python | 3.14 and `uv.lock` | See dependencies |

Checksums are embedded in `scripts/prepare-models.py`. The normal startup path
only uses files already available in the package or model image. Verify them once
before imaging. The workshop license applies to the project's own code.

Use `scripts/qualify.py --gateway http://127.0.0.1:8420 --native-resources`
to record direct evidence of text streaming, two concurrent structured requests,
three tool-call trials, and the llama.cpp lifecycle. In addition to proxy client
latencies, the JSON captures the model's token timing counters. Record cold and
warm scenarios independently and repeat before making comparisons. The
provisional host target is 32 GiB of RAM and 40 GiB of free disk space for model
downloads, local images, and the Kind cluster. The qualification ran on an
Apple Silicon host with 48 GiB of RAM. A 20 GiB VM disk ran out of space while
exporting images. The export and deployment worked after growing that disk to
28 GiB. Measuring energy savings requires a separate always-on baseline.

- [Qwen model and license](https://huggingface.co/Qwen/Qwen3-4B-GGUF)
- [FastEmbed model](https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q)
- [SlimFaaS release](https://github.com/SlimPlanet/SlimFaas/releases/tag/0.91.0)

## Local coding runtime

The Factory pins Microsoft Copilot SDK 2.0.13. Its in-process runtime is shipped
by the upstream project as release artifacts version 1.0.126.
`scripts/install-copilot-runtime.sh` verifies the upstream checksum and prepares
the assets before any code task starts. The Factory SDK session uses the shared
Qwen endpoint and the SDK's allow-all permission mode for the workspace tools.
The SDK process receives no GitHub credentials.
The native profile now allocates 8,192 tokens per llama.cpp slot. The earlier
reference model benchmarks used 4,096 tokens per slot. The campaign hit that
limit while editing source and resumed on the larger profile.

## Reference ingestion run

On 11 December 2026 on an Apple Silicon workstation with 48 GiB of RAM, the
native stack indexed 2,432 fragments from a 1,804,000-byte Markdown document
in 37.7 seconds. SlimFaaS reported three ready embedding replicas at peak.
The 64.5 fragments per second includes HTTP upload, parsing, queued delivery,
embedding and persistence. See [the recorded result](evidence/native-ingestion-summary.json).

```sh
uv run --locked python scripts/qualify-ingestion.py \
  --gateway http://127.0.0.1:8420 --generate \
  --fixture .local/evidence/large-rules.md --output .local/evidence/ingestion.json
```

## Scaling profiles

The default configuration couples HTTP wake-up with idle scale-to-zero. The
optional queue-metric profile is available through
`scripts/native.sh up -f deploy/local/autoscale.local.yaml` and
`kubectl apply -k deploy/kubernetes-autoscale`. The 2,432-fragment benchmark
used the native queue-metric profile. Validate idle behavior independently
when enabling metrics-based scaling in a different environment.

## Replay against a deployed workshop

Run the [native setup](../README.md#local-setup) or bring up Kind from the same
prepared checkout. When both are running on the same host, forward Kind on
port 8424 with `PENGUIN_FORWARD_PORT=8424 ./scripts/kubernetes.sh forward`.
Point the commands at that port for the Kind replay.

```sh
gateway=http://127.0.0.1:8420
uv run --locked ruff check src tests
uv run --locked pyright
uv run --locked pytest
npm --prefix frontend ci
npm --prefix frontend exec -- playwright install chromium
./scripts/verify-transport.sh "$gateway" .local/evidence/transport
PENGUIN_GATEWAY="$gateway" npm --prefix frontend run e2e -- --grep-invert @github
uv run --locked python scripts/qualify.py --gateway "$gateway" \
  --output .local/evidence/model.json
```

The Playwright cases exercise the workshop, upload and deduplication, RAG,
the embedding lifecycle, and a model call through MCP and AG-UI. Native
llama.cpp process measurements require `--native-resources`. Use the separate
[GitHub campaign setup](github.md) for the `@github` cases.

## Native model idle comparison

The [idle comparison](evidence/native-idle-comparison.json) used the same
llama.cpp command and the same prompt for a standalone server and for
SlimFaaS. After at least 60 seconds of inactivity, five process samples
showed about 5.9 GiB of resident memory on the standalone model and zero
ready and requested replicas through SlimFaaS. The result measures model
process RSS and CPU. Platform-wide consumption and power draw were outside
the measurement.

```sh
uv run --locked python scripts/qualify-idle.py \
  --output .local/evidence/idle.json
```

## A2A and inference exercise

Start the workshop and set `BASE` to its gateway. From the repository root,
run the following check independently of GitHub credentials.

```sh
PYTHONPATH=src uv run --locked python scripts/verify-collaboration.py --gateway "$BASE"
```

The check discovers the three agent cards, requests a draft, asks the developer
to review it and retrieves the PO revision. Check the shared context ID and
distinct task IDs. A simulated HTTP mismatch exercises the QA agent. The
deployment workflow records the output in `.local/evidence/collaboration.log`.

On 15 December 2026 the native SlimFaas 0.91.0 run on macOS ARM64 exercised
the local Qwen3-4B model, FastA2A and PostgreSQL. With a local board replacing
GitHub writes, the French exercise produced a developer question about a
20-place decimal sum. The PO added a fifth example. Generated questions and
examples vary. Review every proposed result, even if the agent marks a question
as answered.

A separate native Job used a test approval and a public starter checkout.
One run exhausted the repair budget on an HTTP error. In another run, a
Pyright failure triggered a QA exchange and the second candidate passed
Ruff, four isolated HTTP checks and Pyright. Neither run published a PR.
The QA diagnosis can be inaccurate, so the verifier reruns the original cases.

The MiniLM image returned two 384-dimensional vectors with networking
disabled and a 1 GiB memory limit. The native browser check woke MiniLM
while the indexing worker stayed at zero, then verified the worker route
and both replicas returning to zero. The earlier indexing measurements
predate this split.

## Previous calculator qualification

The published calculator is the starting shell. In a separate local checkout,
the Copilot SDK generated its decimal addition endpoint against Qwen3-4B.
The published [acceptance report](evidence/native-calculator-sdk.json) and
[agent-generated patch](evidence/native-calculator-addition.diff) come from
the independently checked run. The displayed patch excludes one trailing space
from a blank line. Apply it with `git apply --unidiff-zero` if replaying that candidate.
The temporary candidate was never pushed to
the calculator's default branch. The first two candidates failed startup
or route checks, and another attempt failed before the router extension point
was added to the starter.

```sh
./scripts/build-code-worker.sh
PYTHONPATH=src uv run --locked python scripts/qualify-calculator.py \
  --starter ../PenguinCalculator --evidence .local/evidence/calculator
```

The [A2A specification](evidence/native-a2a-summary.json) remained blocked by
two product questions. Tests of the Model at the [native](evidence/native-qwen-summary.json)
and [Kind](evidence/kind-qwen-summary.json) gateways reproduced JSON schema
adherence, tool calls, text streaming, and model wake and sleep.
