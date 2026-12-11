#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
arch="${1:-$(uname -m)}"
if [[ "$arch" == all ]]; then
  "$0" arm64
  "$0" amd64
  exit
fi
case "$arch" in
  aarch64|arm64) platform=arm64; digest=3e4742f96a224d3e28f5eddb9e35dbe69927e63f9abde50fd42231038c4e237d ;;
  x86_64|amd64) platform=x64; digest=9dfd06783e12d2d03db426fa77497f380acea847b8b3ce1c24b9d6b11b401e9b ;;
  *) exit 2 ;;
esac
mkdir -p models/runtime
name="llama-b13171-bin-ubuntu-$platform.tar.gz"
destination="models/runtime/$name"
if [[ ! -s "$destination" ]]; then
  curl -fsSL --retry 2 -o "$destination.download" "https://github.com/ggml-org/llama.cpp/releases/download/b13171/$name"
  printf '%s  %s\n' "$digest" "$destination.download" | shasum -a 256 -c
  mv "$destination.download" "$destination"
fi
printf '%s  %s\n' "$digest" "$destination" | shasum -a 256 -c
