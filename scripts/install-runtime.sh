#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"

case "$(uname -s):$(uname -m)" in
  Darwin:arm64) rid=osx-arm64; llama_rid=macos-arm64; llama_sha=2aabc6be47f7287c30c734c6af2118a765b8e1db17bde84af3a34c134561d84b ;;
  Darwin:x86_64) rid=osx-x64; llama_rid=macos-x64; llama_sha= ;;
  Linux:aarch64|Linux:arm64) rid=linux-arm64; llama_rid=ubuntu-arm64; llama_sha=3e4742f96a224d3e28f5eddb9e35dbe69927e63f9abde50fd42231038c4e237d ;;
  Linux:x86_64) rid=linux-x64; llama_rid=ubuntu-x64; llama_sha=9dfd06783e12d2d03db426fa77497f380acea847b8b3ce1c24b9d6b11b401e9b ;;
  *) printf 'Unsupported native platform\n' >&2; exit 1 ;;
esac

version=0.91.0
mkdir -p .local/slimfaas .local/llama
slimfaas="SlimFaas-Local-$rid.zip"
base="https://github.com/SlimPlanet/SlimFaas/releases/download/$version"
target=".local/slimfaas/$version-$rid"
if [[ ! -x "$target/runtime/SlimFaas" ]]; then
  (
    stage=$(mktemp -d .local/slimfaas/.install.XXXXXXXX)
    trap 'rm -rf -- "$stage"' EXIT
    curl -fsSL --retry 3 "$base/$slimfaas" -o "$stage/$slimfaas"
    curl -fsSL --retry 3 "$base/$slimfaas.sha256" -o "$stage/$slimfaas.sha256"
    (cd "$stage" && shasum -a 256 -c "$slimfaas.sha256" && unzip -q "$slimfaas")
    test -x "$stage/runtime/SlimFaas"
    rm "$stage/$slimfaas"
    mv "$stage" "$target"
  )
fi
printf '%s\n' "$target/runtime/SlimFaas" > .local/slimfaas/current

if [[ ! -x .local/llama/llama-b13171/llama-server ]]; then
  (
    cd .local/llama
    llama="llama-b13171-bin-$llama_rid.tar.gz"
    if [[ -z "$llama_sha" ]]; then
      llama_sha=$(gh api repos/ggml-org/llama.cpp/releases/tags/b13171 \
        --jq ".assets[] | select(.name == \"$llama\") | .digest | sub(\"sha256:\"; \"\")")
    fi
    test -n "$llama_sha"
    curl -fsSL --retry 2 -O "https://github.com/ggml-org/llama.cpp/releases/download/b13171/$llama"
    printf '%s  %s\n' "$llama_sha" "$llama" | shasum -a 256 -c
    tar -xzf "$llama"
  )
fi
