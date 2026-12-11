#!/usr/bin/env bash
set -euo pipefail

gateway="${1:-http://127.0.0.1:8420}"
output="${2:-.local/evidence/transport}"
mkdir -p "$output"
id="penguin-qualification-$(date +%s)-$$"
stream="$id"
payload="{\"run\":\"$id\"}"
cleanup() { curl --silent --request DELETE "$gateway/data/sets/$id" >/dev/null || true; }
trap cleanup EXIT

curl -fsS -X POST -H 'Content-Type: application/json' --data-binary "$payload" \
  "$gateway/data/sets/$id?ttl=600000" > "$output/data-set-receipt.txt"
curl -fsS "$gateway/data/sets/$id" | tee "$output/data-set.json" | jq -e --arg key "$id" '.run == $key'
curl -fsS -X POST -H 'Content-Type: application/json' --data-binary "$payload" \
  "$gateway/publish-stream/$stream/proof" > "$output/stream-receipt.json"
message=$(jq -er '.MessageId' "$output/stream-receipt.json")
curl -fsS "$gateway/data/streams/$stream/messages/$message/body" |
  tee "$output/stream-message.json" | jq -e --arg key "$id" '.run == $key'

curl -fsS -X POST -D "$output/queue-headers.txt" -o /dev/null \
  -H 'Content-Type: application/json' --data-binary "$payload" \
  "$gateway/async-function/knowledge/parse"
element=$(tr -d '\r' < "$output/queue-headers.txt" | awk 'tolower($1) == "slimfaas-element-id:" {print $2}')
test -n "$element"
for _ in $(seq 1 30); do
  curl -fsS "$gateway/data/dead-letters/knowledge/messages" -o "$output/dead-letters.json"
  if jq -e --arg id "$element" '.. | strings | select(. == $id)' "$output/dead-letters.json" >/dev/null; then
    printf 'Observed the expected non-retryable delivery in the knowledge dead-letter queue.\n'
    exit 0
  fi
  sleep 2
done
printf 'The expected dead-letter message was not recorded.\n' >&2
exit 1
