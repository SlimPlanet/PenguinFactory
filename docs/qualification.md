# Qualification

See [PROGRESS.md](../PROGRESS.md) for completed runs, evidence and blockers.
The local reference platform is ARM64 macOS, with a CPU-only llama.cpp profile.

| Component | Pin | License |
|---|---|---|
| SlimFaaS native bundle | 0.89.2 with upstream SHA-256 | Apache-2.0 |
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
provisional host target is 32 GiB of RAM. This qualification does not treat the
number of sleeping replicas as an energy measurement.

- [Qwen model and license](https://huggingface.co/Qwen/Qwen3-4B-GGUF)
- [FastEmbed model](https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q)
- [SlimFaaS release](https://github.com/SlimPlanet/SlimFaas/releases/tag/0.89.2)

## Local coding runtime

The Factory pins Microsoft Copilot SDK 2.0.11. Its in-process runtime is shipped
by the upstream project as release artifacts version 1.0.124.
`scripts/install-copilot-runtime.sh` verifies the upstream checksum and prepares
the assets before any code task starts. The Factory SDK session uses the shared
Qwen endpoint and the SDK's allow-all permission mode for the workspace tools.
The SDK process receives no GitHub credentials.
